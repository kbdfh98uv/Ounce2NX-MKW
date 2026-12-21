"""Optional, local-only MKW 917504 execution test.

python3 -I tests/profile/verify_mkw_workers.py /path/to/exefs [--stress] [--bundle DIR]
Requires a C compiler, Unicorn 2.1.4 and the shader extraction requirements.
Only the owner's private NSOs supply original instructions. No output images
are written. Host mocks cover OS calls, heap allocation, worker creation and
task bodies. This tests control flow and mailbox/event selection, not timing.
"""

import argparse
import ctypes
import gc
import os
import random
import struct
import subprocess
import sys
import tempfile
from itertools import combinations, permutations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).resolve().parent)]
import mkw_first_boot as boot
from test_mkw_output import verify_output
from verify_mkw_camera import verify_camera
from mkw_exefs_audit import ORDER, audit, identity, lz4_block
from test_mkw_workers import (
    BATCH,
    CAVE,
    CTORS,
    JOBS,
    OWNER_BATCH,
    POOL,
    PROFILE,
    SP,
    TABLE,
    arm,
    branch,
    program,
    uc,
)

KICKS = (0x8C700, 0x8C844, 0x28B903C, 0x28B9100)
ASYNC = 0x8C844
STUBS = 0x5300000
MAX_PATCH = 0x500000
# First store of the constructed batch in each owner, before the pool call.
BATCH_STORES = {
    0xDCB560: (0xDCB51C, 21),
    0xDCB704: (0xDCB6A4, 22),
    0xDCD504: (0xDCD1F8, 20),
}


def loader():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "workers.so"
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-shared",
                "-fPIC",
                "-O2",
                "-Iinclude",
                "tests/profile/worker_loader.c",
                "src/runtime/rewrite.c",
                *(
                    f"src/common/{name}.c"
                    for name in (
                        "config",
                        "util",
                        "patch",
                        "peek",
                        "pgate",
                        "bisect",
                        "upscale",
                    )
                ),
                "-o",
                str(path),
            ],
            check=True,
            cwd=ROOT,
        )
        lib = ctypes.CDLL(str(path))
    lib.rewrite.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint64] * 2
    lib.rewrite.restype = ctypes.c_long
    lib.place.argtypes = [
        ctypes.c_char_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
    ]
    lib.place.restype = ctypes.c_int
    return lib


def place(lib, ini, main, text_size, sdk_offset, sdk_size):
    # Keep callback and ninth-boot test addresses at +0x800 and above free.
    assert 0 < text_size <= len(main)
    cave = ctypes.create_string_buffer(0x800)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "game.ini"
        path.write_bytes(ini)
        size = lib.place(
            os.fsencode(path),
            (ctypes.c_char * len(main)).from_buffer(main),
            text_size,
            sdk_offset,
            sdk_size,
            cave,
            CAVE,
            len(cave),
        )
    if size <= 0:
        raise ValueError("C loader rejected the worker replay plan or original words")
    # Independently encode the worker assembly for comparison. Only the
    # loader output is executable in this replay.
    for pc, expected in program()[0].items():
        buf, pos = (cave, pc - CAVE) if pc >= CAVE else (main, pc)
        if struct.unpack_from("<I", buf, pos)[0] != expected:
            raise ValueError(f"worker word mismatch at {pc:#x}")
    return cave.raw[:size]


def verify_callers(image, text_bytes):
    """Scan every direct B and BL, including calls outside indexed functions."""
    targets = {
        pc: set()
        for pc in (
            0xCDEBC0,
            0x25A680,
            0x25A620,
            0x1C6B630,
            0xB2E570,
            0xDCB790,
            0xB30920,
            0x8C850,
            0x8D520,
            0x281C060,
            0x281BE50,
            0x8E780,
            0x8C74C,
            0x8E520,
            0x8C8C0,
            0x8DB68,
            0x281BEA0,
        )
    }
    for pc, (word,) in enumerate(
        struct.iter_unpack("<I", memoryview(image)[:text_bytes])
    ):
        if word & 0x7C000000 == 0x14000000:
            disp = ((word & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
            target = (pc + disp) * 4
            if target in targets:
                targets[target].add(pc * 4)
    assert targets[0xCDEBC0] == {0xCDC344}
    assert targets[0x25A680] == {0x259FB8, 0x259FC8, 0x259FD8, 0x259FE8,
                                0x25A634, 0x25A644, 0x25A654, 0x25A664,
                                0x2994FB4, 0x2994FC4, 0x2994FD4, 0x2994FE4}
    assert targets[0x25A620] == {0x1CA0420, 0x1D05A00, 0x1D05A78, 0x1D06000}
    assert targets[0x1C6B630] == {0x2995024, 0x2995038, 0x299504C, 0x2995060}
    assert targets[0xB2E570] == set(CTORS)
    assert targets[0xDCB790] == {0xDCB510, 0xDCB69C, 0xDCD1F0}
    for pc, (store, reg) in BATCH_STORES.items():
        # STR Xreg,[X19,#offset] with an unsigned scaled immediate.
        word = 0xF9000000 | (OWNER_BATCH[pc] // 8 << 10) | (19 << 5) | reg
        assert struct.unpack_from("<I", image, store)[0] == word
    assert targets[0xB30920] == {0x697EA4}
    assert targets[0x8C850] == set(KICKS) - {ASYNC}
    assert targets[0x281C060] == {ASYNC}
    assert targets[0x281BE50] == {0x281C0A0}
    assert len(targets[0x8D520]) == 15
    # Two caller loops and the ordinary worker. Both TLS and fallback
    # branches converge on each of the five new load sites.
    assert targets[0x8E780] == {0x8C7A0, 0x8E620, 0x8E75C}
    for site, fallback in (
        (0x8C74C, 0x8C84C),
        (0x8E520, 0x8E6EC),
        (0x8C8C0, 0x8CB00),
        (0x8DB68, 0x8DE70),
        (0x281BEA0, 0x281C048),
    ):
        assert targets[site] == {fallback}
        lookup = fallback - (4 if site in (0x8C74C, 0x8E520) else 8)
        assert struct.unpack_from("<I", image, lookup)[0] == branch(lookup, 0x2BADFF0)
        assert struct.unpack_from("<I", image, site - 12)[0] == branch(
            site - 12, 0x2BADE80
        )
    for slot, target in (
        (0x36F4148, 0x378ECB8),
        (0x36F4150, 0x378EC98),
        (0x36F4158, 0x378ECA0),
        (0x36668B8, 0x281C140),
        (0x3666900, 0x71F730),
        (0x36D3250, 0x37BE968),
        (0x35A0288, 0x2088040),
        (0x36D3248, 0x375E9B0),
        (0x36D3C18, 0x375E9B4),
        (0x36D8200, 0x37BE948),
        (0x36D34B0, 0x37BE94C),
    ):
        assert struct.unpack_from("<Q", image, slot)[0] == target


def prepare(exefs, bundle=None):
    boot.check_recipe(boot.PROFILE)
    ini = boot.reference_ini(boot.PROFILE)
    if bundle:
        verified = boot.check_bundle(bundle)
        packaged = (bundle / "game.ini").read_bytes()
        if packaged != ini:
            raise ValueError("packaged game.ini differs from the reviewed profile")
        ini = packaged
        print("Verified bundle", verified["commit"], verified["runtime_id"])
    patches = identity._profile_values(PROFILE.parents[1])["patch"]
    report = audit(exefs, patches)
    assert report["verified_segments"] == 15
    print(
        "Verified",
        report["verified_segments"],
        "segments and",
        report["verified_patch_words"],
        "original patch words",
    )
    lib = loader()
    addr, used = 0, 0
    stubs = ctypes.create_string_buffer(MAX_PATCH)
    _, originals = program()
    for module in ORDER:
        header = (exefs / module).read_bytes()
        meta = report["modules"][module]
        image = bytearray(meta["mapped_bytes"])
        for i in range(3):
            pos, rva, n = struct.unpack_from("<III", header, 0x10 + 16 * i)
            size = struct.unpack_from("<I", header, 0x60 + 4 * i)[0]
            raw = header[pos : pos + size]
            image[rva : rva + n] = lz4_block(raw, n) if header[12] & (1 << i) else raw
        text_bytes = meta["text_bytes"]
        assert text_bytes % 4 == 0
        if module == "main":
            verify_callers(image, text_bytes)
            verify_output(image[0xDCE850:0xDCE85C], 3840, 2160)
        # Keep MAIN's unrelocated pointers as RVAs in the emulator.
        delta = report["modules"]["rtld"]["mapped_bytes"]
        size = lib.rewrite(
            (ctypes.c_char * len(image)).from_buffer(image),
            text_bytes,
            addr,
            ctypes.byref(stubs, used),
            MAX_PATCH - used,
            STUBS + used + delta,
        )
        assert 0 <= size <= MAX_PATCH - used
        used += size
        print(module, text_bytes // 4, "instructions,", size // 4, "stub words")
        if module == "main":
            for pc, old in originals.items():
                assert struct.unpack_from("<I", image, pc)[0] == old
            main = image
        if module == "sdk":
            sdk_offset = addr - delta
        addr += meta["mapped_bytes"]
    assert addr - delta <= STUBS and STUBS + used < CAVE
    cave = place(
        lib,
        ini,
        main,
        report["modules"]["main"]["text_bytes"],
        sdk_offset,
        report["modules"]["sdk"]["text_bytes"],
    )
    verify_camera(main, cave)
    verify_output(main[0xDCE850:0xDCE85C], 1280, 720)
    print("PASS MAIN output store 3840x2160 -> 1280x720")
    print(
        "PASS C loader applied 23 patches and verified 11 worker branches and 205 cave words"
    )
    return bytes(main), stubs.raw[:used], cave


class Runner:
    def __init__(self, binary, stubs, cave):
        m = self.m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        m.mem_map(0x1000, len(binary) - 0x1000)
        m.mem_map(CAVE, 4096)
        m.mem_map(STUBS, MAX_PATCH)
        m.mem_write(STUBS, stubs)
        m.mem_write(0x1000, binary[0x1000:])
        m.mem_map(POOL, 0x200000)
        self.free = SP + 0x10000
        self.log = []
        m.mem_write(CAVE, cave)
        self.stubs = {
            0x2BAF700,
            0x3F0BB0,
            0xB9D0,
            0x5DE460,
            0x3E3550,
            0xB2ED90,
            0x2BAF270,
            0x2BAEBA0,
            0x71F000,
            0x5C78D0,
            0x1A2F60,
            0x2BAE490,
            0x2BB0170,
            0x3F18E0,
            0x3F24C0,
            0x2BAE4B0,
            0x2BADE80,
            0x2BADFF0,
            0x2BB01A0,
            0x2BB0760,
            0x2BB01C0,
            0x8E780,
            0x2BB0190,
            0x2BB0180,
        }
        m.hook_add(uc.UC_HOOK_CODE, self.hook)
        self.callback_seen = False
        self.caller = 0
        self.samples = ()
        self.observed = []

    def identity(self, caller, samples=()):
        # A nonzero TLS value identifies a logical lane. A zero value
        # delegates to three independent observations of the current CPU.
        assert not samples or (len(samples) == 3 and caller == samples[0])
        self.caller, self.samples, self.observed = caller, samples, []

    def check_identity(self):
        slots = [a for pc, a, *_ in self.log if pc == 0x2BADE80 and a == 0x77]
        assert len(slots) == 3
        assert tuple(self.observed) == self.samples

    def put(self, p, fmt, *args):
        self.m.mem_write(p, struct.pack("<" + fmt, *args))

    def get(self, p, fmt="Q"):
        return struct.unpack("<" + fmt, self.m.mem_read(p, struct.calcsize("<" + fmt)))[
            0
        ]

    def alloc(self, n):
        assert 0 < n < 0x100000, n
        a = self.free
        self.free += (n + 15) & ~15
        return a

    def hook(self, m, pc, size, data):
        if pc == 0x2088040:
            self.callback_seen = True
        if pc not in self.stubs:
            return
        x0, x1, x2 = [self.x(i) for i in range(3)]
        self.log.append((pc, x0, x1, x2))
        result = 0
        if pc == 0xB9D0:
            self.put(self.get(x0), "H", 0x77)
        if (
            pc == 0x3F0BB0
            and hasattr(self, "table_size")
            and not hasattr(self, "table")
        ):
            assert x1 == self.table_size and x2 == 8 and self.x(3) == 0
            result = self.alloc(x1 + 32) + 16
            self.table = result
            self.m.mem_write(result - 16, b"\xa5" * (x1 + 32))
        elif pc in (0x3F0BB0, 0x3F24C0, 0x3F18E0):
            result = self.alloc(x1)
        if pc == 0x71F000 and hasattr(self, "table_size"):
            self.check_ring(x0 + 0xD8, self.get(POOL, "I") + 1)
        if pc in (0x5DE460, 0x3E3550):
            result = self.alloc(x0)
        if pc == 0x2BADE80:
            result = 1
            if x0 == 0x77:
                result = 0 if self.samples else self.caller + 1
        if pc == 0x2BADFF0:
            result = self.samples[len(self.observed)]
            self.observed.append(result)
        if pc == 0x2BB0760:
            result = 1
        self.set(0, result)
        m.reg_write(arm.UC_ARM64_REG_PC, self.x(30))

    def x(self, i):
        return self.m.reg_read(getattr(arm, f"UC_ARM64_REG_X{i}"))

    def set(self, i, v):
        self.m.reg_write(getattr(arm, f"UC_ARM64_REG_X{i}"), v)

    def run(self, pc, end, *, limit=30000, **regs):
        self.m.reg_write(arm.UC_ARM64_REG_SP, SP - 0x1000)
        self.set(30, end)
        for reg, v in regs.items():
            self.set(int(reg[1:]), v)
        self.m.emu_start(pc, end, count=limit)
        assert self.m.reg_read(arm.UC_ARM64_REG_PC) == end

    def boot(self, old):
        if old:
            # Reproduce the ninth initializer immediately before TLS allocation.
            self.put(0xEE1DBC, "I", branch(0xEE1DBC, CAVE + 0x800))
            self.put(
                CAVE + 0x800,
                "6I",
                # Original Ounce2NX veneer at 97a182a, relocated to an unused test slot.
                0xD2997E09,
                0xF2A050E9,
                0x8B0903C9,
                0x5280006A,
                0xB900012A,
                branch(CAVE + 0x814, 0x2BAF700, False),
            )
        self.run(0xEE1D70, 0xEE1E24)
        cores = 3 if old else 6
        assert self.get(0x375E9B0, "I") == self.get(0x375E9B4, "I") == cores
        assert self.get(0x37BE94C, "I") == (1 << cores) - 2
        self.put(TABLE, "Q", 0x35A0140)
        self.run(0x697E54, 0xB30920, x19=BATCH, x22=TABLE, x23=JOBS, x24=POOL)
        assert self.callback_seen
        desc = self.x(1)
        assert self.get(desc + 16, "I") == 0x3E
        # independent frame for the table constructor after unrelated setup
        self.m.mem_write(TABLE + 16, bytes(self.m.mem_read(desc, 32)))
        self.m.mem_write(SP - 0x1000, bytes(0x200))
        self.run(0xB30C88, 0xB30FA4, x19=TABLE + 16, x20=POOL, x29=SP - 0xF80)
        count = self.get(POOL + 0x28, "I")
        base = self.get(POOL + 0x30)
        rows = [self.get(base + i * 0x88) for i in range(count)]
        assert count == 5 and list(map(bool, rows)) == [i < cores - 1 for i in range(5)]
        print("manager worker slots", list(map(bool, rows)))
        try:
            self.run(0x5D01A0, 0x5D01E4, x19=POOL)
        except uc.UcError as e:
            assert e.errno == uc.UC_ERR_READ_UNMAPPED and old
            assert self.m.reg_read(arm.UC_ARM64_REG_PC) == 0x5D01C4
            assert (self.x(0), self.x(20), self.x(21), self.x(30)) == (
                0,
                0x110,
                2,
                0x5D01D0,
            )
        else:
            assert not old and self.x(21) == 5
        assert [a for pc, a, *_ in self.log if pc == 0x5C78D0] == rows[: cores - 1]

    def ctor(self, pc, include, baseline=False, *, capacity=None):
        if baseline:
            # Only the original game instructions for this constructor call.
            self.put(pc, "I", program()[1][pc])
        self.baseline = baseline
        owner = TABLE + 0x400
        self.put(0x375E9B4, "I", 6)
        self.capacity = capacity
        if capacity is not None:
            # Execute the actual batch allocator, including its four ready
            # queues. The graph has room for a terminal edge per job.
            self.put(TABLE, "5H", capacity, 16, 0, 64, 2 * capacity)
            self.run(
                0xDCB790,
                0x90000,
                x0=BATCH,
                x1=JOBS,
                x2=TABLE,
                limit=30000 + 40 * capacity,
            )
            assert self.get(BATCH, "I") == capacity and self.get(BATCH + 8)
        else:
            self.put(BATCH, "I", 64)
        store, reg = BATCH_STORES[pc]
        self.set(reg, BATCH)
        self.run(store, store + 4, x19=owner)
        assert self.get(owner + OWNER_BATCH[pc]) == BATCH
        self.width = max(64, capacity or 0)
        self.worker_count = include + (5 if baseline else 2)
        self.table_size = self.worker_count * 8
        if not baseline:
            self.table_size += (self.worker_count + 1) * self.width * 8
        self.put(0x37BE6A8, "Q", JOBS)
        self.put(TABLE, "QQB", 0, 0, include)
        self.put(
            TABLE + 32, "III", 16, 0xFFFFFFFF, 0x100000 if pc == 0xDCD504 else 0x80000
        )
        self.put(JOBS, "Q", JOBS + 8)
        self.put(JOBS + 8 + 0x30, "Q", 0x3F18E0)
        self.run(pc, pc + 4, x0=POOL, x1=JOBS, x2=TABLE, x19=owner)
        expected = [1] * include + [2, 4] + ([8, 16, 32] if baseline else [])
        assert self.get(POOL, "I") == self.get(POOL + 4, "I") == len(expected)
        assert [t[3] for t in self.log if t[0] == 0x2BAEBA0] == expected
        assert sum(t[0] == 0x71F000 for t in self.log) == len(expected)

        assert self.get(POOL + 8) == self.table
        self.check_ring(POOL + 16, 0)
        self.check_bounds()
        self.include = include
        self.put(0x37BE968, "I", 0x77)

    def check_ring(self, ctx, index):
        base = self.table + (self.worker_count + index * self.width) * 8
        assert self.get(ctx + 0x18) == (ctx + 0x2C if self.baseline else base)
        assert self.get(ctx + 0x20, "I") == (8 if self.baseline else self.width)
        assert self.get(ctx + 0x24) == 0  # head and queued count

    def check_bounds(self):
        for address in (self.table - 16, self.table + self.table_size):
            assert self.m.mem_read(address, 16) == b"\xa5" * 16

    def fill_rings(self):
        # Exercise the original locked producer through one wrap of
        # every ring, including the very last byte of the allocation.
        self.stubs.update((0x2BAE090, 0x2BAE0A0))
        self.put(BATCH + 0x30, "IIQ", 1, 1, TABLE + 256)
        contexts = [POOL + 16] + [
            self.get(self.get(self.table + 8 * i) + 8) + 0xD8
            for i in range(self.worker_count)
        ]
        for index, ctx in enumerate(contexts):
            self.put(TABLE + 256, "Q", ctx)
            self.put(ctx + 8, "Q", JOBS)  # occupied mailbox
            self.put(ctx + 0x24, "I", 61)
            lane = self.get(ctx + 0xF8, "I")
            for offset in range(64):
                ptr = JOBS + 8 * (1 + index * 64 + offset)
                self.run(0x259C170, 0x90000, x0=BATCH, x1=lane, x2=ptr)
                assert self.x(0) == 1 and self.get(ctx + 0x28, "I") == offset + 1
        for index, ctx in enumerate(contexts):
            base = self.get(ctx + 0x18)
            for offset in range(64):
                expected = JOBS + 8 * (1 + index * 64 + offset)
                assert self.get(base + 8 * ((61 + offset) % 64)) == expected
            self.put(ctx + 8, "Q", 0)
            self.put(ctx + 0x24, "Q", 0)
        self.check_bounds()

    def destroy(self):
        # Run the pool destructor and its table release. Intercept thread
        # shutdown, per-object deletion, SDK cleanup and the heap free.
        stop, delete, release = 0x71F730, 0x281C140, 0x1A3A30
        self.stubs.update(
            (stop, delete, release, 0x1A3BF0, 0x2BADE20, 0x45C2E0, 0x8070E0)
        )
        workers = [
            self.get(self.get(self.table + 8 * i) + 8) for i in range(self.worker_count)
        ]
        self.log.clear()
        self.run(0x281BD70, 0x90000, x0=POOL)
        events = [
            (pc, ptr) for pc, ptr, *_ in self.log if pc in (stop, delete, release)
        ]
        expected = [(pc, obj) for obj in workers for pc in (stop, delete)]
        assert events == expected + [(release, self.table)]
        assert self.get(POOL) == self.get(POOL + 8) == 0
        self.check_bounds()

    def kick(self, pc, mask, core=0, samples=()):
        self.log.clear()
        self.identity(core, samples)
        self.m.mem_write(BATCH, bytes(0xF0))
        self.put(POOL + 0x110, "I", mask)
        self.put(BATCH + 0x30, "IIQ", 0, 6, TABLE + 256)
        self.put(BATCH, "IIQ", 6, 0, JOBS + 1024)
        self.put(BATCH + 0xA0, "I", 6)
        for j in range(6):
            pin = 0x21 if j == 0 and not self.include and core else j
            self.put(JOBS + 1024 + j * 56 + 12, "I", pin)
        end = pc + 4 if pc != ASYNC else pc + 24
        self.run(pc, end, x0=POOL, x1=BATCH)
        count = self.get(POOL, "I")
        table = self.get(POOL + 8)
        batch = self.get(POOL + 0x120)
        assert batch == BATCH
        mask0 = self.get(POOL + 0x110, "I")
        participants = [
            self.get(self.get(TABLE + 256 + 8 * i) + 0xF8, "I")
            for i in range(self.get(BATCH + 0x30, "I"))
        ]
        workers = [self.get(self.get(table + 8 * i) + 8) for i in range(count)]
        live = [
            p
            for p in workers
            if (1 << self.get(p + 0x210, "I")) & mask0
            and self.get(p + 0x210, "I") != core
        ]
        assert participants == [core] + [self.get(p + 0x210, "I") for p in live]
        assert self.get(POOL + 0x114, "I") == len(live) + 1
        assert self.get(POOL + 0x118, "I") == sum(1 << workers.index(p) for p in live)
        for j in range(6):
            pin = self.get(JOBS + 1024 + j * 56 + 12, "I")
            if mask & (1 << j) and pin != 0x21:
                assert pin in participants
        assert [a - 0x28 for t, a, *_ in self.log if t == 0x2BB0760] == (
            live if pc != ASYNC else []
        ), (hex(pc), mask, live, [(hex(t), hex(a)) for t, a, *_ in self.log])
        for p in live:
            self.run(0x8E730, 0x90000, x0=p, x1=1)
        if pc == 0x8C700:
            self.run(0x8C724, 0x8C7E0, x20=POOL)
        else:
            self.run(0x8E4E0, 0x90000, x0=POOL)
        self.check_identity()
        assert self.get(POOL + 0x108, "I") == core
        assert [a for t, a, *_ in self.log if t == 0x2BB0190] == [
            p + 0x200 for p in live
        ]
        assert [a for t, a, *_ in self.log if t == 0x2BB01C0] == [
            p + 0x200 for p in live
        ]

    def inline(self, edges=(), *, deliver=True, source=None, executions=1):
        # A pool that omits worker zero can pin a task to zero only
        # when the caller owns it. Keep other tasks unrestricted there.
        if source is None:
            source = [0 if self.include or self.caller == 0 else 31, 1, 2, 3, 4, 5, 31]
        n = len(source)
        # The engine appends one terminal edge per job as well as the
        # explicit dependencies. Keep room for both and the ready ring.
        capacity = max(32, 1 << (n + len(edges) + 6).bit_length())
        self.log.clear()
        graph = self.alloc(0x100)
        nodes = self.alloc(n * 8)
        self.put(graph + 8, "IIQ", n, n, nodes)
        for i in range(n):
            node = self.alloc(0x40)
            self.put(nodes + 8 * i, "Q", node)
            self.put(node + 4, "H", executions)
            self.put(node + 7, "B", source[i])
            self.put(node + 8, "Q", 0x10000 + i)
        if edges:
            links = self.alloc(8 * len(edges))
            self.put(graph + 0x30, "IIQ", len(edges), len(edges), links)
            for i, (parent, child) in enumerate(edges):
                edge = self.alloc(16)
                self.put(links + 8 * i, "Q", edge)
                self.put(edge, "HH", parent, child)
        if self.capacity is None:
            self.m.mem_write(BATCH, bytes(0xF0))
            # Synthetic batch used for repeated, differently sized graphs.
            self.put(BATCH + 0xB8, "II", 0x8000FFFF, 0x21)
            self.put(BATCH + 0xE8, "I", 0x21)
            for off in (0, 0x10, 0x20, 0x40, 0x58, 0x70, 0x88):
                self.put(BATCH + off, "IIQ", capacity, 0, self.alloc(capacity * 56))
            self.put(BATCH + 0x30, "IIQ", 0, 6, TABLE + 256)
        else:
            assert n <= self.capacity and n + len(edges) <= self.get(BATCH + 0x10, "I")
        self.run(
            0x8D520,
            0x90000,
            x0=POOL,
            x1=BATCH,
            x2=graph,
            limit=30000 + 300 * (n + len(edges)),
        )
        count = self.get(BATCH + 0xA0, "I")
        assert count == n and self.get(BATCH + 0xA8, "I") == n
        jobs = self.get(BATCH + 8)
        assert [self.get(jobs + 56 * i) for i in range(n)] == [
            0x10000 + i for i in range(n)
        ]
        # Slot zero belongs to the caller. These participants are read
        # from the actual list published by the original dispatcher.
        self.members = self.get(BATCH + 0x38)
        ids = [
            self.get(self.get(self.members + 8 * i) + 0xF8, "I")
            for i in range(self.get(BATCH + 0x30, "I"))
        ]
        pins = [self.get(jobs + 56 * i + 12, "I") for i in range(n)]
        expected = [self.caller] + [
            i
            for i in range(1 - self.include, 6 if self.baseline else 3)
            if i != self.caller
        ]
        assert ids == expected, (self.samples, ids, expected)
        for original, pin in zip(source, pins):
            if original == 31:
                assert pin == 0x21
            elif original in ids:
                assert pin == original
            else:
                assert pin in ids
        if not deliver:
            return ids, pins
        # Exercise the actual pin lookup and empty-mailbox delivery.
        for i, pin in enumerate(pins):
            if pin == 0x21:
                continue
            ctx = self.get(self.members + 8 * ids.index(pin))
            self.put(ctx + 8, "Q", 1)
            self.run(0x259C170, 0x90000, x0=BATCH, x1=pin, x2=jobs + 56 * i)
            assert self.x(0) == 1 and self.get(ctx + 8) == jobs + 56 * i
            assert self.log[-1][:2] == (0x2BB0190, ctx + 0xD0)
            self.put(ctx + 8, "Q", 0)


class ScheduledBatch(Runner):
    """Execute the engine worker loops with cooperative CPU contexts.

    The task bodies are synthetic callbacks. Yield between callbacks or after
    an idle timeout. A completion wait can advance only after its real signal.
    No OS race or performance claims follow from this scheduler.
    """

    CALLBACK = CAVE + 0xC00
    DIAMOND = ((0, 4), (2, 5), (4, 6), (5, 6))
    WAIT, SIGNAL, IDLE_WAIT = 0x2BB01C0, 0x2BB0190, 0x2BB01B0
    lane = None

    def hook(self, m, pc, size, data):
        if self.lane is None:
            return super().hook(m, pc, size, data)
        if pc not in self.stubs:
            return
        if pc == self.SIGNAL:
            self.signals.append(self.x(0))
        elif pc == self.WAIT:
            if self.x(0) not in self.signals:
                m.emu_stop()
                return
            self.joins.append(self.x(0))
        elif pc == self.CALLBACK:
            self.calls.append((self.tasks[self.x(0)], self.lane))
        super().hook(m, pc, size, data)
        if pc in (self.IDLE_WAIT, self.CALLBACK):
            m.emu_stop()

    def schedule(
        self, order, edges=DIAMOND, *, inline_join=False, source=None, executions=1
    ):
        ids, pins = self.inline(
            edges, deliver=False, source=source, executions=executions
        )
        self.signals, self.joins, self.tasks, self.calls = [], [], {}, []
        # Run the real worker loop. Only intercept the synthetic callback,
        # mutexes, empty-queue delays and SDK services.
        self.stubs.discard(0x8E780)
        self.stubs.update(
            (0x2BAE090, 0x2BAE0A0, self.IDLE_WAIT, 0x2BAF1E0, 0x2BAF200, self.CALLBACK)
        )
        self.put(0x37BE6F8, "I", 1)  # sleep interval already initialized
        vtable = self.alloc(32)
        self.put(vtable + 16, "Q", self.CALLBACK)
        jobs = self.get(BATCH + 8)
        for i in range(len(pins)):
            task = self.alloc(64)
            self.tasks[task] = i
            self.put(task, "Q", vtable)
            self.put(jobs + i * 56, "Q", task)
        participants = [self.get(self.members + 8 * i) for i in range(len(ids))]
        contexts = {}
        for slot, ctx in enumerate(participants):
            self.m.reg_write(arm.UC_ARM64_REG_SP, SP + 0x2000 * slot)
            self.set(30, 0x90000)
            self.set(0, ctx - 0xD8 if slot else POOL)
            self.set(1, 1)
            entry = 0x8E730 if slot else 0x8E4E0
            if not slot and inline_join:
                self.set(20, POOL)
                entry = 0x8C724
            self.m.reg_write(arm.UC_ARM64_REG_PC, entry)
            contexts[slot] = self.m.context_save()
        self.initial_backlog = None
        for _ in range(max(64, 8 * len(pins) * executions)):
            if not contexts:
                break
            for slot in order:
                if slot not in contexts:
                    continue
                self.lane = ids[slot]
                done = 0x8C7E0 if inline_join and not slot else 0x90000
                self.m.context_restore(contexts[slot])
                pc = self.m.reg_read(arm.UC_ARM64_REG_PC)
                # In the full-batch test a producer can fill the destination
                # before it gets a turn. Still yield on idle waits and callbacks.
                limit = 12000 + 400 * (self.capacity or 0)
                self.m.emu_start(pc, done, count=limit)
                if self.capacity and self.initial_backlog is None:
                    self.initial_backlog = [
                        self.get(ctx + 0x28, "I") for ctx in participants
                    ]
                if self.m.reg_read(arm.UC_ARM64_REG_PC) == done:
                    del contexts[slot]
                else:
                    contexts[slot] = self.m.context_save()
        assert not contexts, (order, list(contexts), self.calls)
        self.check_identity()
        assert [self.get(ctx + 0xF8, "I") for ctx in participants] == ids
        executed = [task for task, lane in self.calls]
        assert sorted(executed) == sorted(list(range(len(pins))) * executions), (
            self.calls
        )
        last = {task: pos for pos, task in enumerate(executed)}
        assert all(last[a] < executed.index(b) for a, b in edges)
        assert all(pins[task] in (lane, 0x21) for task, lane in self.calls)
        assert self.joins == [ctx - 0xD8 + 0x200 for ctx in participants[1:]]
        assert all(self.signals.count(event) == 1 for event in self.joins)
        assert all(self.get(ctx + 0x28, "I") == 0 for ctx in participants)
        self.check_bounds()
        self.lane = None
        return len(self.joins)


def varying_stress(images):
    # Vary graph size and omit some participants for up to two turns.
    # All participants get an opportunity on every third turn.
    rng = random.Random(517917504)

    class Order:
        turn = 0

        def __iter__(self):
            self.turn += 1
            slots = list(range(4))
            rng.shuffle(slots)
            if self.turn % 3:
                slots = slots[: rng.randint(1, 4)]
            return iter(slots)

    calls = joins = 0
    for i in range(216):
        include, caller = i % 2, (i // 2) % 6
        n = (2, 5, 9, 15, 21, 28)[(i // 12) % 6]
        batch = ScheduledBatch(*images)
        batch.ctor(CTORS[i // 72], include)
        batch.identity(caller, (caller, rng.randrange(6), rng.randrange(6)))
        first = 0 if include or caller == 0 else 1
        mode = (i // 3) % 4
        if mode == 0:
            pins = [rng.randrange(3, 6)] * n
        elif mode == 1:
            pins = [31] * n
        else:
            pins = [rng.choice([*range(first, 6), 31]) for _ in range(n)]
        if i % 4 == 0:
            edges = []
        elif i % 4 == 1:
            edges = [(k - 1, k) for k in range(1, n)]
        elif i % 4 == 2:
            edges = [(0, k) for k in range(1, n)]
        else:
            edges = [(rng.randrange(k), k) for k in range(1, n) if rng.randrange(3)]
        joins += batch.schedule(Order(), edges, inline_join=i % 3 == 0, source=pins)
        calls += len(batch.calls)
        batch.destroy()
        del batch
        if i % 4 == 3:
            gc.collect()
    assert (calls, joins) == (2880, 450)
    print(
        f"PASS 216 variable graphs and releases, {calls} tasks, {joins} worker completions"
    )


def wide_stress(images):
    # One destination receives an entire six-lane burst, then the
    # number of entries in a full enlarged ring. None may be lost.
    count = calls = signals = 0
    for pc, include, caller, n in product(CTORS, (0, 1), (0, 1, 4), (54, 64)):
        batch = ScheduledBatch(*images)
        batch.ctor(pc, include)
        batch.identity(caller, (caller, (caller + 1) % 6, (caller + 2) % 6))
        signals += batch.schedule(
            range(4), (), source=[5] * n, inline_join=bool(include)
        )
        assert all(lane == 2 for _, lane in batch.calls)
        calls += len(batch.calls)
        batch.destroy()
        count += 1
        del batch
        if count % 3 == 0:
            gc.collect()
    assert (count, calls, signals) == (36, 2124, 72)
    print(
        f"PASS {count} wide bursts and releases, {calls} tasks, {signals} worker completions"
    )


def capacity_stress(images):
    # Give one participant the entire ready graph before its first turn.
    # Include non-power-of-two widths and the three observed setup sizes.
    cases = list(product(CTORS, (0, 1), (65, 66, 127)))
    cases.extend(((0xDCB560, 1, 4800), (0xDCB704, 1, 1536), (0xDCD504, 0, 1536)))
    calls = signals = 0
    for pc, include, n in cases:
        batch = ScheduledBatch(*images)
        batch.ctor(pc, include, capacity=n)
        batch.identity(0, (0, 1, 2))
        # Start an empty ring near the end of its allocation. Test wrap
        # through the last slot of the last worker, including odd widths.
        row = batch.get(batch.table + (batch.worker_count - 1) * 8)
        target = batch.get(row + 8) + 0xD8
        assert batch.get(target + 0x28, "I") == 0
        batch.put(target + 0x24, "I", n - 3)
        signals += batch.schedule(
            range(4), (), source=[5] * n, inline_join=bool(include)
        )
        # Lane two has one job in its mailbox, then all remaining jobs in FIFO order.
        assert batch.initial_backlog == [0, 0, n - 1]
        assert batch.calls == [(i, 2) for i in range(n)]
        assert batch.get(target + 0x24, "I") == n - 4
        calls += len(batch.calls)
        batch.destroy()
        del batch
        gc.collect()
    assert (len(cases), calls, signals) == (21, 9420, 42)
    print(
        f"PASS 21 full native batches and releases, {calls} tasks, {signals} worker completions"
    )


def repeat_stress(images):
    # The unrestricted jobs use the engine's repeat queue. All parent
    # callbacks must run before a dependent job becomes ready.
    count = calls = signals = 0
    for pc, baseline, repeat in product(CTORS, (True, False), (2, 3, 8)):
        batch = ScheduledBatch(*images)
        batch.ctor(pc, int(pc != 0xDCD504), baseline, capacity=66)
        signals += batch.schedule(range(6), source=[31] * 66, executions=repeat)
        calls += len(batch.calls)
        count += 1
        batch.destroy()
        del batch
        gc.collect()
    assert (count, calls, signals) == (18, 5148, 63)
    print(
        f"PASS 18 repeated native batches and releases, {calls} tasks, {signals} worker completions"
    )


def pressure_stress(images):
    # Each source lane fits the original mailbox + eight queued pointers.
    # After projection, the competing jobs all target one participant.
    cases = ((0, [1, 3, 4] * 5), (1, [1, 4] * 8), (0, [1, 3, 4] * 9), (1, [2, 5] * 6))
    count = calls = signals = 0
    for pc, (include, pins), baseline in product(CTORS, cases, (True, False)):
        batch = ScheduledBatch(*images)
        batch.ctor(pc, include, baseline)
        signals += batch.schedule(range(6), (), source=pins)
        calls += len(batch.calls)
        batch.destroy()
        count += 1
        del batch
        gc.collect()
    assert (count, calls, signals) == (24, 420, 84)
    print(
        f"PASS {count} paired pressure runs and releases, {calls} tasks, {signals} worker completions"
    )


def migration_stress(images):
    # Cover stable TLS, and all (publish, exclude, join) observations
    # without TLS. The six lanes are logical, including folded affinities.
    samples = [()] * 6 + list(product(range(6), repeat=3))
    count = joins = 0
    for include, inline_join in product((0, 1), repeat=2):
        for i, triple in enumerate(samples):
            caller = triple[0] if triple else i
            batch = ScheduledBatch(*images)
            batch.ctor(CTORS[i % len(CTORS)], include)
            batch.identity(caller, triple)
            order = range(4) if i % 2 else reversed(range(4))
            joins += batch.schedule(tuple(order), inline_join=inline_join)
            count += 1
            del batch
            if count % 5 == 0:
                gc.collect()
    assert (count, joins) == (888, 1850)
    print(
        f"PASS {count} caller schedules, {count * 7} tasks, {joins} worker completions"
    )


def reuse_stress(images):
    # Keep each pool and its worker contexts alive through successive
    # batches. Alternate caller ownership, ready graphs and join paths.
    count = joins = 0
    for pc, include in product(CTORS, (0, 1)):
        batch = ScheduledBatch(*images)
        batch.ctor(pc, include)
        for i in range(36):
            caller = i % 6
            samples = (caller, (caller + 1) % 6, (caller + 2) % 6) if i % 4 else ()
            batch.identity(caller, samples)
            edges = ScheduledBatch.DIAMOND if i % 2 else ()
            joins += batch.schedule((3, 0, 2, 1), edges, inline_join=bool(i & 2))
            count += 1
        del batch
        gc.collect()
    assert (count, joins) == (216, 450)
    print(f"PASS {count} reused batches, {count * 7} tasks, {joins} worker completions")


def stress(images):
    # Forward edges form acyclic graphs. Cover a chain, fan-in, fan-out,
    # all dependencies and five deterministic subsets of those edges.
    complete = tuple(combinations(range(7), 2))
    graphs = [
        ScheduledBatch.DIAMOND,
        tuple((i, i + 1) for i in range(6)),
        tuple((i, 6) for i in range(6)),
        tuple((0, i) for i in range(1, 7)),
        complete,
    ]
    rng = random.Random(917504)
    for i in range(5):
        graphs.append(tuple(edge for edge in complete if rng.randrange(4) <= i % 3))
    assert all(graphs) and len(set(graphs)) == 10
    count = 0
    for edges, pc, include, order in product(
        graphs, CTORS, (0, 1), permutations(range(3))
    ):
        batch = ScheduledBatch(*images)
        batch.ctor(pc, include)
        batch.schedule(order, edges)
        count += 1
        del batch
        if count % 5 == 0:
            gc.collect()  # Unicorn hook cycles retain entire guest images.
    assert count == 360
    print(
        f"PASS {count} cooperative schedules, {count * 7} tasks, {count * 2} worker completions"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exefs", type=Path)
    parser.add_argument(
        "--bundle",
        type=Path,
        help="verify the extracted Actions bundle for this checkout and replay its game.ini",
    )
    parser.add_argument(
        "--stress", action="store_true", help="run graph and caller migration schedules"
    )
    if not __debug__:
        parser.error("assertions are required")
    args = parser.parse_args()
    if uc is None:
        parser.error("install unicorn==2.1.4 for the private ARM64 replay")
    images = prepare(args.exefs, args.bundle)
    for old in (True, False):
        Runner(*images).boot(old)
    orders = permutations(range(3))
    for pc in CTORS:
        for include in (0, 1):
            Runner(*images).ctor(pc, include, baseline=True)
            batch = ScheduledBatch(*images)
            batch.ctor(pc, include)
            batch.schedule(next(orders))
            r = Runner(*images)
            r.ctor(pc, include)
            r.fill_rings()
            r.inline()
            for kick in KICKS:
                for mask in range(64):
                    r.kick(kick, mask)
                for core in range(6):
                    r.kick(kick, 63, core)
                    r.kick(kick, 63, core, (core, (core + 1) % 6, (core + 2) % 6))
            r.destroy()
    print(
        "PASS ninth abort replay, five valid slots, six scheduled dependency graphs, inline delivery, 1536 mask cases, 288 caller cases and six ring wrap checks"
    )
    if args.stress:
        stress(images)
        migration_stress(images)
        reuse_stress(images)
        pressure_stress(images)
        varying_stress(images)
        wide_stress(images)
        capacity_stress(images)
        repeat_stress(images)


if __name__ == "__main__":
    main()

"""Run the linked Switch GPU budget, reclaim visitor and packed reader.

Mock the system calls, reclaim pass and physical map operation. Use guest
address alignments and read lengths from the MKW launch reports, with
synthetic data. No filesystem, game image or title keys are needed.
"""

import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from unicorn.arm64_const import UC_ARM64_REG_TPIDRRO_EL0

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_nvn import DATA, LR, PC, X0, Runtime, uc

ROOT = Path(__file__).resolve().parents[2]
MiB = 1 << 20


def layout_ipc():
    """Use the target compiler for ABI layout, just like verify_nvn."""
    layout = """
#include <stddef.h>
#include "o2n/ipc.h"
const unsigned values[] __attribute__((section(".testlayout"))) = {
offsetof(O2nIpcCall,parsed),offsetof(O2nIpcCall,iface),offsetof(O2nIpcCall,req),
O2N_IF_FS_ROM_STORAGE, offsetof(O2nIpcMsg,recv_addr), offsetof(O2nIpcMsg,recv_size) };
"""
    with tempfile.TemporaryDirectory() as tmp:
        obj, raw = Path(tmp) / "ipc.o", Path(tmp) / "ipc.bin"
        subprocess.run(
            ["aarch64-none-elf-gcc", "-x", "c", "-", "-c", "-o", obj, "-Iinclude"],
            input=layout,
            text=True,
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            ["aarch64-none-elf-objcopy", "-O", "binary", "-j", ".testlayout", obj, raw],
            check=True,
        )
        return struct.unpack("<6I", raw.read_bytes())


def exercise_census(elf):
    """Count lazy chunks once across late pools, aliases and shared windows."""
    records = []

    class Census(Runtime):
        def intercept(self, cpu, pc, size, name):
            if name == "o2n_log":
                fmt = bytes(cpu.mem_read(cpu.reg_read(X0 + 1), 160)).split(b"\0")[0]
                if fmt.startswith(
                    (b"memory: pool %u (", b"memory: lazy chunk coverage")
                ):
                    records.append(tuple(cpu.reg_read(X0 + i) for i in range(2, 8)))
            super().intercept(cpu, pc, size, name)

    runtime = Census(elf)
    m, S, off = runtime.cpu, runtime.sym, runtime.layout
    base, chunk = 0x3100000000, 65536
    cap = 514 * MiB
    bitmap, state = DATA + 4096, S["g_o2n_commit"]
    assert runtime.call("o2n_commit_init", state, base, cap, 16, bitmap, DATA + 8192)
    m.mem_write(state + 8, struct.pack("<Q", cap))
    # 16 MiB up front and 2 MiB straddling the 512 MiB census boundary.
    m.mem_write(bitmap, b"\xff" * 32)
    m.mem_write(bitmap + 1022, b"\xff" * 4)
    nvn = S["g_nvn"]
    m.mem_write(nvn + off["top"], struct.pack("<I", 1782))

    def pool(slot, start, size):
        p = nvn + off["pools"] + (slot - 1) * off["pool_size"]
        m.mem_write(p + off["pool_used_at"], struct.pack("<I", 1))
        m.mem_write(p + off["pool_cpu_at"], struct.pack("<Q", base + start))
        m.mem_write(p + off["pool_size_at"], struct.pack("<Q", size))

    for i in range(8):
        pool(i + 1, i * MiB, MiB)
    pool(9, 0, MiB)
    pool(1780, 8 * MiB, 4 * MiB)
    pool(1782, 10 * MiB, 2 * MiB)
    pool(20, 21 * MiB, 80 * MiB)  # untouched reservation
    pool(21, 13 * MiB + 4096, 9 * chunk)  # spans ten chunks
    pool(22, 512 * MiB - 4096, 8192)
    pool(23, 12 * MiB, 4096)  # one chunk already inside a shared window
    m.mem_write(S["g_share_top"], struct.pack("<I", 1))
    m.mem_write(S["g_share"], struct.pack("<QQ", base + 12 * MiB, 4 * chunk))

    def sample(cpu, pc, size, unused):
        assert cpu.reg_read(X0 + 1) == 4096
        cpu.reg_write(X0, int(cpu.reg_read(X0) % chunk < 8192))
        cpu.reg_write(PC, cpu.reg_read(LR))

    addr = S["o2n_safe_all_zero"]
    m.hook_add(uc.UC_HOOK_CODE, sample, begin=addr, end=addr)
    for safe in (0, 1):
        m.mem_write(S["g_safe_reads"], bytes([safe]))
        records.clear()
        runtime.call("o2n_nvn_mem_status", 1)
        assert [r[0] for r in records[:-1]] == [1780, 1782, 1, 2, 3, 4, 5, 6], records
        assert [r[3] for r in records[:2]] == [4, 2]
        # 12 MiB in large pools plus 10 + 2 + 4 unique chunks. Only
        # sampled chunk 244 lies outside. No safe reads means no samples.
        assert records[-1][:5] == (13, 5, 2 * safe, 16 * safe, 61), records
    print(
        "PASS linked NVN census, late slots, overlaps, boundary, shared windows and samples"
    )


def exercise(elf):
    runtime = Runtime(elf)
    m = runtime.cpu
    S = runtime.sym

    def write(a, fmt, *args):
        m.mem_write(a, struct.pack("<" + fmt, *args))

    def hook(addr, func):
        def call(m, pc, size, _):
            res = func(*[m.reg_read(X0 + i) for i in range(4)])
            m.reg_write(X0, res or 0)
            m.reg_write(PC, m.reg_read(LR))

        m.hook_add(uc.UC_HOOK_CODE, call, begin=addr, end=addr)

    # GetInfo selectors 6 and 7 report the process limit and current use.
    def info(dst, typ, handle, sub):
        assert typ in (6, 7)
        write(dst, "Q", 3285 * MiB - (space if typ == 7 else 0))

    def do_map(addr, n, *args):
        assert n == 65536
        mapped.append(addr)
        return fail

    def reclaim(n, f, *args):
        passes.append(n)
        return 0

    hook(S["svcGetInfo"], info)
    hook(S["o2n_reclaim_now"], reclaim)
    hook(DATA + 0x5000, do_map)

    space = 102 * MiB
    base = 0x3100000000
    mapped, passes = [], []
    state = S["g_o2n_commit"]
    assert (
        runtime.call(
            "o2n_commit_init", state, base, MiB, 16, DATA + 0x1000, DATA + 0x5000
        )
        == 1
    )
    write(state + 8, "Q", MiB)
    write(state + 28, "I", 1)
    fail = 0

    def attempt(offset, n, flags=0x21):
        m.mem_write(DATA, bytes(512))
        fields = [
            ("used", "I", 1),
            ("flags", "I", flags),
            ("cpu", "Q", base + offset),
            ("size", "Q", n),
        ]
        for field, fmt, value in fields:
            write(DATA + runtime.layout["pool_" + field + "_at"], fmt, value)
        return runtime.call("o2n_nvn_commit", DATA, 1, base + offset, n)

    assert attempt(0x33000, 0x9000) and not mapped
    runtime.call("o2n_nvn_set_small_pool_budget", 512)
    for offset, n, free in [
        (0x33000, 0x9000, 102),
        (0x54000, 0x1000, 88),
        (0x5A000, 0x19000, 84),
    ]:
        space = free * MiB
        assert attempt(offset, n) == 0
    assert mapped == [base + i * 65536 for i in (3, 5, 6, 7)], mapped
    assert len(passes) == 4 and runtime.ptr(S["g_small_pool_left"]) == 192 * 1024
    space = 80 * MiB
    assert attempt(0x82000, 0x1000)
    space = 81 * MiB
    assert attempt(0x82000, 0x1000, 0x22)
    fail = 0xD401
    assert attempt(0x82000, 0x1000) == 0xD401
    assert runtime.ptr(S["g_small_pool_left"]) == 128 * 1024
    fail = 0
    assert not attempt(0x8F000, 0x2000)
    assert attempt(0xA0000, 4096)
    assert len(mapped) == 7
    print(
        "PASS linked GPU map paths, three address spans, four unique 64 KiB chunks, 320 KiB charged, floor, error and exhaustion"
    )

    # Keep the original parsed IStorage destination in the live request.
    # The TLS buffer changes to an IFile request, a reply and a short read.
    parsed, iface, req, rom, ra, rs = layout_ipc()
    tls = DATA + 0x10000
    c = DATA + 0x11000
    dst = 0x320001FBA0
    length = 0x45C700

    def descriptor(n, offset=0):
        ptr = dst + offset
        m.mem_write(tls, bytes(0x100))
        write(
            tls,
            "5I",
            4 | (1 << 24),
            16,
            n,
            ptr & 0xFFFFFFFF,
            1 | (((ptr >> 32) & 15) << 28) | ((ptr >> 36) << 2),
        )
        write(tls + 32, "4I", 1 | (32 << 16), 123, 0, 0)
        write(tls + 48, "4IQQ", 0x49434653, 0, 0, 0, 0x2D0CF5690, n)

    descriptor(length)
    assert runtime.call("o2n_ipc_parse", tls, 0x100, 0, c + req) == 0
    assert runtime.ptr(c + req + ra) == dst and runtime.ptr(c + req + rs) == length
    write(c + parsed, "B", 1)
    write(c + iface, "I", rom)
    slot = S["g_inflight"]
    # Inflight in gate.c has TLS, ready, SVC, eight arguments and the live call.
    write(slot, "QII8QQ", tls, 1, 0x21, *[0] * 8, c)

    def query(mi, pi, addr, *args):
        if addr != tls:
            return 0xD401
        write(mi, "QQIIIIII", tls, 4096, 5, 0, 3, 0, 0, 0)
        write(pi, "I", 0)
        return 0

    hook(S["svcQueryMemory"], query)
    held = []
    hook(DATA + 0x6000, lambda ctx, a, b, d: held.append((a, b)))
    for n in (0x400000, 0, 0x5C700):
        held.clear()
        offset = 0x400000 if n == 0x5C700 else 0
        if n:
            descriptor(n, offset)
        else:
            m.mem_write(tls, bytes(0x100))
        assert runtime.call("o2n_gate_inflight", DATA + 0x6000, 0)
        assert (dst, length) in held, held
        if n:
            assert (dst + offset, n) in held
    write(slot + 80, "Q", 0)
    held.clear()
    assert runtime.call("o2n_gate_inflight", DATA + 0x6000, 0)
    assert (dst, length) not in held
    print(
        "PASS linked IPC descriptor, full outer coverage during 4 MiB read, reply and tail, then release"
    )

    # Six packed file handles, B descriptors, domain replies and one TLS area.
    m.reg_write(UC_ARM64_REG_TPIDRRO_EL0, tls)
    m.mem_map(dst & ~4095, 0x480000)
    p = DATA + 0x20000
    split = 0xFFFF0000
    total = 0x578BDEB60
    write(p, "III4xQQ", 2, 0x501, 6, p + 64, p + 512)
    for i in range(6):
        write(p + 64 + 32 * i, "III4xQQ", i + 2, 0x501 + i, 0, 0, 0)
        write(p + 512 + 8 * i, "Q", min(total - split * i, split))
    runtime.call("o2n_romfs_io_set_packed", p, total)

    # Only the storage service is synthetic. The linked caller assembles
    # each request, chooses the part, validates replies and advances offsets.
    def mock_send(session, *args):
        x = m.mem_read(tls, 0x100)
        n, lo, hi = struct.unpack_from("<III", x, 8)
        target = lo | ((hi >> 28) << 32) | (((hi >> 2) & 0x3FFFFF) << 36)
        (obj,) = struct.unpack_from("<I", x, 36)
        magic, _, cmd, _ = struct.unpack_from("<4I", x, 48)
        pos, size = struct.unpack_from("<QQ", x, 72)
        assert session == obj - 0x501 + 2 and obj in range(0x501, 0x507)
        assert size == n <= 0x400000 and pos + n <= split
        assert (
            target == dst + done[0] and pos + split * (session - 2) == source + done[0]
        )
        assert cmd == 0 and magic == 0x49434653
        calls.append((session, n))
        if fail_mode == "kernel" and len(calls) == 2:
            return 0xD401
        got = min(n, 0x34567) if fail_mode == "short" else n
        if fail_mode == "zero":
            got = 0
        if fail_mode == "over":
            got += 1
        response = 0x12402 if fail_mode == "fsp" and len(calls) == 2 else 0
        if not response and got <= n:
            m.mem_write(target, bytes([len(calls) % 251]) * got)
            done[0] += got
        m.mem_write(tls, bytes(0x100))
        write(tls, "II", 0, 14)
        write(tls + 32, "4IQ", 0x4F434653, 0, response, 0, got)
        return 0

    hook(S["svcSendSyncRequest"], mock_send)
    for source, size, fail_mode in [
        (0x2D0CF5690, length, mode)
        for mode in ["none", "short", "kernel", "fsp", "zero", "over"]
    ] + [(split * i - 400, 1357, "none") for i in range(1, 6)]:
        done = [0]
        calls = []
        m.mem_write(dst - 1, b"x")
        m.mem_write(dst + size, b"y")
        rc = runtime.call("o2n_romfs_io_read", source, dst, size)
        if fail_mode in ["none", "short"]:
            assert not rc and done == [size] and len(calls) >= 2, (rc, done, calls)
            assert m.mem_read(dst, 1) == b"\x01" and m.mem_read(
                dst + size - 1, 1
            ) == bytes([len(calls)])
            if size == length:
                assert len(calls) == (22 if fail_mode == "short" else 2)
            else:
                assert len(calls) == 2 and calls[0][0] + 1 == calls[1][0]
        elif fail_mode in ["kernel", "fsp"]:
            assert rc == ({"kernel": 0xD401, "fsp": 0x12402}[fail_mode]) and done == [
                0x400000
            ]
        else:
            assert rc and len(calls) == 1
        assert m.mem_read(dst - 1, 1) == b"x" and m.mem_read(dst + size, 1) == b"y"
        print("PASS packed", hex(source), hex(size), fail_mode, len(calls), hex(rc))


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit(
            "usage: python3 -I tests/cpu/verify_mkw_pressure.py build/o2n-game.elf (assertions required)"
        )
    exercise_census(sys.argv[1])
    exercise(sys.argv[1])

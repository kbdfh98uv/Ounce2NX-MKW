"""Exercise the linked Switch program binder and shader pack reader in Unicorn.

No dumps. The deko3d call boundary and newlib's low-level file operations
are intercepted. The actual ARM64 program selection, stdio and index reader
run unchanged. Requires the same devkitA64 headers used to build the ELF.
"""

import argparse
import os
import struct
import subprocess
import tempfile
from pathlib import Path

import unicorn as uc
from unicorn import arm64_const as arm

X0, PC, LR, SP = (
    arm.UC_ARM64_REG_X0,
    arm.UC_ARM64_REG_PC,
    arm.UC_ARM64_REG_LR,
    arm.UC_ARM64_REG_SP,
)
ROOT = Path(__file__).resolve().parents[2]
DATA, DONE, DEST, QUEUE, PROGRAM, SHADER = (0x2000000 + i * 0x10000 for i in range(6))
STACK = 0x3FFF000


def offsets():
    """Get layout from the target compiler, including newlib's struct stat."""
    fields = {
        "prog": "offsetof(NvnState, prog)",
        "size": "sizeof(NvnProgHost)",
        "used": "offsetof(NvnProgHost, used)",
        "count": "offsetof(NvnProgHost, n)",
        "state": "offsetof(NvnProgHost, state)",
        "mask": "offsetof(NvnProgHost, dk_mask)",
        "sh": "offsetof(NvnProgHost, sh)",
        "stage": "offsetof(NvnShader, dk_stage)",
        "key": "offsetof(NvnShader, key)",
        "module": "offsetof(NvnShader, shader)",
        "cs": "offsetof(NvnQueueHost, rs.cprog)",
        "stat": "sizeof(struct stat)",
        "mode": "offsetof(struct stat, st_mode)",
        "regular": "S_IFREG",
    }
    fields.update({
        "top": "offsetof(NvnState, pools_top)",
        "pools": "offsetof(NvnState, pools)",
        "pool_size": "sizeof(NvnPoolHost)",
        "range_size": "sizeof(NvnRange)",
        "virtual": "NVN_POOL_VIRTUAL",
        "shader_code": "NVN_POOL_SHADER_CODE",
        "no_gpu": "NVN_POOL_GPU_NO_ACCESS",
        "stride": "1u << NVN_RANGE_SHIFT",
    })
    for name in ("used", "cpu", "gpu", "mb", "size", "state", "flags", "ranges",
                 "win", "nwin", "dropped", "gb_bytes", "cut_hi", "alias"):
        fields["pool_" + name + "_at"] = f"offsetof(NvnPoolHost, {name})"
    for name in ("gpu", "mb", "lo", "hi", "next"):
        fields["range_" + name] = f"offsetof(NvnRange, {name})"
    code = (
        """
#include <switch.h>
#include <sys/stat.h>
#include <stddef.h>
#include "nvn_priv.h"
const unsigned layout[] __attribute__((section(".fixture"))) = {
"""
        + ",\n".join(fields.values())
        + "\n};\n"
    )
    dev = Path(os.environ["DEVKITPRO"])
    with tempfile.TemporaryDirectory() as tmp:
        obj = Path(tmp) / "layout.o"
        raw = Path(tmp) / "layout.bin"
        subprocess.run(
            [
                "aarch64-none-elf-gcc",
                "-x",
                "c",
                "-",
                "-c",
                "-o",
                obj,
                "-D__SWITCH__",
                "-Iinclude",
                "-Isrc/runtime",
                "-I" + str(dev / "libnx/include"),
                "-I" + str(dev / "portlibs/switch/include"),
            ],
            input=code,
            text=True,
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            ["aarch64-none-elf-objcopy", "-O", "binary", "-j", ".fixture", obj, raw],
            check=True,
        )
        return dict(zip(fields, struct.unpack(f"<{len(fields)}I", raw.read_bytes())))


class Runtime:
    def __init__(self, elf):
        self.layout = offsets()
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        cpu.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        cpu.mem_map(0, 0x4000000)
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "image"
            subprocess.run(
                ["aarch64-none-elf-objcopy", "-O", "binary", elf, binary], check=True
            )
            cpu.mem_write(0, binary.read_bytes())
        table = subprocess.check_output(["aarch64-none-elf-nm", "-n", elf], text=True)
        self.sym = {
            r[2]: int(r[0], 16)
            for line in table.splitlines()
            if len(r := line.split()) == 3
        }
        self.heap = 0x2200000
        self.binds = []
        self.reads = []
        for name in (
            "dkCmdBufBindShaders",
            "__getreent",
            "_open_r",
            "_close_r",
            "_read_r",
            "_lseek_r",
            "_fstat_r",
            "_malloc_r",
            "malloc",
            "free",
            "_free_r",
            "o2n_log",
            "__libc_lock_acquire",
            "__libc_lock_release",
            "__libc_lock_acquire_recursive",
            "__libc_lock_release_recursive",
        ):
            addr = self.sym[name]
            cpu.hook_add(uc.UC_HOOK_CODE, self.intercept, name, begin=addr, end=addr)

    def ptr(self, addr):
        return struct.unpack("<Q", self.cpu.mem_read(addr, 8))[0]

    def intercept(self, cpu, pc, size, name):
        a, b, c, d = [cpu.reg_read(X0 + i) for i in range(4)]
        ret = 0
        if name == "dkCmdBufBindShaders":
            assert b and d <= 6 and (not b & 32 or (b == 32 and d == 1)), (hex(b), d)
            self.binds.append((b, [self.ptr(c + i * 8) for i in range(d)]))
        elif name == "__getreent":
            ret = self.sym["_impure_data"]
        elif name == "_open_r":
            self.pos = 0
            ret = 10
        elif name in ("malloc", "_malloc_r"):
            ret = self.heap
            self.heap += ((a if name == "malloc" else b) + 15) & ~15
            assert self.heap < STACK - 0x10000
        elif name == "_fstat_r":
            st = bytearray(self.layout["stat"])
            struct.pack_into("<I", st, self.layout["mode"], self.layout["regular"])
            cpu.mem_write(c, bytes(st))
        elif name == "_lseek_r":
            assert b == 10 and d in (0, 1, 2)
            ret = self.pos = (c + (0, self.pos, len(self.data))[d]) & 0xFFFFFFFFFFFFFFFF
        elif name == "_read_r":
            assert b == 10
            self.reads.append(d)
            payload = self.data[self.pos : self.pos + d]
            ret = len(payload)
            if ret:
                cpu.mem_write(c, payload)
            self.pos += ret
        cpu.reg_write(X0, ret)
        cpu.reg_write(PC, cpu.reg_read(LR))

    def call(self, name, *args):
        cpu = self.cpu
        for i, value in enumerate(args):
            cpu.reg_write(X0 + i, value)
        cpu.reg_write(SP, STACK)
        cpu.reg_write(LR, DONE)
        cpu.emu_start(self.sym[name], DONE, count=500000)
        assert cpu.reg_read(PC) == DONE and cpu.reg_read(SP) == STACK
        return cpu.reg_read(X0)

    def programs(self):
        off = self.layout
        write = self.cpu.mem_write
        write(self.sym["g_nvn"] + off["prog"], struct.pack("<Q", PROGRAM))
        # NVN order is VS, PS, GS, TCS, TES, CS. Put compute first in
        # the mixed fixture so an unsplit shader array cannot pass by luck.
        for stage in (0, 4, 5):
            shader = SHADER + stage * 4096
            write(shader + off["stage"], struct.pack("<I", stage))
            write(shader + off["key"], struct.pack("<Q", stage + 1))
        for slot, stages in enumerate(((0, 4), (5,), (5, 0, 4)), 1):
            addr = PROGRAM + (slot - 1) * off["size"]
            values = {
                "used": 1,
                "count": len(stages),
                "state": 1,
                "mask": sum(1 << st for st in stages),
            }
            for key, val in values.items():
                write(addr + off[key], struct.pack("<I", val))
            for i, stage in enumerate(stages):
                write(
                    addr + off["sh"] + 8 * i, struct.pack("<Q", SHADER + stage * 4096)
                )
            for mask in range(256):
                self.binds.clear()
                write(DATA, struct.pack("<II", slot, mask))
                write(QUEUE + off["cs"], struct.pack("<I", 2))
                self.call("bind_program", QUEUE, DATA)
                gfx = sum(
                    1 << dk for nv, dk in enumerate((0, 4, 3, 1, 2)) if mask & (1 << nv)
                )
                want = []
                if gfx and stages != (5,):
                    want.append(
                        (
                            gfx,
                            [
                                SHADER + st * 4096 + off["module"]
                                for st in stages
                                if gfx & (1 << st)
                            ],
                        )
                    )
                if mask & 32 and 5 in stages:
                    want.append((32, [SHADER + 5 * 4096 + off["module"]]))
                assert self.binds == want, (slot, hex(mask), self.binds, want)
                logical = 2
                if mask & 32:
                    logical = slot if 5 in stages else (2 if gfx else 0)
                assert (
                    struct.unpack("<I", self.cpu.mem_read(QUEUE + off["cs"], 4))[0]
                    == logical
                )
        print(
            "PASS linked bind_program, 768 masks across graphics, compute and mixed fixtures"
        )

    def raw_map(self):
        """Use the linked collector and sealer, including real NvnPoolHost layout."""
        off = self.layout
        write = self.cpu.mem_write
        state = self.sym["g_nvn"]
        pool = state + off["pools"]
        table = 0x3000000
        unit = off["stride"]
        guest, gpu, other = 0x12fffff000, 0x500000000, 0x800000000
        write(state + off["top"], struct.pack("<I", 1))

        def init(**values):
            write(table, bytes(0x41000))
            write(pool, bytes(off["pool_size"]))
            for key, value in dict(used=1, cpu=guest, size=2*unit, **values).items():
                kind = "<I" if key in ("used", "state", "flags", "nwin", "alias") else "<Q"
                write(pool + off["pool_" + key + "_at"], struct.pack(kind, value))

        def rows(count):
            assert not self.call("raw_collect", table)
            if not count:
                assert self.call("o2n_raw_seal", table)
                return []
            assert not self.call("o2n_raw_seal", table)
            data = self.cpu.mem_read(table, 32 * (count + 2))
            rr = list(struct.iter_unpack("<QQQQ", data))
            assert rr[0] == (0, 0, 0, 0) and rr[-1][0] == (1 << 64) - 1
            return [(lo, hi, (lo + delta) % (1 << 64)) for lo, hi, delta, _ in rr[1:-1]]

        whole = dict(state=1, mb=1, gpu=gpu)
        init(**whole)
        assert rows(2) == [(gpu, gpu+2*unit, 0), (guest, guest+2*unit, 0)]
        for name in ("virtual", "shader_code", "no_gpu"):
            init(**whole, flags=off[name])
            rows(0)
        for name in ("alias", "dropped", "gb_bytes", "cut_hi"):
            init(**whole, **{name: 1})
            rows(0)
        first, second = DEST, DEST + off["range_size"]
        for addr, start, end, dst, nxt in ((first, 0, 2*unit, gpu, second),
                                           (second, unit, 2*unit, other, 0)):
            for key, value in dict(lo=start, hi=end, gpu=dst, mb=1, next=nxt).items():
                write(addr + off["range_" + key], struct.pack("<Q", value))
        init(ranges=first, win=DATA, nwin=2)
        write(DATA, struct.pack("<QQ", first, second))
        assert rows(4) == [(gpu, gpu+2*unit, 0), (other, other+unit, 1 << 32),
                           (guest, guest+unit, 0), (guest+unit, guest+2*unit, 1 << 32)]
        init(ranges=first, win=DATA, nwin=2)
        write(DATA, struct.pack("<QQ", first, 0))
        assert rows(3)[-1] == (guest, guest+unit, 0)
        write(state + off["top"], bytes(4))
        print("PASS linked raw mapper, whole and partial blocks, two windows and holes")

    def pack(self, short=False, magic=b"O2NSHPK1"):
        n = 3893
        offset = 16 + 16 * n
        header = struct.pack("<8sII", magic, n, 0)
        index = b"".join(
            struct.pack("<QII", i, offset + i * 3800, 3800) for i in range(n)
        )
        self.data = header + (
            index[:-1]
            if short
            else index + bytes(range(256)) * ((3800 * n + 255) // 256)
        )
        self.reads.clear()
        self.cpu.mem_write(DATA, b"fixture\0")
        self.cpu.mem_write(DATA + 256, bytes(64))
        result = self.call("pack_open_part", DATA, 1, DATA + 256)
        assert bool(result) == (not short)
        if short:
            print("PASS short pack index rejected")
            return
        file = self.ptr(DATA + 256)
        assert self.cpu.mem_read(self.ptr(DATA + 264), len(index)) == index
        prefix = len(self.reads)
        self.reads.clear()
        for i in range(100):
            pos = offset + (37 * i % 100) * 3800
            assert not self.call("fseek", file, pos, 0)
            assert self.call("fread", DEST, 1, 3800, file) == 3800
            assert self.cpu.mem_read(DEST, 3800) == self.data[pos : pos + 3800]
        self.call("fclose", file)
        print(
            f"Linked pack reader, {prefix} header/index reads, {len(self.reads)} payload reads requesting {sum(self.reads)} bytes"
        )
        assert prefix == 2 and self.reads == [3800] * 100


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    if not __debug__:
        parser.error("assertions are required")
    rt = Runtime(parser.parse_args().elf)
    rt.programs()
    rt.pack()
    rt.pack(magic=b"O2NSHPK2")
    rt.pack(short=True)
    rt.raw_map()

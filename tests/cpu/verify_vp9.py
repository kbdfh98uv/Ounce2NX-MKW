"""Run the ARM64 runtime's VP9 hooks, worker and notifier with synthetic input.

Only the ELF produced by the Switch build is used. Horizon scheduling, SDK
events, allocation and logging are replaced by the host. Use Unicorn 2.1.4.
"""

import argparse
import struct
import subprocess
import tempfile
from pathlib import Path

import unicorn as uc
from unicorn import arm64_const as arm

# Two lossless VP9 key frames. Encoded with ffmpeg -f rawvideo -pix_fmt yuv420p
# -s 32x24 -i - -frames:v 1 -c:v libvpx-vp9 -lossless 1 -threads 1 -f ivf -
# with constant I420 planes (81,90,240) and (41,240,110). Strip 44 IVF bytes.
FRAMES = (
    (
        "824983420001f001760038241c1800000020000010dfffffc8d780000203ffffff67e40d5ffffffed9180000",
        (254, 0, 0, 255),
    ),
    (
        "824983420001f001760038241c1800000020000010dfffffe73940000101ffffffed9180357fffffc62a0000",
        (0, 0, 255, 255),
    ),
)
BASE = 0x2000000
SDK, DEC, POOL, PREF, EVENT, IDX, SYNC, PACKET, SEQ, RESULT, PIXELS, DONE = (
    BASE + 0x1000 * i for i in range(12)
)
HEAP = BASE + 0x100000
STACK = BASE + 0x1800000
X0, LR, PC, SP = (
    arm.UC_ARM64_REG_X0,
    arm.UC_ARM64_REG_LR,
    arm.UC_ARM64_REG_PC,
    arm.UC_ARM64_REG_SP,
)


class Machine:
    def __init__(self, elf, *, refuse=None):
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        cpu.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        # Link address zero, so the relative relocations need no adjustment.
        cpu.mem_map(0, STACK + 0x400000)
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "image"
            subprocess.run(
                ["aarch64-none-elf-objcopy", "-O", "binary", elf, binary], check=True
            )
            cpu.mem_write(0, binary.read_bytes())
        lines = subprocess.check_output(["aarch64-none-elf-nm", "-n", elf], text=True)
        self.sym = {}
        handlers = {}
        for line in lines.splitlines():
            parts = line.split()
            if len(parts) == 3:
                addr, kind, name = parts
                if kind in "tTDR":
                    self.sym[name] = int(addr, 16)
                    if name.startswith("hk_"):
                        handlers[int(addr, 16)] = name
        # movie.c shares some local symbol names. Select only vdec.c's entries.
        count = self.word(self.sym["g_o2n_vdec_hook_count"])
        table = cpu.mem_read(self.sym["g_o2n_vdec_hooks"], 16 * count)
        self.hooks = {
            handlers[addr]: addr for _, addr in struct.iter_unpack("<QQ", table)
        }
        self.refuse = refuse
        # Cooperative libnx thread variables for newlib and its mutexes.
        self.tls = arm.UC_ARM64_REG_TPIDRRO_EL0
        for i in (1, 2):
            area = BASE + 0x20000 + 0x4000 * i
            cpu.mem_write(
                area + 0x1E0, struct.pack("<IIQQ", 0x21545624, i, 0, area + 0x1000)
            )
        self.suspended = {}
        self.woken = set()
        self.created = {}
        self.threads = {}
        self.live = {}
        self.events = {}
        self.heap = HEAP
        self.selftest = None
        for name in (
            "o2n_log",
            "malloc",
            "free",
            "o2n_gpu_arena_alloc",
            "o2n_gpu_arena_owns",
            "o2n_gpu_arena_free",
            "o2n_gpu_arena_trim",
            "svcSetThreadCoreMask",
            "svcSignalProcessWideKey",
            "svcWaitForAddress",
            "svcSignalToAddress",
            "svcSleepThread",
            "threadCreate",
            "threadStart",
        ):
            self.trap(name, self.sym[name])
        for i, name in enumerate(
            (
                "create",
                "signal",
                "clear",
                "destroy",
                "holder",
                "test",
                "notifier",
                "start",
                "name",
            )
        ):
            addr = SDK + 0x100 + i * 4
            self.trap(name, addr)
            self.cpu.mem_write(SDK + 8 * i, struct.pack("<Q", addr))
        self.call("o2n_vdec_set_sdk", SDK)
        self.call("o2n_vdec_defer", 1)
        assert not self.threads

    def trap(self, name, addr):
        self.cpu.hook_add(uc.UC_HOOK_CODE, self.native, name, begin=addr, end=addr)

    def native(self, cpu, pc, size, name):
        a, b, c = [cpu.reg_read(X0 + i) for i in range(3)]
        ret = 0
        if name == "malloc" and self.refuse == "scratch" and a == 96 * 1024:
            ret = 0
        elif name in ("malloc", "o2n_gpu_arena_alloc"):
            gpu = name != "malloc"
            align, n = (a, b) if gpu else (16, a)
            ret = (self.heap + align - 1) & -align
            self.heap = ret + n
            assert n and self.heap < STACK - 0x100000
            self.live[ret] = gpu
        elif name in ("free", "o2n_gpu_arena_free"):
            if a:
                assert self.live.pop(a) == (name != "free")
        elif name == "o2n_gpu_arena_owns":
            ret = int(self.live.get(a, False))
        elif name in ("threadCreate", "notifier"):
            assert a not in self.created and not c
            if self.refuse == name:
                ret = 0x10801
            else:
                self.created[a] = b
        elif name in ("threadStart", "start"):
            kind = "worker" if name == "threadStart" else "notifier"
            assert kind not in self.threads
            self.threads[kind] = self.created.pop(a)
        elif name == "svcSignalToAddress":
            self.woken.add(a)
        elif name in ("svcWaitForAddress", "svcSleepThread"):
            self.wait = (name, a, c)
            cpu.emu_stop()
        elif name == "create":
            assert a not in self.events and not b and not c
            self.events[a] = False
        elif name in ("signal", "clear"):
            assert a in self.events
            self.events[a] = name == "signal"
        elif name == "destroy":
            del self.events[a]
        elif name == "test":
            ret = int(self.events[a])
        elif name == "o2n_log":
            fmt = bytes(cpu.mem_read(b, 180)).split(b"\0")[0]
            if b"conversion self-test %s" in fmt:
                self.selftest = bytes(cpu.mem_read(cpu.reg_read(X0 + 5), 48)).split(
                    b"\0"
                )[0]
        else:
            assert name in (
                "o2n_gpu_arena_trim",
                "svcSetThreadCoreMask",
                "svcSignalProcessWideKey",
                "name",
            )
        cpu.reg_write(X0, ret)
        cpu.reg_write(PC, cpu.reg_read(LR))

    def call(self, name, *args, result=0):
        """Run to a return or a wait. Resume a sleeping thread only after a wake."""
        cpu = self.cpu
        background = name in self.threads
        lane = {"o2n_vdec_tick": 1, "worker": 2, "notifier": 3}.get(name, 0)
        sp = STACK + lane * 0x100000
        if name in self.suspended:
            saved, addr, value = self.suspended.pop(name)
            assert addr in self.woken and self.word(addr) != value
            cpu.context_restore(saved)
            pc = cpu.reg_read(PC)
        else:
            if name.startswith("hk_"):
                pc = self.hooks[name]
            else:
                pc = self.threads[name] if background else self.sym[name]
            cpu.reg_write(self.tls, BASE + 0x20000 + 0x4000 * lane)
            cpu.reg_write(SP, sp)
            cpu.reg_write(LR, DONE)
            cpu.reg_write(X0 + 8, result)
            for i, arg in enumerate(args[:8]):
                cpu.reg_write(X0 + i, arg)
            for i, arg in enumerate(args[8:]):
                cpu.mem_write(sp + i * 8, struct.pack("<Q", arg))
        for _ in range(8):
            self.wait = None
            try:
                cpu.emu_start(pc, DONE, count=20000000)
            except uc.UcError as e:
                raise AssertionError(
                    f"{name} pc={cpu.reg_read(PC):#x} lr={cpu.reg_read(LR):#x}"
                ) from e
            if background:
                assert self.wait and self.wait[0] == "svcWaitForAddress"
                _, addr, value = self.wait
                assert self.word(addr) == value
                self.woken.discard(addr)
                self.suspended[name] = (cpu.context_save(), addr, value)
                return
            if not self.wait:
                assert cpu.reg_read(PC) == DONE and cpu.reg_read(SP) == sp, name
                return cpu.reg_read(X0)
            context = cpu.context_save()
            kind, addr, value = self.wait
            if kind == "svcSleepThread":
                self.call("o2n_vdec_tick")
            else:
                self.woken.discard(addr)
                self.call("worker", 0)
                assert addr in self.woken and self.word(addr) != value
            cpu.context_restore(context)
            pc = cpu.reg_read(PC)
        raise AssertionError(f"{name} stalled")

    def word(self, addr):
        return struct.unpack("<I", self.cpu.mem_read(addr, 4))[0]


def verify(elf):
    m = Machine(elf)
    call, read = m.call, m.cpu.mem_read
    assert call("hk_init_vp9_rm", DEC, 4096, 32, 24, 3, 0, 0, 0) == 0
    assert len(m.threads) == 2 and not m.created
    assert m.selftest == b"ok"
    call("worker", 0)
    call("notifier", 0)
    assert m.events[call("hk_event_ret", DEC)]
    call("hk_pref", 32, 24, 0, 0, result=PREF)
    assert call("hk_pool_init_nomode", POOL, BASE + 0xD000, 4096, PREF, 1) == 0
    handle = call("hk_pool_native", POOL, 0)
    assert handle and call("o2n_vdec_native_info", handle, RESULT, RESULT + 2)
    assert struct.unpack("<HH", read(RESULT, 4)) == (32, 24)
    call("hk_reg_vp9", DEC, 0, POOL, 0)
    assert call("hk_spt_create", EVENT) == 0
    gen = 0
    for ts, (encoded, pixel) in enumerate((*FRAMES, ("", None)), 1):
        assert call("hk_acquire", IDX, SYNC, DEC) == 0
        assert not call("hk_sync_trywait", SYNC)
        call("hk_spt_request", EVENT, SYNC)
        assert not call("hk_spt_trywait", EVENT)
        if ts == 1:
            assert call("hk_start", DEC) == 0
        packet = bytes.fromhex(encoded)
        m.cpu.mem_write(PACKET, packet)
        assert (
            call("hk_submit", SEQ, DEC, PACKET, len(packet), ts, int(not packet)) == 0
        )
        # A successful submit must have copied the caller's packet already.
        m.cpu.mem_write(PACKET, bytes(len(packet)))
        assert struct.unpack("<Q", read(SEQ, 8))[0] == ts
        assert not call("hk_sync_trywait", SYNC)
        call("worker", 0)
        assert call("hk_sync_trywait", SYNC)
        assert not call("hk_spt_trywait", EVENT)
        call("notifier", 0)
        assert call("hk_spt_trywait", EVENT)
        assert (
            call(
                "hk_props",
                RESULT,
                RESULT + 2,
                RESULT + 4,
                RESULT + 6,
                RESULT + 8,
                RESULT + 16,
                DEC,
                0,
            )
            == 0
        )
        width, height, _, _, timestamp, eos = struct.unpack("<4HQB", read(RESULT, 17))
        next_gen = call("o2n_vdec_native_gen", handle)
        if not packet:
            assert eos and not width and not height
            assert not next_gen
        else:
            assert (width, height, timestamp, eos) == (32, 24, ts, 0)
            assert next_gen and next_gen != gen
            gen = next_gen
            for bgr in (0, 1):
                assert call(
                    "o2n_vdec_native_read_rgba", handle, RESULT, PIXELS, 32, 24, bgr
                )
                assert m.word(RESULT) == gen
                rgba = (*pixel[2::-1], 255) if bgr else pixel
                assert read(PIXELS, 32 * 24 * 4) == bytes(rgba) * (32 * 24), read(
                    PIXELS, 4
                )
        call("hk_release_vp9", DEC, 0, 0, 0)
        assert not call("o2n_vdec_native_read_rgba", handle, RESULT, PIXELS, 32, 24, 0)
        assert not call("o2n_vdec_native_gen", handle)
    call("hk_spt_destroy", EVENT)
    assert call("hk_unreg", DEC, 0) == 0
    assert call("hk_fin", DEC) == 0
    call("hk_pool_fin", POOL)
    assert not call("o2n_vdec_native_info", handle, RESULT, RESULT + 2)
    # Reopen through the other SDK21 ABI on the same worker and notifier.
    assert (
        call("hk_init_vp9_tm", DEC, BASE + 0xE000, 4096, 4096, 32, 24, 3, 0, 0, 0) == 0
    )
    assert call("hk_pool_init_nomode", POOL, BASE + 0xD000, 4096, PREF, 1) == 0
    new_handle = call("hk_pool_native", POOL, 0)
    assert new_handle and new_handle != handle
    assert not call("o2n_vdec_native_info", handle, RESULT, RESULT + 2)
    call("hk_reg_vp9", DEC, 0, POOL, 0)
    assert call("hk_start", DEC) == 0
    packet = bytes.fromhex(FRAMES[0][0])
    m.cpu.mem_write(PACKET, packet)
    assert call("hk_submit", SEQ, DEC, PACKET, len(packet), 42, 1) == 0
    call("worker", 0)
    # A final packet carrying a picture still has an uploadable generation.
    assert call("o2n_vdec_native_gen", new_handle)
    assert call("hk_unreg", DEC, 0) == 0
    assert not call("o2n_vdec_native_gen", new_handle)
    assert call("hk_fin", DEC) == 0
    call("hk_pool_fin", POOL)
    assert not m.live and not m.events
    for failure in ("threadCreate", "notifier"):
        limited = Machine(elf, refuse=failure)
        assert limited.call("hk_init_vp9_rm", DEC, 4096, 32, 24, 3, 0, 0, 0) == (
            (2004 << 9) | 111
        )
        assert not limited.events and not limited.call("hk_event_ret", DEC)
        assert not limited.live
    for start in ("o2n_vdec_start", "o2n_movie_worker_start"):
        limited = Machine(elf, refuse="scratch")
        assert limited.call(start)
        assert limited.selftest == b"skipped (no scratch memory)"
    print("PASS worker and notifier creation failures, skipped conversion checks")
    print(
        "PASS ARM64 VP9 decoder -> NV12 -> RGBA/BGRA, two frames, sync events and EOS"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("This regression requires assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("elf", type=Path)
    verify(p.parse_args().elf)

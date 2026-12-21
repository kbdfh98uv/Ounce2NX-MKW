"""Run the linked fault entry with synthetic SVC results and a 64 KiB give-back."""
import struct
import sys
from pathlib import Path

import unicorn as uc

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_nvn import DATA, PC, SP, STACK, X0, Runtime


def exercise(elf, errors, *, marked=True):
    runtime = Runtime(elf)
    cpu, sym = runtime.cpu, runtime.sym
    state = sym["g_o2n_gb"]
    lazy = sym["g_o2n_commit"]
    frame, bitmap = DATA, DATA + 4096
    chunk = 0x3EDCB30000
    # Index 71 exercises the second bitmap word and unaligned FAR values.
    cpu.mem_write(state, struct.pack("<QQQQ", chunk - 71 * 65536, 72 * 65536, bitmap, 65536))
    cpu.mem_write(bitmap + 8, struct.pack("<Q", 1 << 7 if marked else 0))
    cpu.mem_write(frame + 0x6C, struct.pack("<IQ", 0x92000047, chunk + 8))
    cpu.mem_write(frame + 0x58, struct.pack("<Q", 0xE50B8))
    cpu.reg_write(SP, STACK)
    cpu.reg_write(X0, 0x101)
    cpu.reg_write(X0 + 1, frame)
    for reg in range(9, 29):
        cpu.reg_write(X0 + reg, 0x10000 + reg)
    calls = []
    resumed = False
    replies = iter(errors)

    def svc(m, interrupt, unused):
        nonlocal resumed
        word = struct.unpack("<I", m.mem_read(m.reg_read(PC) - 4, 4))[0]
        assert word & 0xFFE0001F == 0xD4000001
        num = (word >> 5) & 0xFFFF
        calls.append(num)
        if num == 0x28:
            assert m.reg_read(X0) == 0
            resumed = True
            m.emu_stop()
            return
        if num == 0x2C:
            assert m.reg_read(X0) == chunk and m.reg_read(X0 + 1) == 65536
            m.reg_write(X0, next(replies))
        else:
            assert num == 0x0B and m.reg_read(X0) == 5000000
        for reg in range(8, 18):
            m.reg_write(X0 + reg, 0)

    cpu.hook_add(uc.UC_HOOK_INTR, svc)
    cpu.emu_start(sym["__wrap___libnx_exception_entry"], sym["__libnx_exception_entry"],
                  count=50000)
    assert cpu.reg_read(SP) == STACK
    for reg in range(9, 29):
        assert cpu.reg_read(X0 + reg) == 0x10000 + reg
    if not resumed:
        assert cpu.reg_read(PC) == sym["__libnx_exception_entry"]
        assert cpu.reg_read(X0) == 0x101 and cpu.reg_read(X0 + 1) == frame
    assert resumed == (marked and not errors[-1])
    assert calls.count(0x2C) == len(errors)
    assert calls.count(0x0B) == max(0, len(errors) - 1)
    assert runtime.ptr(lazy + 0x868) == calls.count(0x0B)
    assert runtime.ptr(lazy + 0x38) == 0  # separate lazy-heap failure record
    assert runtime.ptr(bitmap + 8) == (128 if marked and not resumed else 0)
    assert runtime.ptr(state + 0x18) == (0 if resumed else 65536)
    assert runtime.ptr(state + 0x38) == int(resumed)
    saved = struct.unpack("<QII", cpu.mem_read(state + 0x60, 16))
    expected = (chunk, len(errors) - 1, errors[-1]) if marked and not resumed else (0, 0, 0)
    assert saved == expected, (saved, expected)


if __name__ == "__main__":
    elf = sys.argv[1]
    exercise(elf, [], marked=False)
    for sequence in ([0], [0x10801, 0xD001, 0], [0xDEAD], [0x10801] * 401, [0xD001] * 401):
        exercise(elf, sequence)
    print("PASS ARM64 give-back: unmarked, immediate, retry, non-OOM, both 400-wait limits")

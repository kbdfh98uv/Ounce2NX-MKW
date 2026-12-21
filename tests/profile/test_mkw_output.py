"""Execute the reviewed GraphicsSystem output assignment, including its store."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).resolve().parent)]
import mkw_first_boot as boot
from test_mkw_workers import arm, uc


def verify_output(code, width, height):
    machine = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    pc, stack = 0xDCE850, 0x20000
    machine.mem_map(pc & ~4095, 4096)
    machine.mem_map(stack, 4096)
    machine.mem_write(pc, bytes(code))
    machine.mem_write(stack, b"\xa5" * 128)
    machine.reg_write(arm.UC_ARM64_REG_SP, stack)
    machine.reg_write(arm.UC_ARM64_REG_X10, 0xFFFFFFFFFFFFFFFF)
    machine.reg_write(arm.UC_ARM64_REG_NZCV, 0xA0000000)
    machine.emu_start(pc, pc + 12, count=3)
    expected = bytearray(b"\xa5" * 128)
    struct.pack_into("<II", expected, 0x24, width, height)
    assert machine.mem_read(stack, 128) == expected
    assert machine.reg_read(arm.UC_ARM64_REG_SP) == stack
    assert machine.reg_read(arm.UC_ARM64_REG_X10) == width | (height << 32)
    assert machine.reg_read(arm.UC_ARM64_REG_NZCV) == 0xA0000000


@unittest.skipUnless(uc, "ARM64 execution requires Unicorn")
class Output(unittest.TestCase):
    def test_original_and_patched_output(self):
        rows = [row.split() for row in boot.reference_ini(boot.PROFILE).splitlines()
                if row.startswith(b"patch = main+0xdce85")]
        self.assertEqual([row[2] for row in rows], [b"main+0xdce850", b"main+0xdce854"])
        for field, width, height in ((3, 3840, 2160), (4, 1280, 720)):
            words = [int(row[field], 16) for row in rows]
            verify_output(struct.pack("<III", *words, 0xF80243EA), width, height)

"""Exercise MKW 917504's own deferred handle encoder and the SDK submit path.

Pass the owner's ExeFS. Only the public behavior and synthetic values are
checked. No game code is saved. The queue points to ordinary scratch RAM.
"""

import argparse
import struct
import sys
from pathlib import Path

import unicorn as uc
from unicorn import arm64_const as arm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mkw_exefs_audit import audit
from o2n_shextract import nso_image

SDK = 0x4000000
OBJ, CMD, CTRL, ARRAY, VALUES = (0x6000000 + i * 4096 for i in range(5))
QUEUE, RING, DONE, TOP = 0x6010000, 0x6020000, 0x6030000, 0x6040000
# Entry, control type, bank 2 row base, slot count.
ENCODERS = (
    (0x687C30, 0x17, 0x020, 32),
    (0x688B30, 0x1C, 0x120, 8),
    (0x686270, 0x18, 0x168, 128),
    (0x687170, 0x19, 0x568, 128),
)


class Probe:
    def __init__(self, exefs):
        report = audit(exefs)
        assert report["verified_segments"] == 15
        self.cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        self.cpu.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        for name, base in (("main", 0), ("sdk", SDK)):
            image = nso_image(exefs / name)
            self.cpu.mem_map(base, report["modules"][name]["mapped_bytes"])
            self.cpu.mem_write(base, bytes(image))
        self.cpu.mem_map(OBJ, TOP - OBJ)
        self.put(OBJ + 0xD8, CMD)
        self.put(0x36CF348, SDK + 0xFE3EA0)  # nvnPrivate0 import
        self.put(self.get(0x36E0E18), SDK + ENCODERS[0][0])
        self.put(ARRAY, CTRL)

    def put(self, addr, *data):
        self.cpu.mem_write(addr, struct.pack(f"<{len(data)}Q", *data))

    def get(self, addr):
        return struct.unpack("<Q", self.cpu.mem_read(addr, 8))[0]

    def run(self, pc, *args):
        for i, arg in enumerate(args):
            self.cpu.reg_write(arm.UC_ARM64_REG_X0 + i, arg)
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, TOP)
        self.cpu.reg_write(arm.UC_ARM64_REG_LR, DONE)
        self.cpu.emu_start(pc, DONE, count=20000)
        assert self.cpu.reg_read(arm.UC_ARM64_REG_PC) == DONE
        assert self.cpu.reg_read(arm.UC_ARM64_REG_SP) == TOP

    def begin(self):
        self.cpu.mem_write(CMD, bytes(0x100))
        self.cpu.mem_write(CTRL, bytes(4096))
        self.put(CMD + 0x28, CTRL, CTRL + 4096)

    def submit(self):
        self.cpu.mem_write(QUEUE, bytes(0x4000))
        self.put(QUEUE + 0x2BE8, RING, RING + 4096)
        self.run(SDK + 0x66D240, QUEUE, 1, ARRAY)
        size = self.get(QUEUE + 0x2BE8) - RING
        assert 0 <= size <= 4096
        return bytes(self.cpu.mem_read(RING, size))

    def wrapper(self):
        # The original wrapper selects vertex slot 3 and fragment slot 7
        # from a packed selector, both pointing at handle number two.
        for inline in (0, 1):
            self.begin()
            self.cpu.mem_write(SDK + 0xFE3EA0, struct.pack("<I", inline))
            self.put(VALUES, 1, 2, 3)
            self.run(0x2605520, OBJ, VALUES, 2, 0xFF07FF03)
            assert self.get(CMD + 0x28) == CTRL + 32
            for i, slot in enumerate((3, 7)):
                record = CTRL + 16 * i
                assert self.get(record) & 0xFFFFFFFF == 0x1000017 | slot << 16 | i << 8
                assert self.get(record + 8) == VALUES + 16
            for value in (0xABC12345, 0x123ABCDE):
                self.put(VALUES + 16, value)
                ring = self.submit()
                assert len(ring) == 40
                for i, slot in enumerate((3, 7)):
                    assert struct.unpack_from("<IQ", ring, i * 20 + 8) == (
                        0x20 + 8 * slot,
                        value,
                    )

    def records(self):
        for entry, op, base, limit in ENCODERS:
            for count in (1, limit):
                first = limit - count
                self.begin()
                self.put(VALUES, *([0] * count))
                self.run(SDK + entry, CMD, 1, first, count, VALUES)
                assert self.get(CMD + 0x28) == CTRL + 16
                assert (
                    self.get(CTRL) & 0xFFFFFFFF
                    == op | 1 << 8 | first << 16 | count << 24
                )
                assert self.get(CTRL + 8) == VALUES
                for seed in (0x10100000, 0x20200000):
                    values = list(range(seed, seed + count))
                    self.put(VALUES, *values)
                    ring = self.submit()
                    assert len(ring) == 12 + count * 8
                    assert struct.unpack_from("<I", ring, 8)[0] == base + first * 8
                    assert struct.unpack_from(f"<{count}Q", ring, 12) == tuple(values)

    def program_masks(self):
        # MAIN resolves nvnCommandBufferBindProgram through this slot. Stop
        # at the real SDK entry so the mask is observed after the indirect
        # call. Start each caller at its load of the flag or object pointer.
        target = SDK + 0x682300
        assert self.get(0x36E00E8) == 0x3779E68
        self.put(0x3779E68, target)
        sites = (
            0x12FD08, 0x273218, 0x48933C, 0x48C5BC, 0x48E0D8, 0x493D6C,
            0x496C78, 0x49F170, 0x4A7440, 0x4AA6EC, 0x4AE684, 0x4AF164, 0x4AFDE0,
        )
        for site in sites:
            for flag, expected in ((0, 0xFF), (1, 0x20)):
                for reg in range(29):
                    self.cpu.reg_write(arm.UC_ARM64_REG_X0 + reg, OBJ)
                self.cpu.reg_write(arm.UC_ARM64_REG_FP, TOP - 0x40)
                self.cpu.reg_write(arm.UC_ARM64_REG_SP, TOP - 0x100)
                for at in (TOP - 0xE8, TOP - 0x48, TOP - 0x58):
                    self.put(at, OBJ)
                self.cpu.mem_write(OBJ + 0x183, bytes([flag]))
                self.cpu.emu_start(site, target, count=16)
                assert self.cpu.reg_read(arm.UC_ARM64_REG_PC) == target, hex(site)
                assert self.cpu.reg_read(arm.UC_ARM64_REG_X0) == CMD
                assert self.cpu.reg_read(arm.UC_ARM64_REG_X1) == OBJ + 0xB8
                assert self.cpu.reg_read(arm.UC_ARM64_REG_W2) == expected, hex(site)

        # A synthetic graphics program with a single marker word must still
        # write it for 0xff. A genuine compute program emits control type 8.
        for mask, stages in ((3, 3), (0xFF, 3), (0x20, 0x20), (0xFF, 0x20)):
            self.begin()
            self.put(CMD, RING, RING + 4096)
            self.put(CMD + 0x48, RING)  # no unrecorded graphics words
            self.put(CMD + 0x70, QUEUE)
            self.cpu.mem_write(VALUES, bytes(256))
            self.put(VALUES + 0x14, 1)  # word count
            self.put(VALUES + 0x18, ARRAY)
            self.put(VALUES + 0x80, stages)
            self.put(ARRAY, 0x12345678)
            self.put(RING, 0)
            self.run(target, CMD, VALUES, mask)
            if stages == 3:
                assert self.get(CMD) >= RING + 4
                assert self.get(RING) & 0xFFFFFFFF == 0x12345678
                assert self.get(CMD + 0x28) == CTRL
            else:
                assert self.get(CMD + 0x28) == CTRL + 16
                assert self.get(CTRL) & 0xFF == 8 and self.get(CTRL + 8) == VALUES
        print(f"PASS {len(sites)} MAIN program selectors, both masks, four SDK binds")

    def compute(self):
        # MAIN passes independent X/Y/Z dimensions in the direct path.
        # The indirect path passes a 64-bit GPU address, possibly 4 mod 8.
        # Leave it unmapped so that a CPU load would fail this test.
        self.begin()
        self.run(SDK + 0x691130, CMD, 5, 6, 7)
        self.run(SDK + 0x6912F0, CMD, 0x1234567804)
        assert self.get(CMD + 0x28) == CTRL + 32
        assert self.get(CTRL) & 0xFF == 0x0F
        assert struct.unpack("<III", self.cpu.mem_read(CTRL + 4, 12)) == (5, 6, 7)
        assert self.get(CTRL + 16) & 0xFF == 0x10
        assert self.get(CTRL + 24) == 0x1234567804

        # The two MAIN push sites use selector zero and 16/32 stack bytes.
        # Confirm the original command buffers retain those bytes even if the
        # caller immediately reuses its stack. Also exercise a partial block.
        for selector, offset in ((0, 0), (3, 8)):
            data = bytes(range(32))
            self.begin()
            self.put(CMD, RING, RING + 4096)
            self.cpu.mem_write(VALUES, data)
            self.run(SDK + 0x67AE40, CMD, selector, offset, 16, VALUES)
            self.cpu.mem_write(VALUES, bytes(32))
            assert self.get(CMD) == RING + 24
            assert self.get(RING) >> 32 == selector | offset << 8
            assert self.cpu.mem_read(RING + 8, 16) == data[:16]

            self.begin()
            self.cpu.mem_write(VALUES, data)
            self.run(SDK + 0x67B3A0, CMD, selector, offset, 32, VALUES)
            self.cpu.mem_write(VALUES, bytes(32))
            assert (
                self.get(CTRL) & 0xFFFFFFFF
                == 0x24 | selector << 8 | (offset // 4) << 16 | 8 << 24
            )
            assert self.cpu.mem_read(CTRL + 4, 32) == data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exefs", type=Path)
    if not __debug__:
        parser.error("assertions are required")
    probe = Probe(parser.parse_args().exefs)
    probe.wrapper()
    probe.records()
    probe.compute()
    probe.program_masks()
    print(
        "PASS direct and indirect dispatch records, graphics and compute immediate constants"
    )
    print(
        "PASS original MAIN SDK and inline routes, four SDK encoders, 20 submissions to scratch RAM"
    )

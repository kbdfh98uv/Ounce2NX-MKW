"""Run the public ARMv8-A patches against synthetic private worker objects.

No game images, SDK code, firmware or console are used. The original calls
are intercepted at their real destinations, including the TLS lookup.
"""

import struct
import unittest
from pathlib import Path

try:
    import unicorn as uc
    from unicorn import arm64_const as arm
except ImportError:
    uc = None

PROFILE = Path(__file__).resolve().parents[2] / "games/mario-kart-world/versions/917504"
CAVE = 0x5900000
POOL, BATCH, JOBS, TABLE, SP = 0x6000000, 0x6001000, 0x6002000, 0x6003000, 0x6010000
CTORS = (0xDCB560, 0xDCB704, 0xDCD504)
KICKS = (0x8C8B4, 0x8DB5C, 0x281BE94)
IDLE = 0x8EC34
TLS = 0x2BADE80


def branch(site, dest, link=True):
    delta = dest - site
    assert not (delta & 3) and -(1 << 27) <= delta < (1 << 27)
    return (0x94000000 if link else 0x14000000) | ((delta >> 2) & 0x3FFFFFF)


def program():
    words, originals = {}, {}
    for line in (
        (PROFILE / "patches/01-native-core-budget.ini").read_text().splitlines()
    ):
        if not line.startswith(("code =", "patch =")):
            continue
        key, _, address, *fields = line.split()
        pc = int(address.split("+")[1], 16)
        if key == "patch":
            originals[pc] = int(fields[0], 16)
            fields = fields[1:2]
        else:
            pc += CAVE
        for token in fields:
            if ":" in token:
                kind, target = token.split(":")
                module, off = target.split("+")
                dest = {"cave": CAVE, "main": 0}[module] + int(off, 16)
                word = branch(pc, dest, {"b": False, "bl": True}[kind])
            else:
                word = int(token, 16)
            assert pc not in words
            words[pc] = word
            pc += 4
    return words, originals


class OriginalEdges(unittest.TestCase):
    def test_only_audited_sites(self):
        words, original = program()
        expected = {pc: branch(pc, 0xB2E570) for pc in CTORS}
        for pc in KICKS:
            expected[pc] = branch(pc, TLS)
        expected[IDLE] = branch(IDLE, 0x2BB01C0)
        self.assertEqual(original, expected)
        self.assertEqual({pc for pc in words if pc < CAVE}, set(expected))
        for pc, original_word in expected.items():
            self.assertEqual(words[pc] >> 26, original_word >> 26)

    def test_table_cardinality(self):
        # Manager allocates for *all* bits and fills a dense prefix.
        def rows(mask, cores):
            table = [None] * mask.bit_count()
            it = (i for i in range(cores) if (mask >> i) & 1)
            for j, core in enumerate(it):
                table[j] = core
            return table

        self.assertEqual(rows(6, 3), [1, 2])
        self.assertEqual(rows(0x3E, 3), [1, 2, None, None, None])
        self.assertEqual(rows(0x3E, 6), [1, 2, 3, 4, 5])
        for mask in range(64):
            self.assertNotIn(None, rows(mask, 6))


@unittest.skipUnless(uc, "install unicorn==2.1.4 to execute the ARM64 workers")
class WorkerCode(unittest.TestCase):
    def setUp(self):
        self.cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        words, _ = program()
        for page in {p & ~4095 for p in (*words, 0xB2E570, TLS, 0x2BB01B0, 0x8F83C)}:
            self.cpu.mem_map(page, 4096)
        self.cpu.mem_map(POOL, SP - POOL)
        for p, word in words.items():
            self.put(p, "I", word)
        self.saved = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(19, 30)]

    def put(self, address, fmt, *args):
        self.cpu.mem_write(address, struct.pack("<" + fmt, *args))

    def get(self, address, fmt):
        return struct.unpack(
            "<" + fmt, self.cpu.mem_read(address, struct.calcsize("<" + fmt))
        )

    def run_to(self, start, end):
        self.cpu.emu_start(start, end, count=5000)
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_PC), end)

    def enter(self, pc, dest):
        for i, reg in enumerate(self.saved):
            self.cpu.reg_write(reg, 0xDEAD0000 + i)
        for i, value in enumerate((POOL, BATCH, TABLE)):
            self.cpu.reg_write(arm.UC_ARM64_REG_X0 + i, value)
        if pc in KICKS:
            self.cpu.reg_write(arm.UC_ARM64_REG_X0, 13)
            self.cpu.reg_write(arm.UC_ARM64_REG_X19, POOL)
            self.cpu.reg_write(arm.UC_ARM64_REG_X21, self.caller)
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, SP)
        self.cpu.reg_write(arm.UC_ARM64_REG_LR, 0xCAFE)
        self.run_to(pc, dest)
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_SP) % 16, 0)

    def returned(self, pc):
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_SP), SP)
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_LR), pc + 4)
        for i, reg in enumerate(self.saved):
            expected = 0xDEAD0000 + i
            if pc in KICKS:
                expected = {0: POOL, 2: self.caller}.get(i, expected)
            self.assertEqual(self.cpu.reg_read(reg), expected)

    def test_constructor_preserves_descriptor_and_calls_once(self):
        for pc in CTORS:
            for include in (0, 1, 2):
                for mask in (0, 1, 6, 8, 0x3E, 0xFFFFFFFF):
                    original = bytearray(range(48))
                    original[16] = include
                    struct.pack_into("<I", original, 36, mask)
                    self.cpu.mem_write(TABLE, bytes(original))
                    self.enter(pc, 0xB2E570)
                    self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X0), POOL)
                    self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X1), BATCH)
                    ptr = self.cpu.reg_read(arm.UC_ARM64_REG_X2)
                    expected = original[:]
                    if mask == 0xFFFFFFFF and include <= 1:
                        struct.pack_into("<I", expected, 36, 7)
                        self.assertNotEqual(ptr, TABLE)
                        self.cpu.reg_write(arm.UC_ARM64_REG_X0, 123)
                        self.run_to(self.cpu.reg_read(arm.UC_ARM64_REG_LR), pc + 4)
                        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X0), 123)
                    self.assertEqual(self.cpu.mem_read(ptr, 48), expected)
                    self.assertEqual(self.cpu.mem_read(TABLE, 48), original)
                    self.returned(pc)

    def pool(self, lanes):
        self.put(POOL, "IIQ", len(lanes), len(lanes), TABLE)
        for i, lane in enumerate(lanes):
            row = TABLE + 256 + 1024 * i
            self.put(TABLE + 8 * i, "Q", row)
            self.put(row + 8, "Q", row + 16)
            self.put(row + 16 + 0xB0, "I", 1 << lane)

    def test_projection_all_masks_and_dispatches(self):
        pins = [0, 1, 2, 3, 4, 5, 0x21, 31, 0xFFFFFFFF, 3, 5]
        self.put(BATCH, "IIQ", len(pins), 0, JOBS)
        self.put(BATCH + 0xA0, "I", len(pins))
        original = bytearray([0xAB] * (0x38 * (len(pins) + 1)))
        for i, pin in enumerate(pins):
            struct.pack_into("<I", original, 0x38 * i + 12, pin)
        self.put(POOL + 0x120, "Q", BATCH)
        for lanes in ([0, 1, 2], [1, 2], [0, 2], [0, 1, 2, 3, 4, 5], []):
            self.pool(lanes)
            reduced = lanes in ([0, 1, 2], [1, 2])
            for pc in KICKS:
                for self.caller, joins in ((0, 1), (3, 1), (5, 0)):
                    for mask in range(64):
                        self.cpu.mem_write(JOBS, bytes(original))
                        self.put(POOL + 0x110, "IIIB", mask, 77, 88, joins)
                        self.enter(pc, TLS)
                        self.returned(pc)
                        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X0), 13)
                        mapped = list(range(6))
                        if reduced:
                            mapped[3:] = [lanes[0], 1, 2]
                        active = {mapped[n] for n in range(6) if mask & (1 << n)}
                        self.assertEqual(
                            self.get(POOL + 0x110, "III"),
                            (sum(1 << n for n in active), 77, 88),
                        )
                        workers = active.intersection(lanes)
                        participants = workers | ({self.caller} if joins else set())
                        expected = original[:]
                        for i, pin in enumerate(pins):
                            if reduced and mask and 3 <= pin <= 5 and participants:
                                if joins and pin == self.caller:
                                    continue
                                dest = mapped[pin]
                                if dest not in workers:
                                    dest = min(workers) if workers else self.caller
                                self.assertIn(dest, participants)
                                struct.pack_into("<I", expected, 0x38 * i + 12, dest)
                        self.assertEqual(
                            self.cpu.mem_read(JOBS, len(expected)), expected
                        )

    def test_wait_checks_stop_without_manufacturing_completion(self):
        self.cpu.mem_map(POOL - 4096, 4096)
        for signal in (0, 1):
            for flags in range(4):
                self.cpu.mem_write(POOL, bytes(256))
                # Use a mapped event address with room below it for the context.
                self.enter(IDLE, 0x2BB01B0)
                self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X0), POOL)
                self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X1), 2097152)
                self.put(POOL - 0xC0, "I", flags)
                before = self.cpu.mem_read(POOL - 0xC0, 512)
                self.cpu.reg_write(arm.UC_ARM64_REG_X0, signal)
                self.run_to(
                    self.cpu.reg_read(arm.UC_ARM64_REG_LR),
                    0x8F83C if flags & 2 else IDLE + 4,
                )
                self.returned(IDLE)
                self.assertEqual(self.cpu.mem_read(POOL - 0xC0, 512), before)

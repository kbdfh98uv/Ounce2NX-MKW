"""Run the public ARMv8-A patches against synthetic private worker objects.

No game images, SDK code, firmware or console are used. The original calls
are intercepted at their real destinations. Dispatch and join resume at
the instruction after the displaced load.
"""

import struct
import unittest
from pathlib import Path

try:
    import unicorn as uc
    from unicorn import arm64_const as arm
except ImportError:
    # The C loader can still be tested without the optional CPU emulator.
    uc = arm = None

PROFILE = Path(__file__).resolve().parents[2] / "games/mario-kart-world/versions/917504"
CAVE = 0x5900000
POOL, BATCH, JOBS, TABLE, SP = 0x6000000, 0x6001000, 0x6002000, 0x6003000, 0x6010000
CTORS = (0xDCB560, 0xDCB704, 0xDCD504)
OWNER_BATCH = {0xDCB560: 8, 0xDCB704: 0xC8, 0xDCD504: 0x4C8}
KICKS = (0x8C8C0, 0x8DB68, 0x281BEA0)
JOINS = (0x8C74C, 0x8E520)
IDLE = 0x8EC34
ALLOC_TABLE, INIT_RING, ALLOC = 0xB2E6D0, 0xB2E928, 0x3F0BB0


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
            expected[pc] = 0xB9411276  # ldr w22, [x19, #0x110]
        expected[JOINS[0]] = 0xB980028A  # ldrsw x10, [x20]
        expected[JOINS[1]] = 0xB980026A  # ldrsw x10, [x19]
        expected[IDLE] = branch(IDLE, 0x2BB01C0)
        expected[ALLOC_TABLE] = branch(ALLOC_TABLE, ALLOC)
        expected[INIT_RING] = 0xA90F2349  # stp x9, x8, [x26, #0xf0]
        self.assertEqual(original, expected)
        self.assertEqual({pc for pc in words if pc < CAVE}, set(expected))
        for pc in expected:
            self.assertEqual(words[pc] >> 26, 0x25)  # BL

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
        for page in {p & ~4095 for p in (*words, ALLOC, 0xB2E570, 0x2BB01B0, 0x8F83C)}:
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
        if pc in CTORS:
            self.cpu.reg_write(arm.UC_ARM64_REG_X19, JOBS)
        if pc in KICKS:
            self.cpu.reg_write(arm.UC_ARM64_REG_X0, 13)
            self.cpu.reg_write(arm.UC_ARM64_REG_X19, POOL)
            self.cpu.reg_write(arm.UC_ARM64_REG_X20, self.sample)
            self.cpu.reg_write(arm.UC_ARM64_REG_X21, self.caller)
        if pc in JOINS:
            self.cpu.reg_write(arm.UC_ARM64_REG_X0, self.sample)
            self.cpu.reg_write(self.saved[int(pc == JOINS[0])], POOL)
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, SP)
        self.cpu.reg_write(arm.UC_ARM64_REG_LR, 0xCAFE)
        self.run_to(pc, dest)
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_SP) % 16, 0)

    def returned(self, pc, exclusion=None, selection=None):
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_SP), SP)
        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_LR), pc + 4)
        for i, reg in enumerate(self.saved):
            expected = 0xDEAD0000 + i
            if pc in CTORS and i == 0:
                expected = JOBS
            if pc in KICKS:
                expected = {0: POOL, 1: exclusion, 2: self.caller, 3: selection}.get(
                    i, expected
                )
            if pc in JOINS and i == int(pc == JOINS[0]):
                expected = POOL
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

    def test_capacity_comes_from_the_matching_batch_only(self):
        for pc, offset in OWNER_BATCH.items():
            self.cpu.mem_write(JOBS, bytes(0x500))
            self.put(TABLE + 0x10, "B", 1)
            self.put(TABLE + 0x24, "I", 0xFFFFFFFF)
            for capacity in (None, 0, 1, 63, 64, 65, 127, 1536, 4800, 65535, 65536):
                self.put(JOBS + offset, "Q", BATCH if capacity is not None else 0)
                self.put(BATCH, "I", capacity or 0)
                self.enter(pc, 0xB2E570)
                desc = self.cpu.reg_read(arm.UC_ARM64_REG_X2)
                width = capacity if capacity and 64 <= capacity < 65536 else 64
                self.assertEqual(self.get(desc + 48, "I"), (width,))
                self.run_to(self.cpu.reg_read(arm.UC_ARM64_REG_LR), pc + 4)
                self.returned(pc)

    def test_pending_ring_allocation_only_for_private_descriptor(self):
        sp = SP - 0x200
        reg = self.cpu.reg_write
        read = self.cpu.reg_read
        for count in (1, 2, 3, 5, 6):
            for copied, mask in ((False, 7), (True, 6), (True, 7)):
                descriptor = sp + 0x150 if copied else BATCH
                self.put(sp + 0xE0, "Q", sp + 0x140)
                self.put(descriptor + 0x24, "I", mask)
                owned = copied and mask == 7 and count in (2, 3)
                for width, result in (
                    (64, 0),
                    (64, TABLE),
                    (1536, TABLE),
                    (65535, TABLE),
                ):
                    self.put(descriptor + 48, "I", width)
                    self.put(POOL + 0x28, "QIII", POOL + 0x3C, 8, 0, 0)
                    reg(arm.UC_ARM64_REG_SP, sp)
                    reg(arm.UC_ARM64_REG_X19, descriptor)
                    reg(arm.UC_ARM64_REG_X21, POOL)
                    reg(arm.UC_ARM64_REG_X22, count)
                    for i, value in enumerate((JOBS, count * 8, 8, 0)):
                        reg(arm.UC_ARM64_REG_X0 + i, value)
                    self.run_to(ALLOC_TABLE, ALLOC)
                    size = count * 8 + ((count + 1) * 8 * width if owned else 0)
                    self.assertEqual(
                        [read(arm.UC_ARM64_REG_X0 + i) for i in range(4)],
                        [JOBS, size, 8, 0],
                    )
                    reg(arm.UC_ARM64_REG_X0, result)
                    if owned:
                        self.run_to(read(arm.UC_ARM64_REG_LR), ALLOC_TABLE + 4)
                    self.assertEqual(read(arm.UC_ARM64_REG_X0), result)
                    self.assertEqual(read(arm.UC_ARM64_REG_LR), ALLOC_TABLE + 4)
                    self.assertEqual(read(arm.UC_ARM64_REG_SP), sp)
                    caller = (
                        (TABLE + count * 8, width)
                        if owned and result
                        else (POOL + 0x3C, 8)
                    )
                    self.assertEqual(self.get(POOL + 0x28, "QIII"), (*caller, 0, 0))

    def test_worker_rings_are_disjoint_and_in_bounds(self):
        for count in (1, 2, 3, 6):
            base = TABLE + count * 8
            cases = [(j, TABLE) for j in range(count + 1)] + [(0, 0), (0, TABLE + 8)]
            for capacity in (8, 63, 64, 65, 1536, 4800, 65535, 65536):
                self.put(POOL + 0x28, "QI", base, capacity)
                for i, table in cases:
                    self.put(POOL, "IIQ", i, count, table)
                    self.cpu.reg_write(arm.UC_ARM64_REG_X21, POOL)
                    self.cpu.reg_write(arm.UC_ARM64_REG_X26, JOBS)
                    self.cpu.reg_write(arm.UC_ARM64_REG_X9, JOBS + 0x104)
                    self.cpu.reg_write(arm.UC_ARM64_REG_X8, 8)
                    self.cpu.reg_write(arm.UC_ARM64_REG_X0, JOBS + 0x148)
                    self.run_to(INIT_RING, INIT_RING + 4)
                    self.assertEqual(
                        self.cpu.reg_read(arm.UC_ARM64_REG_X0), JOBS + 0x148
                    )
                    owned = (
                        count in (2, 3)
                        and table == TABLE
                        and 64 <= capacity <= 65535
                        and i < count
                    )
                    expected = (
                        (base + (i + 1) * capacity * 8, capacity)
                        if owned
                        else (JOBS + 0x104, 8)
                    )
                    self.assertEqual(self.get(JOBS + 0xF0, "QQ"), expected)

    def pool(self, lanes):
        self.put(POOL, "IIQ", len(lanes), len(lanes), TABLE)
        for i, lane in enumerate(lanes):
            row = TABLE + 256 + 1024 * i
            self.put(TABLE + 8 * i, "Q", row)
            self.put(row + 8, "Q", row + 16)
            self.put(row + 16 + 0xB0, "I", 1 << lane)

    def test_large_projection_instruction_budget(self):
        # Count instructions from the hook through its return, independently
        # of host speed. The previous scan needed 5200 for this mixture.
        self.pool([0, 1, 2])
        self.caller, self.sample = 0, 1
        pins = [0x21, 1, 2, 4, 5, 0x21, 3, 0] * 64
        jobs = TABLE + 0x1000
        self.put(POOL + 0x110, "IIIB", 63, 0, 0, 1)
        self.put(POOL + 0x120, "Q", BATCH)
        self.put(BATCH, "IIQ", len(pins), 0, jobs)
        self.put(BATCH + 0xA0, "I", len(pins))
        for i, pin in enumerate(pins):
            self.put(jobs + 56 * i + 12, "I", pin)
        executed = 0

        def count(cpu, pc, size, data):
            nonlocal executed
            executed += 1

        self.cpu.hook_add(uc.UC_HOOK_CODE, count)
        self.enter(KICKS[1], KICKS[1] + 4)
        self.returned(KICKS[1], 0, 7)
        self.assertLess(executed, 5000)
        self.assertEqual(
            [self.get(jobs + 56 * i + 12, "I")[0] for i in range(len(pins))],
            [0x21, 1, 2, 1, 2, 0x21, 0, 0] * 64,
        )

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
                for self.caller, self.sample, joins in (
                    (0, 1, 1),
                    (1, 2, 1),
                    (3, 3, 1),
                    (4, 2, 1),
                    (5, 1, 0),
                    (5, 6, 1),
                ):
                    for mask in range(64):
                        self.cpu.mem_write(JOBS, bytes(original))
                        self.put(POOL + 0x110, "IIIB", mask, 77, 88, joins)
                        self.enter(pc, pc + 4)
                        self.assertEqual(self.cpu.reg_read(arm.UC_ARM64_REG_X0), 13)
                        mapped = list(range(6))
                        if reduced:
                            mapped[3:] = [lanes[0], 1, 2]
                        active = {mapped[n] for n in range(6) if mask & (1 << n)}
                        selection = sum(1 << n for n in active)
                        self.assertEqual(
                            self.get(POOL + 0x110, "III"), (selection, 77, 88)
                        )
                        stable = reduced and mask and joins and self.sample <= 5
                        self.returned(
                            pc, self.caller if stable else self.sample, selection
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

    def test_join_keeps_only_a_published_caller_in_a_reduced_pool(self):
        self.sample = 2
        for pc in JOINS:
            for lanes in ([1, 2], [0, 1, 2], [0, 2], [0, 1, 2, 3, 4, 5], []):
                self.pool(lanes)
                for caller, mask, count, first, batch in (
                    (0, 6, 3, POOL + 16, BATCH),
                    (4, 7, 4, POOL + 16, BATCH),
                    (6, 7, 4, POOL + 16, BATCH),
                    (0, 0, 1, POOL + 16, BATCH),
                    (0, 0x3F, 3, POOL + 16, BATCH),
                    (0, 6, 0, POOL + 16, BATCH),
                    (0, 6, 3, JOBS, BATCH),
                    (0, 6, 3, POOL + 16, 0),
                ):
                    self.put(POOL + 0x108, "I", caller)
                    self.put(POOL + 0x110, "I", mask)
                    self.put(POOL + 0x120, "Q", batch)
                    self.put(BATCH + 0x30, "IIQ", count, 6, JOBS)
                    self.put(JOBS, "Q", first)
                    before = self.cpu.mem_read(POOL, SP - POOL)
                    self.enter(pc, pc + 4)
                    self.returned(pc)
                    valid = (
                        lanes in ([1, 2], [0, 1, 2])
                        and 0 < mask < 8
                        and caller <= 5
                        and count
                        and first == POOL + 16
                        and batch
                    )
                    self.assertEqual(
                        self.cpu.reg_read(arm.UC_ARM64_REG_X0),
                        caller if valid else self.sample,
                    )
                    self.assertEqual(
                        self.cpu.reg_read(arm.UC_ARM64_REG_X10), len(lanes)
                    )
                    self.assertEqual(self.cpu.mem_read(POOL, SP - POOL), before)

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

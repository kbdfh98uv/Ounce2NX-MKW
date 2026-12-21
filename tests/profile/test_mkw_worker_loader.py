"""Exercise the native worker replay loader on a synthetic MAIN text buffer."""

import struct
import unittest

import verify_mkw_workers as workers
from test_mkw_workers import arm, uc, CAVE


class WorkerLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = workers.loader()
        cls.ini = workers.boot.reference_ini(workers.boot.PROFILE)
        cls.words = {}
        for line in cls.ini.decode().splitlines():
            if line.startswith("patch = "):
                _, _, site, old, *_ = line.split()
                assert site.startswith("main+")
                cls.words[int(site.split("+")[1], 0)] = int(old, 0)

    def setUp(self):
        # Include the SDK call stubs targeted by branches from the cave.
        self.image = bytearray(0x2C00000)
        for site, old in self.words.items():
            struct.pack_into("<I", self.image, site, old)

    def place(self, sdk=0x4000000, ini=None):
        return workers.place(
            self.lib,
            self.ini if ini is None else ini,
            self.image,
            len(self.image),
            sdk,
            0x200000,
        )

    def test_relocations_match_independent_encoding(self):
        cave = self.place()
        self.assertEqual(len(cave), 0x40C)
        self.assertEqual(len(self.words), 23)
        self.assertEqual(
            struct.unpack_from("<I", self.image, 0xCDC594)[0],
            workers.branch(0xCDC594, 0x4000000 + 0x164610),
        )
        for pc, old in self.words.items():
            self.assertNotEqual(struct.unpack_from("<I", self.image, pc)[0], old)

    @unittest.skipUnless(uc, "ARM64 execution requires Unicorn")
    def test_offline_camera_dispatch(self):
        cave = self.place()
        m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.mem_map(CAVE, 4096)
        m.mem_write(CAVE, cave)
        # A real 64-bit pointer can have a zero low word.
        service = 1 << 32
        m.mem_map(service, 4096)
        m.mem_write(service, struct.pack("<Q", service + 512))
        for pc, target, failure in ((0x25A6AC, 0x40, 0x25A6B8),
                                    (0x1C6B660, 0x54, 0x1C6B670)):
            self.assertEqual(self.words[pc], 0xF9400008)
            word = bytes(self.image[pc:pc + 4])
            self.assertEqual(word, struct.pack("<I", workers.branch(pc, CAVE + target, False)))
            m.mem_map(pc & ~4095, 4096)
            m.mem_write(pc, word)
            for arg in (0, service):
                with self.subTest(site=hex(pc), context=arg):
                    m.reg_write(arm.UC_ARM64_REG_X0, arg)
                    m.reg_write(arm.UC_ARM64_REG_X8, 123)
                    m.reg_write(arm.UC_ARM64_REG_LR, 456)
                    m.reg_write(arm.UC_ARM64_REG_NZCV, 0xB0000000)
                    end = pc + 4 if arg else failure
                    m.emu_start(pc, end, count=4)
                    self.assertEqual(m.reg_read(arm.UC_ARM64_REG_PC), end)
                    self.assertEqual(m.reg_read(arm.UC_ARM64_REG_X0), arg or 0x7C4)
                    self.assertEqual(m.reg_read(arm.UC_ARM64_REG_X8), service + 512 if arg else 123)
                    self.assertEqual(m.reg_read(arm.UC_ARM64_REG_LR), 456)
                    self.assertEqual(m.reg_read(arm.UC_ARM64_REG_NZCV), 0xB0000000)

    def test_last_word_mismatch_leaves_original_text_intact(self):
        for pc in (0xB2E928, 0xDCE850, 0xDCE854, 0x25A6AC, 0x1C6B660):
            with self.subTest(pc=pc):
                self.image[pc] ^= 1
                before = bytes(self.image)
                with self.assertRaises(ValueError):
                    self.place()
                self.assertEqual(self.image, before)
                self.image[pc] ^= 1

    def test_unreachable_sdk_and_incomplete_plan_fail_before_writes(self):
        before = bytes(self.image)
        with self.assertRaises(ValueError):
            self.place(sdk=0xF000000)
        self.assertEqual(self.image, before)
        with self.assertRaises(ValueError):
            self.place(ini=self.ini.replace(b"patch = main+0xb2e6d0", b"# omitted"))
        self.assertEqual(self.image, before)

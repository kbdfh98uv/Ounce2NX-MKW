"""Host-only preflight tests; no original game content or boot claim."""
import pathlib
import struct
import tempfile
import unittest
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from test_mkw_identity import make_fixture
import mkw_first_boot as boot


def pack(path, rows):
    index = bytearray()
    blobs = bytearray()
    off = 16 + 16 * len(rows)
    for key, stage in sorted(rows):
        dk = bytearray(512)
        struct.pack_into("<6I", dk, 0, boot.shpack.DKSH_MAGIC, 24, 256, 256, 24, 1)
        struct.pack_into("<I", dk, 24, boot.shpack.DKSH_TYPE[stage])
        b = bytes([boot.shpack.DK_STAGE[stage]]) + bytes(7) + dk
        index += struct.pack("<QII", key, off, len(b))
        blobs += b
        off += len(b)
    path.write_bytes(boot.shpack.MAGIC + struct.pack("<II", len(rows), 0) + index + blobs)


class FirstBoot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.profile, self.exefs = make_fixture(self.root)
        self.local = self.profile / "local.ini"
        self.local.write_text("exefs = " + str(self.exefs) + "\n")
        version = self.profile / "versions" / "917504" / "version.ini"
        with version.open("a") as f:
            f.write("memory = lazy_required\nlazy_heap_mib = 9728\nlazy_chunk_kib = 64\n")
        self.pack = self.root / "shaders.pack"
        self.inventory = self.root / "shaders.tsv"
        self.inventory.write_text("key\tstage\n0000000000000001\tvs\n0000000000000002\tps\n0000000000000003\tcs\n")

    def configure_pack(self, rows):
        pack(self.pack, rows)
        self.local.write_text("exefs = " + str(self.exefs) + "\nshader_pack = " + str(self.pack) + "\n")

    def test_loader_without_pack(self):
        report = boot.preflight(self.profile)
        self.assertEqual(report["matching_modules"], 5)
        self.assertEqual(report["mode"], "loader-only")
        self.assertFalse(report["hardware_boot_verified"])
        self.assertFalse(report["graphics_inventory_covered"])

    def test_partial_pixel_only_pack(self):
        self.configure_pack([(2, "ps")])
        report = boot.preflight(self.profile, inventory=self.inventory)
        self.assertEqual(report["pack_stages"], {"ps": 1})
        self.assertEqual(report["inventory_missing"], 2)
        self.assertEqual(report["missing_by_stage"], {"vs": 1, "cs": 1})
        self.assertIsNone(report["pack_uam_current"])
        with self.assertRaisesRegex(ValueError, "graphics probe"):
            boot.preflight(self.profile, inventory=self.inventory, graphics=True)

    def test_inventory_coverage(self):
        self.configure_pack([(1, "vs"), (2, "ps"), (3, "cs")])
        self.assertTrue(boot.preflight(self.profile, inventory=self.inventory, graphics=True)["graphics_inventory_covered"])

    def test_compiler_receipt_is_advisory(self):
        self.configure_pack([(1, "vs"), (2, "ps"), (3, "cs")])
        receipt = self.root / boot.shpack.RECORD_NAME
        receipt.write_text('{"uam_id":"6f5c8745a605bd60"}')
        report = boot.preflight(self.profile, inventory=self.inventory, graphics=True)
        self.assertFalse(report["pack_uam_current"])
        self.assertIn("11539", str(report["warnings"]))
        receipt.write_text('{"uam_id":"%s"}' % report["latest_uam_id"])
        self.assertTrue(boot.preflight(self.profile)["pack_uam_current"])
        receipt.write_text("[]")
        self.assertIsNone(boot.preflight(self.profile)["pack_uam_current"])

    def test_fix_precedence_and_missing_part(self):
        self.configure_pack([(1, "vs"), (2, "ps"), (3, "cs")])
        pack(self.root / "shaders.fix.pack", [(2, "cs")])
        self.assertEqual(boot.pack_inventory(self.pack)["0000000000000002"], "cs")
        pack(self.root / "shaders.2.pack", [(4, "vs")])
        with self.assertRaisesRegex(ValueError, "noncontiguous"):
            boot.pack_inventory(self.pack)

    def test_corrupt_module_type_and_span(self):
        self.configure_pack([(2, "ps")])
        raw = bytearray(self.pack.read_bytes())
        struct.pack_into("<I", raw, 32+8+24, 0)
        self.pack.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "DKSH stage"):
            boot.pack_inventory(self.pack)
        struct.pack_into("<I", raw, 24, 0xffffffff)
        self.pack.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "entry span"):
            boot.pack_inventory(self.pack)

    def test_missing_local_config(self):
        self.local.unlink()
        with self.assertRaisesRegex(ValueError, 'private local.ini'):
            boot.preflight(self.profile, self.exefs)

    def test_runtime_rejects_empty_parts_and_excess_bindings(self):
        self.configure_pack([])
        with self.assertRaisesRegex(ValueError, "pack index"):
            boot.pack_inventory(self.pack)
        self.configure_pack([(1, "vs")])
        raw = bytearray(self.pack.read_bytes())
        raw[33] = 17
        raw[40:40] = bytes(40)
        struct.pack_into("<I", raw, 28, len(raw)-32)
        self.pack.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "metadata"):
            boot.pack_inventory(self.pack)

    def test_queue_scratch_and_override_precedence(self):
        for stage, scratch in (("vs", 0x20200), ("cs", 0x100200), ("ps", 0x20000)):
            self.configure_pack([(1, stage)])
            raw = bytearray(self.pack.read_bytes())
            struct.pack_into("<I", raw, 40+24+20, scratch)
            self.pack.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "scratch"):
                boot.pack_inventory(self.pack)
        other = self.root / "shaders.1.pack"
        pack(other, [(2, "ps")])
        raw = bytearray(other.read_bytes())
        struct.pack_into("<I", raw, 12, boot.shpack.PACK_SCRATCH_SET | 0x20000)
        other.write_bytes(raw)
        self.assertEqual(len(boot.pack_inventory(self.pack)), 2)
        other.unlink()
        pack(self.root / "shaders.fix.pack", [(1, "ps")])
        self.assertEqual(len(boot.pack_inventory(self.pack)), 1)

    def test_storage_table_must_belong_to_pack(self):
        self.configure_pack([(1, "vs")])
        table = self.root / "shaders.sbuf"
        header = b"O2NSBUF1" + struct.pack("<II", 1, 0)
        for data in (header, header + struct.pack("<QB39x", 2, 1),
                     header + struct.pack("<QB39x", 1, 17)):
            table.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "shaders.sbuf"):
                boot.pack_inventory(self.pack)
        table.write_bytes(header + struct.pack("<QB39x", 1, 1))
        self.assertEqual(len(boot.pack_inventory(self.pack)), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

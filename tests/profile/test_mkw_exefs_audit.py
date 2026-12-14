"""Synthetic strict module/NPDM audits; no game content."""
import hashlib
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import mkw_exefs_audit as audit
from test_mkw_identity import make_fixture
import mkw_first_boot as boot


def nso(build_id, compressed=False):
    raw = (b"test" * 8, b"rodata" * 8, b"data" * 8)
    h = bytearray(0x100)
    h[:4] = b"NSO0"
    h[0x40:0x60] = bytes.fromhex(build_id)
    struct.pack_into("<I", h, 12, 0x38 | (7 if compressed else 0))
    struct.pack_into("<I", h, 0x3c, 0x1000)
    out = bytearray()
    for i, data in enumerate(raw):
        # LZ4 literal-only sequence, no external compressor dependency.
        stored = bytes([0xf0, len(data)-15])+data if compressed else data
        struct.pack_into("<III", h, 0x10+16*i, 0x100+len(out), 0x1000*i, len(data))
        struct.pack_into("<I", h, 0x60+4*i, len(stored))
        h[0xa0+32*i:0xc0+32*i] = hashlib.sha256(data).digest()
        out += stored
    return h+out


def npdm():
    data = bytearray(0x500)
    data[:4] = b"META"
    data[12] = 0x37
    data[14] = 44
    struct.pack_into("<II", data, 0x14, 0x4000000, 0)
    struct.pack_into("<I", data, 0x1c, 0x100000)
    struct.pack_into("<4I", data, 0x70, 0x400, 0x44, 0x80, 0x380)
    data[0x400:0x404] = b"ACI0"
    struct.pack_into("<Q", data, 0x410, 0x0400c3f00006e000)
    struct.pack_into("<II", data, 0x430, 0x40, 4)
    struct.pack_into("<I", data, 0x440, 7 | (59 << 4) | (28 << 10) | (5 << 24))
    data[0x380:0x384] = b"ACID"
    return data


class ExefsAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.profile, self.exefs = make_fixture(pathlib.Path(self.tmp.name))
        for i, (m, bid) in enumerate(audit.identity.EXPECTED_MODULE_IDS.items()):
            (self.exefs/m).write_bytes(nso(bid, compressed=bool(i%2)))
        (self.exefs/"main.npdm").write_bytes(npdm())

    def test_full_integrity(self):
        r = audit.audit(self.exefs)
        self.assertEqual(r["verified_segments"], 15)
        self.assertEqual(r["mapped_module_bytes"], 5*0x4000)
        self.assertEqual(r["npdm"]["main_stack_bytes"], 0x100000)
        self.assertTrue(r["npdm"]["switch2"])
        self.assertFalse(r["hardware_verified"])

    def test_corrupt_segment_with_same_build_id(self):
        p = self.exefs/"main"
        d = bytearray(p.read_bytes()); d[-1] ^= 1; p.write_bytes(d)
        with self.assertRaisesRegex(ValueError, "segment hash/length"):
            audit.audit(self.exefs)

    def test_bad_header(self):
        p = self.exefs/"main"
        d = bytearray(p.read_bytes())
        for off, val, msg in [(12, 0x18, "missing segment hashes"),
                              (0x14, 1, "segment span"),
                              (0x10, 0xfffffff0, "segment span"),
                              (0x94, 0xffffffff, "dynamic table")]:
            bad = bytearray(d); struct.pack_into("<I", bad, off, val); p.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, msg):
                audit.audit(self.exefs)

    def test_original_patch_words(self):
        word = struct.unpack("<I", b"test")[0]
        line = f"main+0x4 0x{word:08x} 0xd503201f note"
        self.assertEqual(audit.audit(self.exefs, [line])["verified_patch_words"], 1)
        for patch, message in [
            ("main+0x4 0x00000000 0xd503201f", "original patch word mismatch"),
            ("main+0x800 0x00000000 0xd503201f", "outside initialized"),
            ("main+0x1 0x00000000 0xd503201f", "invalid original"),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                audit.audit(self.exefs, [patch])
        with self.assertRaisesRegex(ValueError, "duplicate original"):
            audit.audit(self.exefs, [line, line])

    def test_invalid_npdm(self):
        p = self.exefs/"main.npdm"
        d = npdm(); d[0x380] = 0; p.write_bytes(d)
        with self.assertRaisesRegex(ValueError, "invalid Switch 2"):
            audit.audit(self.exefs)
        d = npdm()
        d[0x411] ^= 0x20
        p.write_bytes(d)
        with self.assertRaisesRegex(ValueError, "program ID"):
            audit.audit(self.exefs)

    def test_worker_cpu_capabilities(self):
        for offset, value in ((15, 3), (0x430, 0x48), (0x434, 3), (0x434, 0),
                              (0x440, 15), (0x442, 1), (0x443, 2)):
            with self.subTest(offset=offset, value=value):
                data = npdm()
                data[offset] = value
                (self.exefs / "main.npdm").write_bytes(data)
                with self.assertRaisesRegex(ValueError, "kernel capability|worker core"):
                    audit.inspect_npdm(self.exefs / "main.npdm")

    def test_deep_first_boot(self):
        (self.profile/"local.ini").write_text("exefs = " + str(self.exefs) + "\n")
        p = self.profile/"versions"/"917504"/"version.ini"
        with p.open("a") as f:
            f.write("memory = lazy_required\nlazy_heap_mib = 9728\nlazy_chunk_kib = 64\n")
            f.write("patch = main+0x4 0x74736574 0xd503201f\n")
        # This tiny fixture has one test patch rather than the real MAIN.
        digest = hashlib.sha256(boot.reference_ini(self.profile)).hexdigest()
        with patch.dict(boot.identity.REVIEWED, game_ini_sha256=digest):
            r = boot.preflight(self.profile, deep=True)
        self.assertEqual(r["verified_patch_words"], 1)
        self.assertEqual(r["verified_segments"], 15)
        self.assertFalse(r["hardware_boot_verified"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

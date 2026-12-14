"""Synthetic host tests for the MKW 1.8.0 identity verifier.

These fixtures validate the verifier's logic; they are not original game files
and do not count as a real dump scan or a console test.
"""
import pathlib
import struct
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_mkw_identity as verifier


GAME_PROGRAM_ID = 0x0400C3F00006E000
PROFILE_TITLE_ID = 0x0100A9F0C09B2000


def make_fixture(root):
    profile = root / "profile"
    versions = profile / "versions" / str(verifier.VERSION)
    versions.mkdir(parents=True)
    (profile / "profile.ini").write_text(
        "name = Mario Kart World\n"
        "folder = mario-kart-world\n"
        f"title_id = 0x{PROFILE_TITLE_ID:016x}\n"
        "author = Ounce2NX\n",
        encoding="utf-8",
    )
    version_ini = "".join(
        f"module_id = {name} {build_id}\n"
        for name, build_id in verifier.EXPECTED_MODULE_IDS.items()
    )
    (versions / "version.ini").write_text(version_ini, encoding="utf-8")

    # Keep the dump under a directory named 'base' to ensure the verifier
    # checks the NSO/RomFS identity, not the folder name.
    exefs = root / "base" / "exefs"
    exefs.mkdir(parents=True)
    for name, build_id in verifier.EXPECTED_MODULE_IDS.items():
        header = bytearray(0x60)
        header[:4] = b"NSO0"
        header[0x40:0x60] = bytes.fromhex(build_id)
        (exefs / name).write_bytes(header)

    npdm = bytearray(0xA0)
    npdm[:4] = b"META"
    struct.pack_into("<I", npdm, 0x70, 0x80)
    npdm[0x80:0x84] = b"ACI0"
    struct.pack_into("<Q", npdm, 0x90, GAME_PROGRAM_ID)
    (exefs / "main.npdm").write_bytes(npdm)

    romfs = exefs.parent / "romfs"
    resource = romfs / "System" / "Resource"
    resource.mkdir(parents=True)
    (resource / "ResourceSizeTable.Product.180.fixture.zs").write_bytes(b"fixture")
    movie = romfs / "Movie"
    movie.mkdir()
    (movie / "StaffRoll_00.webm").write_bytes(b"fixture")
    return profile, exefs


class MkwIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.profile, self.exefs = make_fixture(pathlib.Path(self.tmp.name))

    def test_matches_full_identity_and_numeric_version(self):
        report = verifier.verify_profile_identity(self.profile, self.exefs)
        self.assertEqual(report["version"], 917504)
        self.assertEqual(report["title_id"], PROFILE_TITLE_ID)
        self.assertEqual(report["program_id"], GAME_PROGRAM_ID)
        self.assertEqual(set(report["modules"]), set(verifier.EXPECTED_MODULE_IDS))
        self.assertTrue(report["staff_roll_present"])

    def test_rejects_mismatching_nso_build_id(self):
        path = self.exefs / "sdk"
        data = bytearray(path.read_bytes())
        data[0x5F] ^= 1
        path.write_bytes(data)
        with self.assertRaisesRegex(verifier.IdentityError, "sdk: NSO build ID mismatch"):
            verifier.verify_profile_identity(self.profile, self.exefs)

    def test_rejects_missing_nso(self):
        (self.exefs / "rtld").unlink()
        with self.assertRaisesRegex(verifier.IdentityError, "rtld: missing file"):
            verifier.verify_profile_identity(self.profile, self.exefs)

    def test_rejects_wrong_romfs_marker(self):
        marker = self.exefs.parent / "romfs" / "System" / "Resource" / "ResourceSizeTable.Product.180.fixture.zs"
        marker.unlink()
        (marker.parent / "ResourceSizeTable.Product.190.fixture.zs").write_bytes(b"fixture")
        with self.assertRaisesRegex(verifier.IdentityError, "no ResourceSizeTable.Product.180"):
            verifier.verify_profile_identity(self.profile, self.exefs)

    def test_rejects_profile_id_that_matches_game_program_id(self):
        # Exercise the collision guard even though the real guest ID lies
        # outside the range accepted for a host title.
        path = self.exefs / "main.npdm"
        data = bytearray(path.read_bytes())
        struct.pack_into("<Q", data, 0x90, PROFILE_TITLE_ID)
        path.write_bytes(data)
        with self.assertRaisesRegex(verifier.IdentityError, "game's own program ID"):
            verifier.verify_profile_identity(self.profile, self.exefs)

    def test_rejects_other_program(self):
        path = self.exefs / "main.npdm"
        data = bytearray(path.read_bytes())
        struct.pack_into("<Q", data, 0x90, 0x0100C3F00006E000)
        path.write_bytes(data)
        with self.assertRaisesRegex(verifier.IdentityError, "program ID"):
            verifier.verify_profile_identity(self.profile, self.exefs)

    def test_rejects_profile_build_id_table_drift(self):
        path = self.profile / "versions" / str(verifier.VERSION) / "version.ini"
        text = path.read_text(encoding="utf-8")
        text = text.replace(verifier.EXPECTED_MODULE_IDS["main"], "0" * 64)
        path.write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(verifier.IdentityError, "module_id table differs"):
            verifier.verify_profile_identity(self.profile, self.exefs)


if __name__ == "__main__":
    unittest.main(verbosity=2)

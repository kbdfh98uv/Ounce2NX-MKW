"""Synthetic shader pack and preflight tests. No guest code or GPU required."""
import json
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import mkw_first_boot as boot
import sdftp
import o2n_mesh_pack as mesh

pack = boot.shpack


def dksh(stage, scratch=0x800):
    data = bytearray(512)
    struct.pack_into("<6I", data, 0, pack.DKSH_MAGIC, 24, 256, 256, 24, 1)
    struct.pack_into("<6I", data, 24, pack.DKSH_TYPE[stage], 0, 16, 0, 0, scratch)
    return bytes(data)


def reflection(stage="vs"):
    # The binding order and numbers are deliberately unrelated to the slot IDs.
    sb = [dict(binding=12, slot=0, cb_slot=0, cb_offset=pack.SBUF_BASE[stage])]
    sb.extend(dict(binding=15-i, slot=i+1, cb_slot=255, cb_offset=o)
              for i, o in enumerate((2, 0, 3)))
    sb.append(dict(binding=3, slot=4, cb_slot=255, cb_offset=1))
    return dict(stage=stage, sbufs=sb, raw_window_abi=1)


class RawWindowPack(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.path = self.root / "shaders.pack"

    def write(self, path, entries):
        keys = [f"{k:016x}" for k in sorted(entries)]
        blobs = [pack.entry(m, dksh(m["stage"]))[0] for _, m in sorted(entries.items())]
        pack.write_part(str(path), keys, blobs)
        return keys, blobs

    def test_mixed_part_preserves_game_bindings_pixel_and_code(self):
        cs = reflection("cs")
        cs["textures"] = [dict(binding=2, handle=8)]
        keys, blobs = self.write(self.path, {1: reflection(), 2: cs, 3: dict(stage="ps")})
        self.assertEqual(self.path.read_bytes()[:8], b"O2NSHPK2")
        self.assertEqual(sdftp.pack_keys(self.path), {1, 2, 3})
        self.assertEqual(boot.pack_inventory(self.path), dict(zip(keys, ("vs", "cs", "ps"))))
        self.assertEqual(pack.read_pack(str(self.path))[0], dict(zip(keys, blobs)))
        self.assertEqual(mesh.pixel_entry(self.path, 3), mesh.sha(blobs[2]))
        self.assertEqual(pack.fix_plan(str(self.path), keys, blobs), [])
        self.assertEqual(blobs[1][8:10], bytes([2, 0]))
        for blob, stage in zip(blobs[:2], ("vs", "cs")):
            self.assertEqual(blob[4:6], b"\x05\x02")
            at = 8 + 2 * blob[2]
            self.assertEqual(blob[at:at+10], bytes([12, 0, 15, 130, 14, 128, 13, 131, 3, 129]))
            self.assertEqual(pack.entry_dksh(blob), dksh(stage))

    def test_raw_fix_with_legacy_base_and_no_storage_override(self):
        self.write(self.path, {1: dict(stage="ps"), 2: dict(stage="vs")})
        self.assertEqual(self.path.read_bytes()[:8], b"O2NSHPK1")
        fix = self.root / pack.FIX_NAME
        self.write(fix, {1: reflection()})
        self.assertEqual(fix.read_bytes()[:8], b"O2NSHPK2")
        self.assertEqual(boot.pack_inventory(self.path)[f"{1:016x}"], "vs")
        table = self.root / "shaders.sbuf"
        for key, slot in ((1, 0), (2, 0x81)):
            table.write_bytes(struct.pack("<8sIIQB7xBB30x", b"O2NSBUF1", 1, 0, key, 1, 0, slot))
            with self.assertRaisesRegex(ValueError, "shaders.sbuf"):
                boot.pack_inventory(self.path)

    def test_cli_fix_and_repack_preserve_raw_format_per_part(self):
        keys, _ = self.write(self.path, {i: dict(stage="vs") for i in range(1, 7)})
        for key in keys:
            m = reflection() if key == keys[0] else dict(stage="vs")
            (self.root / (key + ".json")).write_text(json.dumps(m))
            (self.root / (key + ".dksh")).write_bytes(dksh("vs"))
        command = [sys.executable, "-I", pack.__file__]
        dirs = f"{self.root}:{self.root}"
        subprocess.run([*command, "--fix-pack", self.path, dirs], capture_output=True, check=True)
        fix = self.root / pack.FIX_NAME
        self.assertEqual(self.path.read_bytes()[:8], b"O2NSHPK1")
        self.assertEqual(fix.read_bytes()[:8], b"O2NSHPK2")
        self.assertEqual(len(boot.pack_inventory(self.path)), len(keys))
        # Reusing the raw entry from an existing pack must preserve its ABI.
        (self.root / (keys[0] + ".dksh")).unlink()
        rebuilt = self.root / "merged.pack"
        subprocess.run([*command, "--base", fix, rebuilt, dirs], capture_output=True, check=True)
        self.assertEqual(rebuilt.read_bytes()[:8], b"O2NSHPK2")
        self.assertEqual(len(pack.read_pack(str(rebuilt))[0]), len(keys))

    def test_new_header_requires_a_raw_entry(self):
        self.write(self.path, {1: dict(stage="ps")})
        self.path.write_bytes(b"O2NSHPK2" + self.path.read_bytes()[8:])
        with self.assertRaisesRegex(ValueError, "raw window"):
            boot.pack_inventory(self.path)
        with self.assertRaisesRegex(ValueError, "raw window"):
            pack.read_pack(str(self.path))

    def test_incomplete_or_ambiguous_reflection_rejected(self):
        for field, value in (("binding", 12), ("binding", -1), ("binding", 16),
                             ("cb_offset", 2), ("cb_offset", 4), ("cb_offset", True),
                             ("cb_slot", 5), ("cb_offset", -1), ("binding", 1.0)):
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "raw window"):
                m = reflection()
                m["sbufs"][-1][field] = value
                pack.entry(m, dksh("vs"))
        for i in range(5):
            with self.subTest(missing=i), self.assertRaisesRegex(ValueError, "raw window"):
                m = reflection()
                del m["sbufs"][i]
                pack.entry(m, dksh("vs"))
        for version in (True, 1.0, "1", None, 0, 2):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "raw window"):
                pack.entry(dict(reflection(), raw_window_abi=version), dksh("vs"))
        with self.assertRaisesRegex(ValueError, "raw window"):
            pack.entry(dict(stage="vs", sbufs=reflection()["sbufs"]), dksh("vs"))

    def test_stage_and_queue_limits(self):
        for stage in ("gs", "hs", "ds", "ps"):
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, "raw window"):
                pack.entry(reflection(stage), dksh(stage))
        for stage, maximum in (("cs", 0x2000), ("vs", 0x20000)):
            pack.entry(reflection(stage), dksh(stage, maximum))
            with self.assertRaisesRegex(ValueError, "raw window"):
                pack.entry(reflection(stage), dksh(stage, maximum + 1))

    def test_corrupt_raw_part_cannot_be_installed_or_reused(self):
        self.write(self.path, {1: reflection("cs")})
        original = self.path.read_bytes()
        for at, value in ((7, ord("1")), (32+5, 0), (32+8, 15), (32+9, 1),
                          (32+11, 0x84), (32+11, 0x83), (32+24+45, 0x21)):
            with self.subTest(at=at, value=value):
                data = bytearray(original)
                data[at] = value
                self.path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, "raw window"):
                    boot.pack_inventory(self.path)
                with self.assertRaisesRegex(ValueError, "raw window"):
                    pack.read_pack(str(self.path))

    def test_invalid_reflection_does_not_replace_previous_pack(self):
        self.write(self.path, {1: dict(stage="vs")})
        previous = self.path.read_bytes()
        m = reflection()
        m["sbufs"].pop()
        (self.root / "0000000000000001.json").write_text(json.dumps(m))
        (self.root / "0000000000000001.dksh").write_bytes(dksh("vs"))
        result = subprocess.run([sys.executable, "-I", pack.__file__, str(self.path),
                                 f"{self.root}:{self.root}"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("raw window", result.stderr)
        self.assertEqual(previous, self.path.read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)

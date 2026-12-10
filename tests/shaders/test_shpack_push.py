"""Regression for preserving NVN2 push constants in conventional packs."""
import json
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/host"))
import o2n_shpack as shpack


class ShaderPackPushConstants(unittest.TestCase):
    def test_pack_retains_c24_for_graphics_and_compute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            dksh_dir, meta_dir = root / "dksh", root / "meta"
            dksh_dir.mkdir()
            meta_dir.mkdir()
            for i, (stage, dk_type) in enumerate((("vs", 0), ("ps", 1), ("cs", 5)), 1):
                key = f"{i:016x}"
                dksh = bytearray(512)
                struct.pack_into("<7I", dksh, 0, shpack.DKSH_MAGIC, 24, 256, 256, 24, 1, dk_type)
                (dksh_dir / (key + ".dksh")).write_bytes(dksh)
                (meta_dir / (key + ".json")).write_text(json.dumps({
                    "stage": stage,
                    "cbufs": [{"binding": 1, "slot": 18}, {"binding": 4, "slot": 24}],
                }))

            pack = root / "shaders.pack"
            result = subprocess.run([
                sys.executable, "-I", shpack.__file__, str(pack), f"{dksh_dir}:{meta_dir}",
            ], check=True, capture_output=True, text=True)
            self.assertNotIn("were dropped", result.stdout)
            modules, _ = shpack.read_pack(str(pack))
            self.assertEqual(len(modules), 3)
            for key, entry in modules.items():
                self.assertEqual(entry[1], 2)
                self.assertEqual(entry[8:12], bytes((1, 18, 4, 24)))
                self.assertEqual(shpack.entry_dksh(entry), (dksh_dir / (key + ".dksh")).read_bytes())

    def test_other_out_of_range_banks_are_not_passed_through(self):
        pairs, dropped = shpack.buffers([
            {"binding": 1, "slot": 19},
            {"binding": 2, "slot": 25},
            {"binding": 16, "slot": 24},
        ])
        self.assertEqual(pairs, [])
        self.assertEqual(dropped, 3)


if __name__ == "__main__":
    unittest.main()

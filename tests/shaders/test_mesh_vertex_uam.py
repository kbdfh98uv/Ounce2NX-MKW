"""Optional Maxwell compile check for the exact sources used in the host raster test."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_mesh_pack import mp
from test_mesh_vertex_gl import paired_sources


@unittest.skipUnless(os.environ.get("O2N_UAM"), "set O2N_UAM to test Maxwell compilation")
class MaxwellPair(unittest.TestCase):
    def test_raster_sources_compile_to_expected_stages(self):
        compiler = str(Path(os.environ["O2N_UAM"]).resolve(strict=True))
        for name, primitive, flat_alpha in (("vertex-only", False, False),
                                            ("flat-uint", True, False),
                                            ("flat-float", True, True)):
            ts, tc, ms, mc, vs, _, ps = paired_sources(primitive, flat_alpha)
            stages = (("task", "comp", mp.TASK, ts, tc),
                      ("mesh", "comp", mp.MESH, ms, mc),
                      ("vertex", "vert", mp.VERTEX, vs, None),
                      ("pixel", "frag", mp.PIXEL, ps, None))
            with tempfile.TemporaryDirectory() as tmp:
                for label, stage, role, source, contract in stages:
                    with self.subTest(variant=name, stage=label):
                        inp = Path(tmp) / f"{label}.{stage}"
                        out = Path(tmp) / f"{label}.dksh"
                        inp.write_text(source, encoding="utf-8")
                        result = subprocess.run(
                            [compiler, "-s", stage, "-o", str(out), str(inp)],
                            capture_output=True, text=True, timeout=90
                        )
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        scratch, shared, local = mp.dksh_info(out.read_bytes(), role)
                        self.assertLessEqual(scratch, 8192)
                        self.assertEqual(local, contract["local"][0] if contract else 0)
                        self.assertGreaterEqual(shared, contract["shared_bytes"] if contract else 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

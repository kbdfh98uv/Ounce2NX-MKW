"""Exercise the packaged compiler with synthetic menu-like GLSL."""

import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/shaders"))
from o2n_shbuild import UAM_CHANGES, UamChanges

UAM = ROOT / "external/bin/o2n-uam"
FRAG = """#version 450
layout(location=0) flat in int seed;
layout(location=0) out ivec4 out_value;
void main() {
    out_value = ivec4(seed * -7, seed * -9, seed * -15, seed * -17);
    if (seed == 2) {out_value.y = 11; return;}
    if (seed > 20) {out_value.z = 33; return;}
    out_value.w = seed;
}
"""


def source_id():
    script = (ROOT / "scripts/build-shader-tools.sh").read_text()
    commit = re.search(r"^UAM_COMMIT=([0-9a-f]+)$", script, re.MULTILINE).group(1)
    path = "tools/shaders/uam/o2n-uam.patch"
    patch = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
    return hashlib.sha256(f"{commit}\n{patch}  {path}\n".encode()).hexdigest()[:16]


class MenuShaders(unittest.TestCase):
    def test_no_stale_dksh(self):
        current = source_id()
        versions = json.loads(Path(UAM_CHANGES).read_text())["changes"]
        self.assertEqual(versions[-1]["id"], current)
        cache = UamChanges(str(UAM), current)
        memo = {"rc": 0, "uam_id": "6f5c8745a605bd60"}
        self.assertFalse(cache.keeps(memo, b"void main() {}", None))
        memo["uam_id"] = current
        self.assertTrue(cache.keeps(memo, FRAG.encode(), None))

    @unittest.skipUnless(UAM.is_file(), "run after building o2n-uam")
    def test_maxwell_products_and_exit(self):
        self.assertEqual(
            subprocess.check_output([UAM, "--o2n-id"], text=True).strip(), source_id()
        )
        with tempfile.TemporaryDirectory() as tmp:
            src, module, raw = [
                Path(tmp) / x for x in ("test.frag", "test.dksh", "test.raw")
            ]
            src.write_text(FRAG)
            subprocess.run(
                [UAM, "-s", "frag", "-o", module, "-r", raw, src], check=True
            )
            self.assertEqual(module.read_bytes()[:4], b"DKSH")
            # Maxwell schedule words occupy every fourth slot. Match the
            # emitter's GPR ISCADD encoding, independent of register allocation.
            ops = [
                w
                for n, (w,) in enumerate(struct.iter_unpack("<Q", raw.read_bytes()))
                if n % 4
            ]
            self.assertTrue(any(w >> 52 == 0xE30 for w in ops), "no EXIT")
            adds = [w for w in ops if (w >> 48) & 0xFFF8 == 0x5C18]
            self.assertEqual(
                sorted(((w >> 39) & 31, (w >> 48) & 3) for w in adds), [(3, 2), (4, 2)]
            )
            # -(2^n+1) must retain its signed multiplier, never ISCADD with two negations.
            immediates = {(w >> 20) & 0xFFFFFFFF for w in ops if w >> 56 == 1}
            self.assertLessEqual({(-9) & 0xFFFFFFFF, (-17) & 0xFFFFFFFF}, immediates)


if __name__ == "__main__":
    unittest.main()

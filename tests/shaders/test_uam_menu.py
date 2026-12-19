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


# In the old traversal the two paths rejoin, but the epilogue never
# reaches the emitter. Keep this independent of the ISCADD test.
EARLY = """#version 450
layout(location=1) in vec4 v;
layout(location=0) out vec4 color;
void main() {
    vec4 x = v;
    if (int(v.x) < 12) {
        x = x.wzyx;
    } else {
        x = x.yxwz + v;
        color = x;
        return;
    }
    color = x + v;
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

    def compile_ops(self, shader):
        with tempfile.TemporaryDirectory() as tmp:
            src, module, raw = [
                Path(tmp) / x for x in ("test.frag", "test.dksh", "test.raw")
            ]
            src.write_text(shader)
            subprocess.run(
                [UAM, "-s", "frag", "-o", module, "-r", raw, src], check=True
            )
            self.assertEqual(module.read_bytes()[:4], b"DKSH")
            # Maxwell schedule words occupy every fourth slot. Match the
            # emitter's instructions independently of register allocation.
            return [
                w
                for n, (w,) in enumerate(struct.iter_unpack("<Q", raw.read_bytes()))
                if n % 4
            ]

    @unittest.skipUnless(UAM.is_file(), "run after building o2n-uam")
    def test_cross_edge_emits_exit(self):
        self.assertTrue(
            any(w >> 52 == 0xE30 for w in self.compile_ops(EARLY)), "no EXIT"
        )

    @unittest.skipUnless(UAM.is_file(), "run after building o2n-uam")
    def test_uniform_texture_emits_bindless_sample(self):
        ops = self.compile_ops("""#version 450
#extension GL_ARB_bindless_texture : require
layout(binding=1, std140) uniform Data { vec4 words[2]; };
layout(location=0) in vec2 uv;
layout(location=0) out vec4 color;
void main() {
    uint handle = floatBitsToUint(words[1].x);
    uint tex = handle & 0xfffffu;
    uint samp = handle >> 20;
    color = texture(sampler2D(uvec2(tex | (samp << 20), 0u)), uv);
}
""")
        # Maxwell TEX.B and TEX encodings in the vendored Decoders/InstTable.cs.
        self.assertEqual(sum(w >> 54 == 0x37A for w in ops), 1, "missing TEX.B")
        self.assertFalse(any(w >> 59 == 0b11000 for w in ops), "static TEX")

    @unittest.skipUnless(UAM.is_file(), "run after building o2n-uam")
    def test_maxwell_products_and_exit(self):
        self.assertEqual(
            subprocess.check_output([UAM, "--o2n-id"], text=True).strip(), source_id()
        )
        ops = self.compile_ops(FRAG)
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

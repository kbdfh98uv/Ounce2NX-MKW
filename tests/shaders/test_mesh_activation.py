"""Exact one-tuple opt-in receipt against actual pack fixtures."""
import importlib.util
import pathlib
import os
import subprocess
import tempfile
import unittest
from test_mesh_pack import Fixture, ROOT

spec = importlib.util.spec_from_file_location("activate", ROOT / "tools/host/o2n_mesh_activate.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class Activation(unittest.TestCase):
    def test_receipt_identity_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            f = Fixture(p)
            f.build()
            pack = p / "out/shaders.mesh.pack"
            raw = pack.read_bytes()
            keys = (int(f.stems["ts"].split("-")[1],16),int(f.stems["ms"].split("-")[1],16),11)
            r = mod.make_receipt(pack,raw[48:80],keys)
            self.assertEqual(len(r),96)
            self.assertEqual(r[:8],b"O2NMACT1")
            self.assertEqual(r[8:72],raw[48:112])
            with self.assertRaises(ValueError):
                mod.make_receipt(pack,bytes(32),keys)
            with self.assertRaises(ValueError):
                mod.make_receipt(pack,raw[48:80],(keys[0],keys[1],99))
            for at in (80,112,len(raw)-1):
                bad = bytearray(raw);bad[at] ^= 1
                pack.write_bytes(bad)
                with self.assertRaises(ValueError):
                    mod.make_receipt(pack,raw[48:80],keys)
            pack.write_bytes(raw[:-1])
            with self.assertRaises(ValueError):
                mod.make_receipt(pack,raw[48:80],keys)

    @unittest.skipUnless(os.environ.get("O2N_DEKO_INCLUDE"), "Deko3D header path not supplied")
    def test_actual_runtime_activation_route(self):
        src = (ROOT / "src/runtime/nvn_dk.c").read_text()
        funcs = []
        for name in ("static inline void render_predicate_end(",
                     "static const char *mesh_activate_draw("):
            start = src.index(name)
            funcs.append(src[start:src.index("\n}",start)+2])
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"activation_hook.h").write_text("\n".join(funcs)+"\n")
            exe=p/"activate"
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror","-Iinclude","-I"+tmp,
                            "-isystem",os.environ["O2N_DEKO_INCLUDE"],"tests/shaders/mesh_activation_mock.c",
                            "src/common/mesh_plan.c","-o",str(exe)],cwd=ROOT,check=True)
            subprocess.run([str(exe)],check=True)

if __name__ == "__main__":
    unittest.main()

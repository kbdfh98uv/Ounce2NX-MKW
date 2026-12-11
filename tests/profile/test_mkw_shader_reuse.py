"""Host regression for exact-input shader reuse; no proprietary shader data."""
import gzip
import json
import pathlib
import struct
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/shaders"))
import o2n_shbuild as build


class ShaderReuse(unittest.TestCase):
    def test_interrupted_pass_retries_incomplete_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = pathlib.Path(tmp)
            glsl = work / "glsl"
            glsl.mkdir()
            intact, missing, empty, failed, pending = [f"{i:016x}" for i in range(5)]
            keys = (intact, missing, empty, failed, pending)
            jobs = [{"key": key} for key in keys]
            (work / build.DONE_NAME).write_text("next\n" + "\n".join(keys[:-1]))
            for key in (intact, missing, empty):
                (glsl / (key + ".json")).write_text("{}")
            (glsl / (intact + ".glsl")).write_text("shader")
            (glsl / (empty + ".glsl.gz")).touch()
            fails = {failed: ("unsupported instruction", ""), pending: ("old failure", "")}

            retry, kept_fails, resumed = build.translation_plan(work, jobs, "next", "old", fails, None)

            self.assertEqual([job["key"] for job in retry], [missing, empty, pending])
            self.assertEqual(kept_fails, {failed: fails[failed]})
            self.assertEqual(resumed, 2)

    def test_reuse_requires_identical_constants_and_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            work = root / "work"
            (work / "glsl").mkdir(parents=True)
            extract = root / "extract"
            (extract / "parts").mkdir(parents=True)
            part = bytearray()
            jobs = []
            rows = {}
            for i, (code, c1, local) in enumerate([
                (b"code", b"same", [4, 1, 1]),
                (b"code", b"same", [4, 1, 1]),
                (b"code", b"diff", [4, 1, 1]),
                (b"code", b"same", [8, 1, 1]),
                (b"fail", b"same", [4, 1, 1]),
                (b"fail", b"same", [4, 1, 1]),
            ], 1):
                k = f"{i:016x}"
                ctl = bytearray(0x48)
                struct.pack_into("<I", ctl, 0x38, len(code))
                struct.pack_into("<II", ctl, 0x40, len(code), len(code) + len(c1))
                rows[k] = ("cs", "0.bin", len(part), len(ctl), len(code) + len(c1))
                part += ctl + code + c1
                jobs.append(dict(key=k, stage="cs", code=str(work / "in" / (k + ".code")),
                                 c1=str(work / "in" / (k + ".c1")), local=local))
            (extract / "parts" / "0.bin").write_bytes(part)
            opts = types.SimpleNamespace(work=str(work), extract=str(extract), rows=rows, j=1)
            called = []
            def fake_translate(opts, batch, fails):
                for j in batch:
                    k = j["key"]
                    called.append(k)
                    code = pathlib.Path(j["code"]).read_bytes()
                    if code == b"fail":
                        fails[k] = ("fixture failure", "")
                        continue
                    (work / "glsl" / (k + ".glsl")).write_bytes(code + pathlib.Path(j["c1"]).read_bytes())
                    (work / "glsl" / (k + ".json")).write_text(json.dumps({"key": k, "local": j["local"]}))
            fails = {}
            with patch.object(build, "translate_batch", fake_translate), patch.object(build, "BATCH", 1):
                build.translate(opts, jobs, fails, log=True)
            self.assertEqual(called, [jobs[i]["key"] for i in (0, 2, 3, 4)])
            k1, k2 = (j["key"] for j in jobs[:2])
            self.assertEqual(gzip.decompress((work / "glsl" / (k1 + ".glsl.gz")).read_bytes()),
                             gzip.decompress((work / "glsl" / (k2 + ".glsl.gz")).read_bytes()))
            self.assertEqual(json.loads((work / "glsl" / (k2 + ".json")).read_text())["key"], k2)
            self.assertEqual(fails[jobs[4]["key"]], fails[jobs[5]["key"]])
            self.assertEqual((work / build.DONE_NAME).read_text().splitlines(), [j["key"] for j in jobs])
            self.assertFalse(list((work / "in").iterdir()))

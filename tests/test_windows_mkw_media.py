"""Regression coverage for a Windows MKW job with two independent failures."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/host"), str(ROOT / "games/mario-kart-world/tools")]
import o2n_movies as movies
import prepare_ndsr as ndsr


class MovieFit(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="movie fit ")
        self.addCleanup(scratch.cleanup)
        self.src = Path(scratch.name) / "original.webm"
        self.src.write_bytes(bytes(961560))
        self.dst = str(self.src.with_name("new.webm"))
        self.m = movies.Movie("video.webm", "video.webm", 961560, 0, 961560)
        self.m.info = {"video": {"width": 1280, "height": 720, "r_frame_rate": "60/1"}}
        self.a = argparse.Namespace(max=(640, 360), fps=30, crf=30, max_rate=None, speed=2)

    def encode(self):
        movies.encode(self.a, self.m, str(self.src), self.dst)

    def test_old_oversize_cache_then_reuse(self):
        cache = {"max": [640, 360], "fps": 30, "crf": 30, "speed": 2, "max_rate": 1.0, "src": 961560}
        Path(self.dst + ".json").write_text(json.dumps(cache))
        Path(self.dst).write_bytes(bytes(1316457))
        rates = []

        def smaller(a, m, src, dst):
            rates.append((a.crf, a.max_rate))
            self.assertEqual((a.max, a.fps), (self.a.max, self.a.fps))
            Path(dst).write_bytes(bytes(961520 if len(rates) == 1 else 961519))

        with mock.patch.object(movies, "encode_now", smaller):
            self.encode()
            self.encode()
        self.assertEqual(len(rates), 2)
        self.assertLess(rates[1][1], rates[0][1])
        self.assertLess(rates[0][1], 1)
        self.assertGreater(rates[1][0], rates[0][0])
        self.assertEqual((self.a.max_rate, self.a.crf), (None, 30))
        self.assertEqual(self.src.stat().st_size, 961560)

    def test_no_truncation_or_success_if_it_never_fits(self):
        with mock.patch.object(movies, "encode_now",
                               side_effect=lambda *x: Path(self.dst).write_bytes(bytes(962000))) as run:
            with self.assertRaisesRegex(movies.Error, "after retries"):
                self.encode()
            self.assertEqual(run.call_count, 7)
        self.assertFalse(Path(self.dst + ".json").exists())
        self.assertEqual(Path(self.dst).stat().st_size, 962000)


class PackedMovies(unittest.TestCase):
    def test_export_leaves_boot_profile_untouched(self):
        sys.path.insert(0, str(ROOT / "tools/engine"))
        import o2n_engine as engine
        name = "mario-kart-world"
        self.assertTrue(engine.game_info(name)["movie_export_only"])
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "movies.pack"
            old.write_bytes(b"previous")
            def run(argv, **kwargs):
                Path(argv[argv.index("--pack") + 1]).write_bytes(b"export")
                return mock.Mock(stdout=["o2n_movies: 1 WebM movies, 1 larger than 640x360"],
                                 wait=lambda: 0)
            with mock.patch.multiple(engine, pin_version=mock.Mock(), check_output=mock.Mock(),
                                     dump_check=mock.Mock(return_value=(True, "")),
                                     ffmpeg_check=mock.Mock(return_value=("ffmpeg", "")),
                                     dump_paths=mock.Mock(return_value=("", tmp, [])),
                                     job_dir=mock.Mock(return_value=tmp), emit=mock.Mock(),
                                     movie_target=mock.Mock(return_value=str(old)),
                                     choose_pack=mock.Mock(side_effect=AssertionError("activated"))), \
                    mock.patch.object(engine.subprocess, "Popen", run):
                result = engine.cmd_movies([name])
            self.assertIsNone(result["pack"])
            self.assertEqual(Path(result["exported"]).read_bytes(), b"export")
            self.assertEqual(old.read_bytes(), b"previous")


class ExperimentalNdsr(unittest.TestCase):
    def test_binds_module_and_key(self):
        a, b = "0" * 16, "1" * 16
        digest = ndsr.entries_digest({a: b"first", b: b"second"})
        self.assertEqual(digest, ndsr.entries_digest({b: b"second", a: b"first"}))
        self.assertNotEqual(digest, ndsr.entries_digest({a: b"second", b: b"first"}))
        self.assertNotEqual(digest, ndsr.entries_digest({a: b"first", b: b"changed"}))

    def test_only_exact_overflows(self):
        keys = {f"{i:016x}" for i in range(30)}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failed.txt"
            lines = [k + "\tcs\tuam_failed\terror: the shader needs 71825 temporaries and "
                     "133 immediates; TGSI indexes at most 65472 and 32767\n" for k in keys]
            path.write_text("".join(lines))
            ndsr.check_failures(path, keys)
            for bad in (lines[:-1], lines + [lines[0]], lines[1:] + [lines[-1]],
                        [lines[0].replace("71825", "65472")] + lines[1:]):
                path.write_text("".join(bad))
                with self.assertRaises(ValueError):
                    ndsr.check_failures(path, keys)

    def test_reject_short_inventory_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            file = base / "shaders.tsv"
            file.write_text("key\tstage\tsource\n0000000000000000\tcs\tother\n")
            with self.assertRaisesRegex(ValueError, "Inventario"):
                ndsr.prepare(file, base, base / "shaders.pack", base / "out")
            self.assertFalse((base / "out").exists())


if __name__ == "__main__":
    unittest.main()

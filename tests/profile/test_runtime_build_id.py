"""Keep the local NSO build record tied to the last compiled profile."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class RuntimeBuildId(unittest.TestCase):
    def test_compiled_profiles_and_staging_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            inc = repo / "games/test/versions/1"
            inc.mkdir(parents=True)
            script = repo / "scripts/runtime-build-id.sh"
            script.parent.mkdir()
            shutil.copyfile(ROOT / "scripts" / script.name, script)
            nso = repo / "test.nso"
            nso.write_bytes(bytes(64) + bytes(range(8)))

            def git(*args):
                return subprocess.check_output(
                    ["git", *args], cwd=repo, text=True
                ).strip()

            def record(revision):
                expected = f"0001020304050607 {revision}"
                output = subprocess.check_output(
                    ["bash", script, nso], cwd=repo, text=True
                )
                self.assertEqual(output.strip(), "runtime build " + expected)
                lines = (repo / "private/runtime-builds.txt").read_text().splitlines()
                self.assertEqual(lines.count(expected), 1)

            git("init", "-q")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            inputs = ["nvn_sdk.inc", "workers.inc", "first-boot.inc"]
            for name in inputs:
                (inc / name).write_text("initial\n")
            git("add", "games")
            git("commit", "-qm", "Initial profile")
            revision = git("rev-parse", "--short=7", "HEAD")
            record(revision)
            for name in inputs:
                with self.subTest(name=name):
                    (inc / name).write_text("updated\n")
                    record(revision + "-dirty")
                    git("add", "games")
                    record(revision + "-dirty")
                    git("commit", "-qm", name)
                    revision = git("rev-parse", "--short=7", "HEAD")
                    record(revision)

            (inc / "game.ini").write_text("# staging only\n")
            git("add", "games")
            git("commit", "-qm", "Update SD file only")
            record(revision)

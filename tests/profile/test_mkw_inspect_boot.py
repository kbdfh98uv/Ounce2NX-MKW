"""Synthetic examples only. The runtime background is not a game frame."""

import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
inspect = runpy.run_path(str(ROOT / "games/mario-kart-world/tools/inspect_boot.py"))[
    "inspect"
]
HEADER = """I Ounce2NX 0.1.3 runtime (build 1234567890abcdef)
I boot profile: update 917504, 5 module IDs, 23 patches and 205 cave words match
I gfx: colour 000000 on the game layer: 1 frames in 2 ms
"""
FRAME = """I NVN: present 1 (texture slot 2, copied); 0 deko3d errors so far, uptime 500 ms
I NVN: present 1 window slot 2, 17 color draws issued since window init, 576/576 valid source samples, 100 differ from first (low 24 bits)
I NVN: present 1: the game picture has 215 of 576 grid samples not black (columns 0-31, rows 0-17 of 32x18; brightest ffffffff)
"""


class BootEvidence(unittest.TestCase):
    def test_frame_survives_later_failure(self):
        denied = "E NVN: memory pool 43: no room to map 0x1000 bytes\n"
        result = inspect(
            (
                HEADER
                + denied * 2
                + FRAME
                + """
I NVN: present 64 (texture slot 1, copied); 1 deko3d errors so far, uptime 2600 ms
E crash #0 on thread 23: data abort
I game stopped: out of memory (code 0x101, 0x1, 0x2) at main+0x1234 on thread 23
I memory final: physical kernel total 100 MiB, used 99 MiB, free 0 MiB; min free 0 MiB
"""
            ).splitlines()
        )
        self.assertEqual(result["first_frame"]["nonblack"], 215)
        self.assertEqual(result["last_logged_copy"]["present"], 64)
        self.assertEqual(result["gpu_pool_ids_denied"], 1)
        self.assertEqual(result["stop"]["reason"], "out of memory")
        self.assertEqual(result["final_mib"]["free"], 0)

    def test_insufficient_evidence(self):
        for data in (
            "",
            FRAME.splitlines()[0],
            FRAME.replace("copied", "skipped"),
            FRAME.replace("window slot 2", "window slot 3"),
            FRAME.replace("present 1:", "present 2:"),
            FRAME.replace("17 color", "0 color"),
            FRAME.replace("576/576", "570/576"),
            FRAME.replace("100 differ", "0 differ"),
            FRAME.replace("215 of", "0 of"),
            FRAME.replace("215 of", "577 of"),
            FRAME.replace("of 576", "of 256"),
            "E crash #0 on thread 7\n" + FRAME,
        ):
            with self.subTest(data=data):
                self.assertIsNone(inspect((HEADER + data).splitlines())["first_frame"])

    def test_wrong_or_concatenated_log(self):
        for data in (
            FRAME,
            HEADER.replace("917504", "327680"),
            HEADER * 2,
            HEADER + FRAME * 2,
        ):
            with self.assertRaises(ValueError):
                inspect(data.splitlines())

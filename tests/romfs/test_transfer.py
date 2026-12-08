"""LocalCard smoke test; no game or physical SD needed."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import sdftp
import o2n_card
from tools.host.o2n_romfs_image import build, verify


class Transfer(unittest.TestCase):
    def test_publish_and_refuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "src").mkdir()
            (p / "src/a").write_bytes(b"abc")
            (p / "sd").mkdir()
            build(p / "src", p / "packed", 917504)
            card = o2n_card.LocalCard(str(p / "sd"))
            sdftp.publish_romfs_image(card, p / "packed", "test", 917504)
            dest = p / "sd/switch/ounce2nx/games/test/updates/917504/romfs/.o2n-packed"
            verify(dest)
            self.assertFalse((dest.parent.parent / "romfs-packed-staging").exists())
            with self.assertRaises(o2n_card.CardError):
                sdftp.publish_romfs_image(card, p / "packed", "test", 917504)
            with self.assertRaises(o2n_card.CardError):
                sdftp.publish_romfs_image(card, p / "packed", "other", 0)


if __name__ == "__main__":
    unittest.main()

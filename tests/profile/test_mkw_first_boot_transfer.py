"""First-boot staging through LocalCard, with no original game files."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools" / "host")]
import mkw_first_boot as boot
import o2n_card
import o2n_romfs_image
import sdftp
from test_mkw_exefs_audit import nso, npdm
from test_mkw_identity import make_fixture


class FirstBootTransfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        profile, self.exefs = make_fixture(root)
        self.pk = root / "packed"
        self.nsp = root / "trial.nsp"
        self.nsp.write_bytes(b"experimental runtime package fixture")
        for name, bid in boot.identity.EXPECTED_MODULE_IDS.items():
            (self.exefs / name).write_bytes(nso(bid, compressed=True))
        (self.exefs / "main.npdm").write_bytes(npdm())
        (profile / "local.ini").write_text(f"exefs = {self.exefs}\nhandheld_clocks = memory_1600\n")
        version = profile / "versions" / str(boot.identity.VERSION) / "version.ini"
        with version.open("a") as f:
            f.write("memory = lazy_required\nlazy_heap_mib = 9728\nlazy_chunk_kib = 64\n")
        o2n_romfs_image.build(self.exefs.parent / "romfs", self.pk, boot.identity.VERSION)
        card_dir = root / "sd"
        card_dir.mkdir()
        self.card = o2n_card.LocalCard(str(card_dir))
        self.top = card_dir / "switch/ounce2nx"
        self.game = self.top / "games/mario-kart-world"
        self.update = self.game / "updates" / str(boot.identity.VERSION)
        self.installer = self.top / "install/trial.nsp"
        for mock in (patch.object(boot, "PROFILE", profile),
                     patch.object(sdftp, "nsp_of", return_value=(str(self.nsp), "trial"))):
            mock.start()
            self.addCleanup(mock.stop)

    def stage(self):
        sdftp.cmd_push_mkw_first_boot(self.card, [str(self.pk)])

    def test_transfer_and_retry_after_nsp_upload_failure(self):
        unrelated = self.game / "updates/917505"
        unrelated.mkdir(parents=True)
        settings = self.game / "settings.ini"
        settings.write_text("# existing settings\nboot_stop = selftest\nboot_stop = map\n"
                            "boot_stop = run # ignored by the runtime\nlog_level = trace\n"
                            "log_level = off ; ignored by the runtime\noverlay = on\n")
        put = self.card.put

        def interrupted_put(local, remote, **kwargs):
            if remote.endswith("/trial.nsp"):
                raise o2n_card.CardError("upload interrupted")
            return put(local, remote, **kwargs)

        with patch.object(self.card, "put", side_effect=interrupted_put):
            with self.assertRaisesRegex(o2n_card.CardError, "upload interrupted"):
                self.stage()
        self.assertFalse(self.installer.exists())
        self.assertFalse(unrelated.exists())
        self.assertTrue(unrelated.with_suffix(".off").is_dir())
        o2n_romfs_image.verify(self.update / "romfs/.o2n-packed")
        self.assertEqual(
            {p.name: p.read_bytes() for p in (self.update / "exefs").iterdir()},
            {p.name: p.read_bytes() for p in self.exefs.iterdir()},
        )
        self.assertIn("handheld_clocks = system", (self.game / "game.ini").read_text())
        self.assertEqual(settings.read_text(),
                         "# existing settings\nboot_stop = run\nlog_level = trace\n"
                         "log_level = off ; ignored by the runtime\noverlay = on\n")
        self.stage()
        self.assertEqual(self.installer.read_bytes(), self.nsp.read_bytes())

    def test_active_same_size_corruption_blocks_new_nsp(self):
        self.stage()
        self.assertEqual((self.game / "settings.ini").read_text(), "log_level = info\n")
        parked = self.update.with_suffix(".off")
        self.update.rename(parked)
        other = self.update.with_name("917505")
        other.mkdir()
        active_part = parked / "romfs/.o2n-packed/0"
        blob = active_part.read_bytes()
        corrupted = bytes([blob[0] ^ 1]) + blob[1:]
        active_part.write_bytes(corrupted)
        old_nsp = self.installer.read_bytes()
        self.nsp.write_bytes(b"replacement package fixture")
        with self.assertRaisesRegex(o2n_card.CardError, "active packed RomFS differs"):
            self.stage()
        self.assertEqual(active_part.read_bytes(), corrupted)
        self.assertEqual(self.installer.read_bytes(), old_nsp)
        self.assertTrue(other.is_dir())
        self.assertFalse(self.update.exists())

    def test_mesh_receipt_blocks_all_card_changes(self):
        self.update.mkdir(parents=True)
        other = self.update.with_name("917505")
        other.mkdir()
        receipt = self.game / "mesh-runtime.enable"
        receipt.write_bytes(b"local receipt fixture")
        with self.assertRaises(SystemExit):
            self.stage()
        self.assertEqual(receipt.read_bytes(), b"local receipt fixture")
        self.assertTrue(other.is_dir())
        self.assertEqual(list(self.update.iterdir()), [])
        self.assertFalse(self.installer.exists())

    def test_parked_exefs_extras_block_before_restoring_update(self):
        parked = self.update.with_suffix(".off") / "exefs"
        parked.mkdir(parents=True)
        (parked / "SubSdk2").touch()
        other = self.update.with_name("917505")
        other.mkdir()
        with self.assertRaises(SystemExit):
            self.stage()
        self.assertTrue(other.is_dir())
        self.assertFalse(self.update.exists())
        self.assertEqual(list(parked.parent.iterdir()), [parked])

    def test_preflight_rejects_local_damage_before_card_writes(self):
        (self.pk / "0").write_bytes(b"broken")
        with self.assertRaises(SystemExit):
            self.stage()
        self.assertFalse(self.top.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)

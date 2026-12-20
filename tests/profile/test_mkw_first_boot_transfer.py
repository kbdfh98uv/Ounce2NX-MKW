"""First-boot staging through LocalCard, with no original game files."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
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
from test_mkw_first_boot import pack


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
        digest = hashlib.sha256(boot.reference_ini(profile)).hexdigest()
        for mock in (patch.dict(boot.identity.REVIEWED, game_ini_sha256=digest),
                     patch.object(boot, "PROFILE", profile),
                     patch.object(sdftp, "nsp_of", return_value=(str(self.nsp), "trial"))):
            mock.start()
            self.addCleanup(mock.stop)

    def stage(self):
        sdftp.cmd_push_mkw_first_boot(self.card, [str(self.pk)])

    def bundle(self):
        directory = self.pk.parent / "bundle"
        directory.mkdir()
        (directory / "COMMIT").write_bytes(subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"]))
        (directory / "TOOLCHAIN").write_text("fixture")
        (directory / "UAM_ID").write_text(boot.compiler_report(None, 0)["latest_uam_id"])
        (directory / "game.ini").write_bytes(boot.reference_ini(boot.PROFILE))
        (directory / "o2n-game.nso").write_bytes(nso("11" * 32))
        (directory / "o2n-game.npdm").write_bytes(b"fixture")
        (directory / "SHA256SUMS").write_text("".join(
            f"{boot.file_digest(p)}  {p.name}\n" for p in sorted(directory.iterdir())))
        self.nsp.with_suffix(".nsp.json").write_text(json.dumps({
            "title_id": boot.identity._profile_values(boot.PROFILE)["title_id"][0],
            "runtime": boot.file_digest(directory / "o2n-game.nso"),
            "nsp_sha256": boot.file_digest(self.nsp),
        }))
        return directory

    def readback(self, directory, *extra):
        args = [str(self.pk), "--bundle", str(directory), *extra]
        with contextlib.ExitStack() as stack:
            for method in ("put", "put_bytes", "mkdirs", "send", "rename", "remove", "rmdir"):
                stack.enter_context(patch.object(self.card, method, side_effect=AssertionError(method)))
            out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            sdftp.cmd_check_mkw_first_boot(self.card, args)
            return out.getvalue()

    def test_same_version_wrong_source_and_same_size_drift(self):
        other = self.pk.parent / "unrelated"
        other.mkdir()
        (other / "unrelated.bin").write_bytes(b"different game")
        foreign = self.pk.parent / "foreign"
        o2n_romfs_image.build(other, foreign, boot.identity.VERSION)
        with self.assertRaises(SystemExit):
            sdftp.cmd_push_mkw_first_boot(self.card, [str(foreign)])
        self.assertFalse(self.top.exists())
        movie = self.exefs.parent / "romfs/Movie/StaffRoll_00.webm"
        movie.write_bytes(b"Fixture")
        with self.assertRaises(SystemExit):
            self.stage()
        self.assertFalse(self.top.exists())

    def test_verify_only_reads_active_files_and_detects_changes(self):
        bundle = self.bundle()
        self.stage()
        self.assertIn("Loader-only", self.readback(bundle))
        for path in [self.installer, self.game / "game.ini", self.game / "settings.ini",
                     self.update / "exefs/main.npdm", self.update / "exefs/sdk",
                     *(self.update / "romfs/.o2n-packed").iterdir()]:
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
                with self.assertRaises((SystemExit, o2n_card.CardError)):
                    self.readback(bundle)
                path.write_bytes(original)
        self.installer.unlink()
        with self.assertRaises(SystemExit):
            self.readback(bundle)
        self.assertFalse(self.installer.exists())

    def test_active_version_and_logging(self):
        bundle = self.bundle()
        self.stage()
        for name in ("0917504", "917505"):
            alt = self.game / "updates" / name
            (alt / "romfs").mkdir(parents=True)
            with self.assertRaises(SystemExit):
                self.readback(bundle)
            alt.rename(alt.with_suffix(".off"))
        settings = self.game / "settings.ini"
        settings.write_bytes(b"log_level = info\nboot_stop = map\n")
        with self.assertRaises(SystemExit):
            self.readback(bundle)
        settings.write_bytes(b"log_level = info\nvideo_capture = off\nvideo_capture = on\n")
        self.assertIn("96 MiB", self.readback(bundle))
        self.update.rename(self.update.with_suffix(".off"))
        with self.assertRaises(SystemExit):
            self.readback(bundle)
        self.assertFalse(self.update.exists())

    def test_ambiguous_settings_block_before_writes(self):
        self.game.mkdir(parents=True)
        settings = self.game / "settings.ini"
        for bad in (b"log_level = off\0x\n", b"#" * 639 + b"boot_stop = map\n"):
            settings.write_bytes(bad)
            with self.assertRaises(SystemExit):
                self.stage()
            self.assertEqual(settings.read_bytes(), bad)
            self.assertFalse(self.update.exists())
            self.assertFalse(self.installer.exists())

    def test_readback_graphics_inventory_and_compiler(self):
        bundle = self.bundle()
        path = self.pk.parent / "shaders.pack"
        pack(path, [(1, "vs"), (2, "ps")])
        second = path.with_name("shaders.1.pack")
        fix = path.with_name("shaders.fix.pack")
        table = path.with_name("shaders.sbuf")
        pack(second, [(3, "cs")])
        pack(fix, [(2, "ps")])
        table.write_bytes(b"O2NSBUF1" + bytes(8))
        with (boot.PROFILE / "local.ini").open("a") as f:
            f.write(f"shader_pack = {path}\n")
        inventory = path.with_suffix(".tsv")
        inventory.write_text("key\tstage\n0000000000000001\tvs\n0000000000000002\tps\n"
                             "0000000000000003\tcs\n")
        self.stage()
        args = (bundle, "--inventory", str(inventory))
        for compiler in (None, "obsolete", (bundle / "UAM_ID").read_text()):
            if compiler:
                path.with_name("shaders.uam.json").write_text(json.dumps({"uam_id": compiler}))
            if compiler == (bundle / "UAM_ID").read_text():
                self.assertIn("Covered 3 supplied", self.readback(*args))
            else:
                with self.assertRaises(SystemExit):
                    self.readback(*args)
        for local in (path, second, fix, table):
            remote = self.game / local.name
            remote.write_bytes(bytes(local.stat().st_size))
            with self.assertRaises(SystemExit):
                self.readback(*args)
            remote.write_bytes(local.read_bytes())
        (self.game / "shaders.2.pack").write_bytes(b"old")
        with self.assertRaises(SystemExit):
            self.readback(*args)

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

    def test_wrong_bundle_or_changed_profile_stops_before_card_writes(self):
        with self.assertRaises(SystemExit):
            sdftp.cmd_push_mkw_first_boot(self.card, [str(self.pk), "--bundle", str(self.pk)])
        self.assertFalse(self.top.exists())
        version = boot.PROFILE / "versions/917504/version.ini"
        version.write_text(version.read_text().replace("9728", "512"))
        with self.assertRaises(SystemExit):
            self.stage()
        self.assertFalse(self.top.exists())

    def test_preserve_old_storage_override_before_any_writes(self):
        local = self.pk.parent / "shaders.pack"
        pack(local, [(1, "vs")])
        with (boot.PROFILE / "local.ini").open("a") as f:
            f.write(f"shader_pack = {local}\n")
        self.game.mkdir(parents=True)
        old = self.game / "shaders.sbuf"
        old.write_bytes(b"previous correction table")
        with self.assertRaises(SystemExit):
            self.stage()
        with self.assertRaises(SystemExit):
            sdftp.cmd_push_pack(self.card, [str(boot.PROFILE)])
        self.assertEqual(list(self.game.iterdir()), [old])
        self.assertEqual(old.read_bytes(), b"previous correction table")
        self.assertFalse(self.installer.exists())

    def test_loader_mode_does_not_inherit_unverified_card_pack(self):
        self.game.mkdir(parents=True)
        for name in ("shaders.pack", "shaders.fix.pack"):
            old = self.game / name
            old.write_bytes(b"previous")
            with self.assertRaises(SystemExit):
                self.stage()
            self.assertEqual(old.read_bytes(), b"previous")
            self.assertEqual(list(self.game.iterdir()), [old])
            old.unlink()

    def test_backup_or_conflicting_save_owner_stops_before_staging(self):
        backup = self.game.with_name("backup")
        backup.mkdir(parents=True)
        title = sdftp.read_profile(str(boot.PROFILE))["title_id"]
        old = backup / "game.ini"
        old.write_text(f"title_id = 1\ntitle_id = {title}\ntitle_id = 2 # invalid\n")
        for command in (self.stage,
                        lambda: sdftp.cmd_push_nsp(self.card, [str(boot.PROFILE)]),
                        lambda: sdftp.cmd_push_ini(self.card, [str(boot.PROFILE)])):
            with self.assertRaises(SystemExit):
                command()
            self.assertFalse(self.installer.exists())
            self.assertFalse(self.game.exists())
        old.write_text(f"title_id = {title}\ntitle_id = 2\n")
        self.game.mkdir()
        active = self.game / "game.ini"
        active.write_text("title_id = 3\n")
        with self.assertRaises(SystemExit):
            self.stage()
        self.assertEqual(active.read_text(), "title_id = 3\n")
        self.assertFalse(self.installer.exists())
        active.write_text(f"title_id = {title:#x}\n")
        self.stage()
        self.assertTrue(self.installer.is_file())

    def configure_desktop(self):
        sys.path.insert(0, str(ROOT / "tools/engine"))
        import o2n_engine as engine
        import mkw_packed
        from unittest.mock import Mock
        self.engine = engine
        self.folder = "mario-kart-world"
        root = self.pk.parent
        self.work = root / "Work with spaces"
        (self.work / "extract").mkdir(parents=True)
        (self.work / "extract/shaders.tsv").write_text(
            "key\tstage\n0000000000000001\tvs\n0000000000000002\tps\n0000000000000003\tcs\n")
        self.active = self.update / "romfs/.o2n-packed"
        self.staging = self.update / "romfs-packed-staging"
        build = root / "build"
        build.mkdir()
        self.bundle().rename(build / "mkw-runtime")
        (build / "Ounce2NX.nro").write_bytes(b"app")
        path = root / "shaders.pack"
        pack(path, [(1, "vs"), (2, "ps"), (3, "cs")])
        path.with_name("shaders.uam.json").write_text(json.dumps(
            {"uam_id": boot.compiler_report(None, 0)["latest_uam_id"]}))
        with (boot.PROFILE / "local.ini").open("a") as f:
            f.write(f"shader_pack = {path}\n")
        # A small multipart fixture, using the same PC writer and card protocol.
        (self.exefs.parent / "romfs/Env").mkdir()
        (self.exefs.parent / "romfs/Env/X25_217.bkls.zs").write_bytes(bytes(4800))
        self.events = Mock()
        for m in (patch.object(o2n_romfs_image, "PART", 1024),
                  patch.object(engine, "profile_dir", return_value=str(boot.PROFILE)),
                  patch.object(engine, "nsp_path", return_value=str(self.nsp)),
                  patch.object(engine, "job_dir", return_value=str(self.work)),
                  patch.object(engine, "emit", self.events),
                  patch.object(engine, "REPO", str(root)), patch.object(engine, "OWN_REPO", str(root)),
                  patch.object(sdftp, "REPO", str(root)),
                  patch.dict(engine._MODULES, {"sdftp": sdftp}),
                  patch.object(sdftp, "push_romfs", side_effect=AssertionError("loose RomFS")),
                  patch.object(sdftp, "cmd_push_game", side_effect=AssertionError("unguarded push"))):
            m.start()
            self.addCleanup(m.stop)

    def desktop(self, action="changed"):
        return self.engine.cmd_push([self.folder, action], str(self.card.root))

    def test_desktop_packed_buttons_reuse_and_loose_data(self):
        self.configure_desktop()
        loose = self.update / "romfs/Env/stopped.part"
        loose.parent.mkdir(parents=True)
        loose.write_bytes(b"earlier attempt")
        self.engine.save_copied(self.folder, {"romfs": {
            "stamp": str(self.exefs.parent / "romfs"), "time": 42}}, None)
        state = self.engine.copy_state(self.engine.game_info(self.folder), self.folder)
        self.assertEqual(next(p["status"] for p in state if p["id"] == "romfs"), "changed")
        report = self.desktop()["packed_romfs"]
        self.assertFalse(report["reused"])
        self.assertEqual(report["parts"], 6)
        self.assertFalse(self.staging.exists())
        self.assertEqual(set(p.name for p in self.active.iterdir()),
                         {"0", "1", "2", "3", "4", "5", "manifest.json", "ready"})
        self.assertEqual(loose.read_bytes(), b"earlier attempt")
        self.assertFalse(loose.with_name("X25_217.bkls.zs").exists())
        o2n_romfs_image.verify(self.active, source=self.exefs.parent / "romfs")
        self.assertIn("handheld_clocks = system", (self.game / "game.ini").read_text())
        self.assertEqual(self.installer.read_bytes(), self.nsp.read_bytes())
        self.assertTrue(all(p["status"] == "copied" for p in
                            self.engine.copy_state(self.engine.game_info(self.folder), self.folder)))
        with patch.object(o2n_card.LocalCard, "send", side_effect=AssertionError("rewrote files")):
            for button in ("game", "romfs", "changed"):
                self.assertTrue(self.desktop(button)["packed_romfs"]["reused"])
        self.assertFalse(list(self.work.glob(".romfs-build-*")))

    def test_desktop_interrupted_stage_resumes(self):
        self.configure_desktop()
        send = o2n_card.LocalCard.send
        sent = []

        def record(card, local, base, size, part, progress):
            sent.append(part)
            if part.endswith("/2.part") and not self.staging.joinpath("2.part").exists():
                self.staging.joinpath("2.part").write_bytes(b"partial")
                raise PermissionError("write interrupted")
            return send(card, local, base, size, part, progress)

        with patch.object(o2n_card.LocalCard, "send", record):
            with self.assertRaisesRegex(self.engine.Failure, "write interrupted"):
                self.desktop()
            self.assertFalse(self.active.exists())
            self.assertFalse(self.installer.exists())
            self.assertFalse((self.staging / "ready").exists())
            self.assertNotIn("romfs", self.engine.read_copied(self.folder))
            self.assertFalse(list(self.work.glob(".romfs-build-*")))
            sent.clear()
            self.desktop()
            self.assertTrue(sent[0].endswith("/2.part"))
            self.assertFalse(self.staging.exists())
            o2n_romfs_image.verify(self.active, source=self.exefs.parent / "romfs")

    def test_desktop_source_changed_before_ready(self):
        self.configure_desktop()
        send = o2n_card.LocalCard.send

        def replace_source(card, local, base, size, part, progress):
            done = send(card, local, base, size, part, progress)
            if part.endswith("/5.part"):
                (self.exefs.parent / "romfs/Env/X25_217.bkls.zs").write_bytes(b"x" * 4800)
            return done

        with patch.object(o2n_card.LocalCard, "send", replace_source):
            with self.assertRaisesRegex(self.engine.Failure, "changed during transfer"):
                self.desktop()
        self.assertFalse(self.active.exists())
        self.assertFalse((self.staging / "ready").exists())
        self.assertFalse(self.installer.exists())
        self.desktop()
        o2n_romfs_image.verify(self.active, source=self.exefs.parent / "romfs")

    def test_desktop_relocated_pack_checks_reviewed_inventory(self):
        self.configure_desktop()
        (self.work / "extract/shaders.tsv").unlink()
        with self.assertRaisesRegex(self.engine.Failure, "selected pack differs"):
            self.desktop()
        self.assertFalse(self.top.exists())
        digest = boot.inventory_digest({"%016x" % k: s for k, s in [(3, "cs"), (1, "vs"), (2, "ps")]})
        with patch.object(boot, "REVIEWED_INVENTORY_SHA256", digest):
            self.assertEqual(self.desktop()["packed_romfs"]["parts"], 6)

    def test_desktop_refuses_link_in_stage(self):
        self.configure_desktop()
        self.staging.mkdir(parents=True)
        part = self.staging / "0.part"
        try:
            part.symlink_to(self.nsp)
        except OSError:
            self.skipTest("symlink creation unavailable")
        before = self.nsp.read_bytes()
        with self.assertRaisesRegex(self.engine.Failure, "Unsafe file"):
            self.desktop()
        self.assertEqual(self.nsp.read_bytes(), before)
        self.assertFalse(self.active.exists())

    def test_desktop_refuses_modified_active_image(self):
        self.configure_desktop()
        self.desktop()
        self.installer.unlink()
        data = self.active / "1"
        data.write_bytes(b"x" * data.stat().st_size)
        with self.assertRaisesRegex(self.engine.Failure, "SHA-256"):
            self.desktop()
        self.assertEqual(data.read_bytes()[0], ord("x"))
        self.assertNotIn("romfs", self.engine.read_copied(self.folder))
        self.assertFalse(self.installer.exists())

    def test_desktop_readback_after_rename_and_no_false_success(self):
        self.configure_desktop()
        rename = o2n_card.LocalCard.rename

        def damage(card, src, dst):
            rename(card, src, dst)
            if dst.endswith("/.o2n-packed"):
                (self.active / "ready").unlink()

        with patch.object(o2n_card.LocalCard, "rename", damage):
            with self.assertRaisesRegex(self.engine.Failure, "metadata mismatch"):
                self.desktop()
        self.assertFalse(self.installer.exists())
        self.assertNotIn("romfs", self.engine.read_copied(self.folder))

    def test_desktop_preflight_and_capacity_stop_before_card_changes(self):
        self.configure_desktop()
        receipt = self.nsp.with_suffix(".nsp.json")
        original = receipt.read_bytes()
        receipt.write_text("{}")
        with self.assertRaisesRegex(self.engine.Failure, "installer receipt"):
            self.desktop()
        self.assertFalse(self.top.exists())
        receipt.write_bytes(original)
        import shutil
        from types import SimpleNamespace
        usage = shutil.disk_usage
        # Windows TEMP may use an 8.3 alias. Match the queried directory
        # itself, even when the engine has expanded the path to its long name.
        for target, message in ((self.work, "PC work folder needs"), (self.card.root, "SD card needs")):
            with self.subTest(target=message), patch.object(
                    shutil, "disk_usage", side_effect=lambda p: SimpleNamespace(free=0)
                    if Path(p).samefile(target) else usage(p)):
                with self.assertRaisesRegex(self.engine.Failure, message):
                    self.desktop()
                self.assertFalse(self.top.exists())
        self.staging.mkdir(parents=True)
        (self.staging / "keep").write_bytes(b"unrelated")
        with self.assertRaisesRegex(self.engine.Failure, "Unexpected files"):
            self.desktop()
        self.assertEqual(list(self.staging.iterdir()), [self.staging / "keep"])
        self.assertFalse(self.active.exists())

    def test_pack_rechecks_bytes_between_sampled_ranges(self):
        local = self.pk.parent / "shaders.pack"
        pack(local, [(1, "vs")])
        data = bytearray(local.read_bytes()) + bytes(10 * 1024 * 1024)
        struct.pack_into("<I", data, 28, len(data) - 32)
        struct.pack_into("<I", data, 40 + 12, len(data) - 40 - 256)
        local.write_bytes(data)
        self.game.mkdir(parents=True)
        dest = self.game / "shaders.pack"
        data[1100000] ^= 1
        dest.write_bytes(data)
        remote = "/switch/ounce2nx/games/mario-kart-world/shaders.pack"
        self.assertTrue(self.card.same(str(local), 0, len(data), remote, full=False))
        self.assertFalse(self.card.same(str(local), 0, len(data), remote, full=True))
        sdftp.push_pack(self.card, {"folder": "mario-kart-world", "shader_pack": str(local)})
        self.assertTrue(self.card.same(str(local), 0, len(data), remote, full=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Synthetic data only. No installed games, Steam, fonts or network needed."""

import io
import json
import plistlib
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import civ5
import manage as m
import steam


class PatchTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = base = Path(td.name).resolve()
        self.steam = base / "Steam"
        self.apps = apps = self.steam / "steamapps"
        self.game = game = apps / "common/Civ5/Civilization V.app"
        self.assets = assets = game / m.ASSETS
        self.en = assets / steam.BASE / "EN_US"
        self.en.mkdir(parents=True)
        (self.en / "sample.xml").write_text("<example/>")
        self.info = game / "Contents/Info.plist"
        self.info.write_bytes(
            plistlib.dumps(
                {
                    "CFBundleIdentifier": "com.aspyr.civ5xp.steam",
                    "CFBundleShortVersionString": "1.4.2",
                }
            )
        )
        self.acf = apps / steam.MANIFEST
        self.acf.write_text(
            '"appid" "8930"\n"installdir" "Civ5"\n"buildid" "26577625"\n"StateFlags" "4"'
        )
        self.font = "UI/Fonts/Example.xml"
        (assets / self.font).parent.mkdir(parents=True)
        (assets / self.font).write_bytes(b"original")
        self.source = base / "content/depot_235586/Assets" / steam.BASE / steam.LANG
        self.source.mkdir(parents=True)
        (self.source / "sample.xml").write_bytes(b"<text/>")
        self.sources = [base / "content"]
        group = {
            "depot": 235586,
            "en": steam.group_hash(self.en),
            "zh": steam.group_hash(self.source, True),
        }
        fonts = {self.font: m.digest(b"original")}
        for p in [
            patch.dict(steam.GROUPS, {steam.BASE: group}, clear=True),
            patch.dict(steam.BASELINE, original_fonts=fonts),
        ]:
            p.start()
            self.addCleanup(p.stop)
        self.profile = profile = base / "user"
        (profile / "Saves").mkdir(parents=True)
        (profile / "Saves/fixture").write_bytes(b"untouched")
        (profile / "cache").mkdir()
        (profile / "cache/Localization-Merged.db").write_bytes(b"original")
        (profile / "cache/Other.db").write_bytes(b"other")
        self.ini = b"Language = en_US\r\nAudioLanguage = en_US\r\n"
        (profile / "config.ini").write_bytes(self.ini)
        self.store = base / "store"
        self.store.mkdir()
        self.new = steam.BASE + "/ZH_Hant_HK/sample.xml"
        files = {self.font: b"font", self.new: b"translation"}
        self.payload = base / "data.zip"
        with zipfile.ZipFile(self.payload, "x") as z:
            manifest = {
                "version": m.VERSION,
                "groups": {steam.BASE: {}},
                "original_fonts": fonts,
                "files": {n: m.digest(d) for n, d in files.items()},
            }
            z.writestr("manifest.json", json.dumps(manifest))
            for n, data in files.items():
                z.writestr(n, data)
        self.mgr = m.Manager(game, profile, self.store, self.payload, m.fingerprint(self.payload))
        self.manifest = self.mgr.load()
        self.before = self.snapshot()
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def snapshot(self):
        return {
            p: p.read_bytes()
            for root in (self.game, self.profile)
            for p in root.rglob("*")
            if p.is_file()
        }

    def test_restore(self):
        self.mgr.install(self.manifest)
        self.assertTrue(civ5.summary(self.mgr))
        self.assertFalse((self.mgr.cache / "Localization-Merged.db").exists())
        record = self.mgr.active.read_bytes()
        self.mgr.install(self.manifest)
        self.assertEqual(record, self.mgr.active.read_bytes())
        (self.mgr.cache / "Localization-Merged.db").write_bytes(b"rebuilt")
        self.mgr.restore()
        self.mgr.restore()
        self.assertEqual(self.snapshot(), self.before)
        self.assertFalse(self.mgr.active.exists())

    def test_keep_later_settings(self):
        self.mgr.install(self.manifest)
        extra = b"NewSetting = 42\r\n"
        self.mgr.config.write_bytes(self.mgr.config.read_bytes() + extra)
        self.mgr.restore()
        self.assertEqual(self.mgr.config.read_bytes(), self.ini + extra)

    def test_interrupt(self):
        with (
            patch.object(self.mgr, "status", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.mgr.install(self.manifest)
        self.assertEqual(self.snapshot(), self.before)
        self.assertFalse(self.mgr.active.exists())

    def test_detect_foreign_patch(self):
        p = self.assets / self.new
        p.parent.mkdir(parents=True)
        p.write_bytes(b"other")
        with self.assertRaises(RuntimeError):
            self.mgr.install(self.manifest)
        self.assertFalse(self.mgr.active.exists())
        self.assertEqual(p.read_bytes(), b"other")

    def test_protect_changes(self):
        self.mgr.install(self.manifest)
        (self.assets / self.new).write_bytes(b"modified")
        installed = self.snapshot()
        with self.assertRaises(RuntimeError):
            self.mgr.restore()
        self.assertEqual(installed, self.snapshot())

    def test_bad_backup(self):
        self.mgr.install(self.manifest)
        (self.store / self.mgr.state()["backup"] / "original" / self.font).write_bytes(b"changed")
        installed = self.snapshot()
        with self.assertRaises(RuntimeError):
            self.mgr.restore()
        self.assertEqual(installed, self.snapshot())

    def test_symlink(self):
        (self.assets / self.new).parent.symlink_to(self.profile / "Saves")
        with self.assertRaises(RuntimeError):
            self.mgr.install(self.manifest)
        self.assertEqual(self.snapshot(), self.before)

    def test_corrupt_payload(self):
        self.payload.write_bytes(b"bad")
        with self.assertRaises(RuntimeError):
            self.mgr.load()

    def test_language_format(self):
        for bad in (self.ini * 2, b"AudioLanguage = en_US"):
            with self.assertRaises(RuntimeError):
                m.language(bad, m.ZH)
        self.assertEqual(
            m.language(self.ini, m.ZH), b"Language = zh_Hant_HK\r\nAudioLanguage = en_US\r\n"
        )

    def test_running_guard(self):
        with patch.object(m.subprocess, "run") as p:
            p.return_value.returncode = 0
            with self.assertRaises(RuntimeError):
                m.verify_stopped()

    def test_external_library(self):
        self.assertEqual(steam.find_game(self.steam), self.game)
        other = self.base / "external drive"
        other.mkdir()
        self.apps.rename(other / "steamapps")
        self.apps.mkdir()
        (self.apps / "libraryfolders.vdf").write_text(f'"path"\t"{other}"\n')
        self.assertEqual(
            steam.find_game(self.steam), other / "steamapps" / self.game.relative_to(self.apps)
        )

    def test_wrong_build(self):
        self.acf.write_text(self.acf.read_text().replace("26577625", "10000"))
        with self.assertRaises(RuntimeError):
            steam.discover(self.game)

    def test_text_mismatch(self):
        (self.en / "sample.xml").write_bytes(b"changed")
        with self.assertRaises(RuntimeError):
            steam.discover(self.game)

    def test_base_only(self):
        groups = steam.discover(self.game)
        self.assertEqual(list(groups), [steam.BASE])
        self.assertEqual(steam.sources(groups, []), ({}, [235586]))
        self.assertEqual(steam.sources(groups, self.sources), ({steam.BASE: self.source}, []))
        with patch.object(steam, "download") as dl:
            steam.acquire(groups, self.sources, [])
            dl.assert_not_called()

    def test_partial_depot(self):
        groups = steam.discover(self.game)
        (self.source / "sample.xml").write_bytes(b"partial")
        with patch.object(steam, "download") as dl:
            with self.assertRaises(RuntimeError):
                steam.acquire(groups, self.sources, [235586])
            dl.assert_called_once_with(235586)
        self.assertEqual(self.snapshot(), self.before)

    def test_depot_selection(self):
        labels = ["DLC/Expansion/Gameplay/XML/Text", "DLC/Expansion/DLC/DLC_01/Gameplay/XML/Text"]
        extra = {rel: {"depot": 16870} for rel in labels}
        with patch.dict(steam.GROUPS, extra):
            self.assertEqual(steam.sources([steam.BASE, *labels], [])[1], [16870, 235586])

    def test_steam_messages(self):
        self.assertTrue(steam.response(b'Depot download complete "/example/depot_235586"', 235586))
        self.assertFalse(
            steam.response(b'Depot download complete "/example/depot_2355860"', 235586)
        )
        self.assertFalse(steam.response(b"Downloading depot 235586", 235586))
        with self.assertRaises(RuntimeError):
            steam.response(b"Depot download failed: missing license", 235586)
        with self.assertRaises(RuntimeError):
            steam.download(0)

    def test_steam_request(self):
        cli = self.base / "steam_osx"
        cli.touch()
        log = self.base / "logs/console_log.txt"
        log.parent.mkdir()
        log.write_bytes(b"Depot download failed\n")

        def process(args, **kwargs):
            if args[0] == str(cli):
                self.assertEqual(args[1:], ["-console", "+download_depot", "8930", "235586"])
                with log.open("ab") as f:
                    f.write(b'Depot download complete "/example/depot_235586"\n')
            return m.subprocess.CompletedProcess(args, 0)

        with (
            patch.object(steam, "CLIENT", self.base),
            patch.object(steam, "STEAM", self.base),
            patch.object(steam.subprocess, "run", side_effect=process),
            patch.object(steam.time, "sleep", side_effect=AssertionError("应收到完成消息")),
        ):
            steam.download(235586)

    def test_decline(self):
        with (
            patch.object(steam, "content_roots", return_value=self.sources),
            patch.object(m, "verify_stopped"),
            patch.object(civ5, "dependencies") as deps,
            patch("builtins.input", return_value=""),
        ):
            with self.assertRaises(SystemExit):
                civ5.produce(self.mgr, self.base, True)
            deps.assert_not_called()
        self.assertEqual(self.snapshot(), self.before)
        self.assertFalse(self.mgr.active.exists())


if __name__ == "__main__":
    unittest.main()

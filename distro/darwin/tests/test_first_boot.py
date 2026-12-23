#!/usr/bin/env python3
"""Regression tests for CitronOS first-login preference seeding."""

from __future__ import annotations

import importlib.util
import plistlib
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "configure-first-boot.py"
SPEC = importlib.util.spec_from_file_location("citronos_first_boot", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load helper: {SCRIPT}")
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)


class FirstBootDefaults(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.users = self.root / "var/db/dslocal/nodes/Default/users"
        self.users.mkdir(parents=True)
        self.desktop_pictures = self.root / "System/Library/Desktop Pictures"
        self.desktop_pictures.mkdir(parents=True)
        (self.desktop_pictures / "Club Soda.jpg").write_bytes(b"wallpaper-fixture")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def add_user(
        self,
        name: str = "citron",
        uid: int = 501,
        gid: int = 20,
        home: str = "/Users/citron",
    ) -> Path:
        record = {"uid": [str(uid)], "gid": [str(gid)], "home": [home]}
        with (self.users / f"{name}.plist").open("wb") as stream:
            plistlib.dump(record, stream)
        home_path = self.root / home.lstrip("/")
        home_path.mkdir(parents=True, exist_ok=True)
        return home_path

    def read_preferences(self, home: Path, domain: str) -> dict:
        path = home / "Library/Preferences" / f"{domain}.plist"
        with path.open("rb") as stream:
            return plistlib.load(stream)

    def test_seeds_wallpaper_and_citron_accent(self) -> None:
        home = self.add_user()
        result = helper.configure_root(self.root)

        self.assertEqual(result["accounts_configured"], 1)
        self.assertEqual(result["preference_files_changed"], 2)
        self.assertEqual(
            self.read_preferences(home, "org.puredarwin.Dock"),
            {"DesktopPicture": "Club Soda", "DesktopPictureMode": "fill"},
        )
        self.assertEqual(
            self.read_preferences(home, ".GlobalPreferences"),
            {"AppleAccentColor": 3, "PDThemeAccentColor": "0.50 0.84 0.22 1"},
        )

    def test_existing_user_choices_are_never_overwritten(self) -> None:
        home = self.add_user()
        prefs = home / "Library/Preferences"
        prefs.mkdir(parents=True)
        with (prefs / "org.puredarwin.Dock.plist").open("wb") as stream:
            plistlib.dump({"DesktopPicture": "Lagoon", "DesktopPictureMode": "fit"}, stream)
        with (prefs / ".GlobalPreferences.plist").open("wb") as stream:
            plistlib.dump({"AppleAccentColor": 4, "PDThemeAccentColor": "0.1 0.2 0.8 1"}, stream)

        result = helper.configure_root(self.root)

        self.assertEqual(result["preference_files_changed"], 0)
        self.assertEqual(self.read_preferences(home, "org.puredarwin.Dock")["DesktopPicture"], "Lagoon")
        self.assertEqual(self.read_preferences(home, ".GlobalPreferences")["AppleAccentColor"], 4)

    def test_only_regular_user_accounts_are_seeded(self) -> None:
        self.add_user(name="root", uid=0, home="/var/root")
        self.add_user(name="service", uid=100, home="/var/empty")
        self.add_user()
        result = helper.configure_root(self.root)
        self.assertEqual(result["accounts_configured"], 1)

    def test_rejects_home_path_that_escapes_image(self) -> None:
        self.add_user()
        record = {"uid": ["501"], "gid": ["20"], "home": ["/../../outside"]}
        with (self.users / "citron.plist").open("wb") as stream:
            plistlib.dump(record, stream)
        with self.assertRaises(ValueError):
            helper.configure_root(self.root)

    def test_refuses_malformed_existing_preferences_without_replacing_them(self) -> None:
        home = self.add_user()
        prefs = home / "Library/Preferences"
        prefs.mkdir(parents=True)
        original = prefs / "org.puredarwin.Dock.plist"
        original.write_text("not a plist", encoding="utf-8")
        with self.assertRaises(Exception):
            helper.configure_root(self.root)
        self.assertEqual(original.read_text(encoding="utf-8"), "not a plist")

    def test_fails_when_no_existing_user_home_exists(self) -> None:
        with (self.users / "missing.plist").open("wb") as stream:
            plistlib.dump({"uid": ["501"], "gid": ["20"], "home": ["/Users/missing"]}, stream)
        with self.assertRaises(RuntimeError):
            helper.configure_root(self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)

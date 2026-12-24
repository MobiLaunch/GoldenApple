#!/usr/bin/env python3
"""Verify native image state records the complete installed desktop payload."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "distro/darwin/record-installed-state.py"
MENU_EXEC = "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar"

REQUIRED = (
    "Library/Themes/Default.theme/Info.plist",
    "System/Library/Desktop Pictures/Club Soda.jpg",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak@2x.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak-large.png",
    "usr/local/libexec/citronos-darwin-update.py",
    "usr/local/bin/citronos-update",
)
NATIVE = (
    "Applications/Settings.app/Contents/MacOS/Settings",
    "Applications/.PDSettings.app/Contents/MacOS/pdsettings",
    "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system",
    "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
    "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center@2x.png",
    MENU_EXEC,
)


class InstalledStateTests(unittest.TestCase):
    def make_root(self, root, include_menubar=True):
        paths = REQUIRED + NATIVE[:-1] + ((MENU_EXEC,) if include_menubar else ())
        for relative in paths:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test-payload")

    def run_recorder(self, root):
        subprocess.run([
            sys.executable, "-I", str(SCRIPT), "--root", str(root),
            "--version", "4.0", "--commit", "a" * 40,
            "--branch", "darwin/citronos",
        ], check=True, capture_output=True, text=True)

    def test_menu_bar_binary_is_recorded_and_marks_native_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_root(root)
            self.run_recorder(root)
            state = json.loads((root / "Library/Application Support/CitronOS/UpdateState.json").read_text())
            self.assertIn(MENU_EXEC, state["files"])
            self.assertEqual(state["tag"], "darwin-native-" + "a" * 12)

    def test_missing_menu_bar_binary_keeps_compatibility_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_root(root, include_menubar=False)
            self.run_recorder(root)
            state = json.loads((root / "Library/Application Support/CitronOS/UpdateState.json").read_text())
            self.assertNotIn(MENU_EXEC, state["files"])
            self.assertEqual(state["tag"], "darwin-edge-" + "a" * 12)


if __name__ == "__main__":
    unittest.main()

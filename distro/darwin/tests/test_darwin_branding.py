#!/usr/bin/env python3
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets/citronos-menu-mark.svg"
INSTALL = ROOT / "install-branding.sh"
RECORD = ROOT / "record-installed-state.py"
MENU = Path("System/Library/CoreServices/MenuBar.app/Contents/Resources")
REQUIRED = [
    "Library/Themes/Default.theme/Info.plist",
    "System/Library/Desktop Pictures/Club Soda.jpg",
    *(str(MENU / name) for name in ("beak.png", "beak@2x.png", "beak-large.png")),
    "usr/local/libexec/citronos-darwin-update.py",
    "usr/local/bin/citronos-update",
]
NATIVE = [
    "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar",
    "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
    "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center@2x.png",
    "Applications/Settings.app/Contents/MacOS/Settings",
    "Applications/.PDSettings.app/Contents/MacOS/pdsettings",
    "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system",
]
COMMIT = "a" * 40

class DarwinBrandingTests(unittest.TestCase):
    def test_mark_is_valid_vector_with_light_appearance_ink(self):
        root = ET.parse(BRAND).getroot()
        self.assertEqual(root.attrib.get("viewBox"), "0 0 24 24")
        paths = [node for node in root if node.tag.endswith("path")]
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(node.attrib.get("fill") == "#80d63a" for node in paths))

    def test_installer_replaces_all_three_native_menu_bar_marks(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "image"
            resources = root / MENU
            resources.mkdir(parents=True)
            for name in ("beak.png", "beak@2x.png", "beak-large.png"):
                (resources / name).write_bytes(b"upstream")
            bin_dir = base / "bin"
            bin_dir.mkdir()
            converter = bin_dir / "rsvg-convert"
            converter.write_text(
                "#!/usr/bin/env python3\n"
                "import pathlib,sys\n"
                "out=pathlib.Path(sys.argv[sys.argv.index('-o')+1])\n"
                "out.write_bytes(('rendered:'+ ' '.join(sys.argv[1:-2])).encode())\n",
                encoding="utf-8",
            )
            converter.chmod(0o755)
            env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
            result = subprocess.run(
                ["bash", str(INSTALL), "--root", str(root), "--mark", str(BRAND)],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            for name in ("beak.png", "beak@2x.png", "beak-large.png"):
                self.assertTrue((resources / name).read_bytes().startswith(b"rendered:"))

    def test_installer_refuses_missing_upstream_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resources = root / MENU
            resources.mkdir(parents=True)
            result = subprocess.run(
                ["bash", str(INSTALL), "--root", str(root), "--mark", str(BRAND)],
                text=True, capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Expected upstream MenuBar resource", result.stderr)

    def make_image_root(self, root: Path, native: bool):
        for relative in REQUIRED:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("managed:" + relative).encode())
        (root / "Library/Application Support/CitronOS").mkdir(parents=True, exist_ok=True)
        if native:
            for relative in NATIVE:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(("native:" + relative).encode())

    def run_record(self, root: Path):
        return subprocess.run(
            [sys.executable, str(RECORD), "--root", str(root), "--version", "4.0",
             "--commit", COMMIT, "--branch", "darwin/citronos"],
            text=True, capture_output=True,
        )

    def test_records_exact_hashes_and_native_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_image_root(root, native=True)
            result = self.run_record(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            state_path = root / "Library/Application Support/CitronOS/UpdateState.json"
            state = json.loads(state_path.read_text())
            self.assertEqual(state["tag"], "darwin-native-" + COMMIT[:12])
            for relative in REQUIRED + NATIVE:
                expected = hashlib.sha256((root / relative).read_bytes()).hexdigest()
                self.assertEqual(state["files"][relative], expected)
            self.assertEqual(state["commit"], COMMIT)

    def test_records_edge_tag_when_native_settings_are_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_image_root(root, native=False)
            result = self.run_record(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((root / "Library/Application Support/CitronOS/UpdateState.json").read_text())
            self.assertEqual(state["tag"], "darwin-edge-" + COMMIT[:12])

    def test_refuses_symlinked_managed_file(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            self.make_image_root(root, native=False)
            target = root / str(MENU / "beak.png")
            target.unlink()
            external = Path(outside) / "external.png"
            external.write_bytes(b"outside")
            target.symlink_to(external)
            result = self.run_record(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Refusing symlink", result.stderr)

if __name__ == "__main__":
    unittest.main()

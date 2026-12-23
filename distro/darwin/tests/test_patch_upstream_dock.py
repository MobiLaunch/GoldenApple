#!/usr/bin/env python3
from __future__ import annotations
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "patch-upstream-dock.py"
EXPECTED = "111aea1a549e8a7df05f2bad6e38790393281016"
spec = importlib.util.spec_from_file_location("patch_upstream_dock", PATCHER)
patcher = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = patcher
spec.loader.exec_module(patcher)

class DockPatcherTests(unittest.TestCase):
    def test_patches_only_the_pinned_dock_anchors_and_copies_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            dock = root / "src/Userspace/Dock"
            resources = dock / "Resources"
            strings_dir = dock / "en.lproj"
            resources.mkdir(parents=True)
            strings_dir.mkdir()
            nix_dir = root / "nix/pkgs/apps"
            nix_dir.mkdir(parents=True)
            (nix_dir / "dock.nix").write_text("    for f in main.m; do\n", encoding="utf-8")
            main = dock / "main.m"
            main.write_text(
                '#import "PDDesktopPicture.h"\n'
                '        @[ NSLocalizedString(@"Files", @""), @"files", @"/System/Library/CoreServices/Finder.app" ],\n'
                '            if ([item->path length] > 0)\n'
                '                item->executable = [[[[NSBundle bundleWithPath:item->path] executablePath] lastPathComponent] retain];\n'
                '    if (item->trash) {\n'
                '        [self openTrash:nil];\n'
                '        return;\n'
                '    }\n'
                '    if (!installed)\n'
                '        return nil;\n'
                '                               @"/Applications/Image Viewer.app", @"/Applications/Utilities/Screenshot.app", @"/Applications/Utilities/Disks.app" ])'
                '@interface DockController : NSObject <DockBarDelegate> {\n'
                '    int _prefsToken;\n}\n- (void)reopenProcess:(pid_t)pid;\n@end'
                '@implementation DockController\n'
                '- (void)showItemInFinder:(NSMenuItem *)sender\n{\n',
                encoding="utf-8",
            )
            strings = strings_dir / "Localizable.strings"
            strings.write_text('"Files" = "Files";\n', encoding="utf-8")
            icon = root / "citronos-applications.svg"
            icon.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
            argv = ["patch-upstream-dock.py", "--source", str(root), "--icon", str(icon)]
            with patch.object(sys, "argv", argv), patch.object(
                patcher.subprocess, "check_output", return_value=EXPECTED + "\n"
            ), patch.object(patcher.subprocess, "run") as git_add:
                self.assertEqual(patcher.main(), 0)
            git_add.assert_called_once_with(
                ["git", "-C", str(root), "add", "-N", "--",
                 "src/Userspace/Dock/CitronGlass.h",
                 "src/Userspace/Dock/CitronGlass.m",
                 "src/Userspace/Dock/Resources/applications.svg"],
                check=True,
            )
            updated = main.read_text(encoding="utf-8")
            self.assertIn('NSLocalizedString(@"Launchpad", @""), @"applications", @"/Applications"', updated)
            self.assertIn('@"CitronApplications" retain', updated)
            self.assertIn('[self toggleLaunchpad];', updated)
            self.assertIn('menuItem(menu, NSLocalizedString(@"Open", @""), @selector(openItem:)', updated)
            self.assertIn("CitronLaunchpadGrid", updated)
            self.assertIn("Search apps", updated)
            self.assertIn("launchApplicationAtPath:", updated)
            self.assertIn("showApplicationsInFinder:", updated)
            self.assertIn("CitronLaunchpadDelegate", updated)
            self.assertIn('@"/Applications" ])', updated)
            self.assertIn('"Launchpad" = "Launchpad";', strings.read_text(encoding="utf-8"))
            self.assertEqual((resources / "applications.svg").read_text(), icon.read_text())
            self.assertTrue((dock / "CitronGlass.h").is_file())
            self.assertTrue((dock / "CitronGlass.m").is_file())
            self.assertIn("for f in main.m CitronGlass.m; do", (nix_dir / "dock.nix").read_text())
            self.assertIn("@interface CitronLaunchpadContent : CitronGlassView", updated)
            self.assertIn("[self setMaterial:CitronGlassMaterialClear]", updated)
            glass_header = (dock / "CitronGlass.h").read_text(encoding="utf-8")
            glass_impl = (dock / "CitronGlass.m").read_text(encoding="utf-8")
            self.assertIn("@interface CitronGlassButton : NSButton", glass_header)
            self.assertIn("CitronGlassDrawSurface", glass_impl)
            self.assertIn("[self setFocusRingType:NSFocusRingTypeExterior]", glass_impl)
            self.assertIn("CitronGlassButton *_closeButton", updated)
            self.assertIn("[_closeButton setAction:@selector(closeLaunchpad)]", updated)
            self.assertIn("[_closeButton setGlassMaterial:CitronGlassMaterialTinted]", updated)

    def test_refuses_an_unexpected_upstream_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dock = root / "src/Userspace/Dock"
            (dock / "Resources").mkdir(parents=True)
            (dock / "en.lproj").mkdir()
            (dock / "main.m").write_text("", encoding="utf-8")
            (dock / "en.lproj/Localizable.strings").write_text("", encoding="utf-8")
            icon = root / "mark.svg"
            icon.write_text("<svg/>", encoding="utf-8")
            argv = ["patch-upstream-dock.py", "--source", str(root), "--icon", str(icon)]
            with patch.object(sys, "argv", argv), patch.object(
                patcher.subprocess, "check_output", return_value="0" * 40 + "\n"
            ):
                with self.assertRaises(SystemExit):
                    patcher.main()

if __name__ == "__main__":
    unittest.main()

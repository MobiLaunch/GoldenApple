#!/usr/bin/env python3
"""Regression contract for CitronOS MenuBar Liquid Glass integration."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]


class MenuBarGlassPatchTests(unittest.TestCase):
    def test_patcher_stages_and_compiles_shared_renderer(self):
        patcher = (ROOT / "distro/darwin/patch-upstream-menubar.py").read_text()
        self.assertIn('shutil.copyfile(glass_root / "CitronGlass.h", menubar / "CitronGlass.h")', patcher)
        self.assertIn('shutil.copyfile(glass_root / "CitronGlass.m", menubar / "CitronGlass.m")', patcher)
        self.assertIn('"src/Userspace/MenuBar/CitronGlass.m"', patcher)
        self.assertIn('"src/Userspace/MenuBar/Resources/control-center.svg"', patcher)
        self.assertIn('MenuBarView.m CitronGlass.m ControlCenter.m AboutPanel.m', patcher)

    def test_wifi_sound_calendar_and_lookout_use_shared_material(self):
        patcher = (ROOT / "distro/darwin/patch-upstream-menubar.py").read_text()
        self.assertIn('for filename, colour_fn in (', patcher)
        self.assertIn('CitronGlassMaterialRegular, 14.0, nil, NO', patcher)
        self.assertIn('CitronGlassMaterialRegular, LookoutRadius, nil, NO', patcher)
        self.assertIn('expected exactly one patch anchor', patcher)

    def test_control_center_is_staged_and_compiled(self):
        patcher = (ROOT / "distro/darwin/patch-upstream-menubar.py").read_text()
        self.assertIn('shutil.copyfile(glass_root / "ControlCenter.h", menubar / "ControlCenter.h")', patcher)
        self.assertIn('shutil.copyfile(glass_root / "ControlCenter.m", menubar / "ControlCenter.m")', patcher)
        self.assertIn('"ControlCenter.m"', patcher)
        self.assertIn('"control-center"', patcher)
        self.assertIn("ControlCenterChangedNotification", patcher)
        self.assertIn("toggleAtX:", patcher)

    def test_control_center_uses_native_wifi_and_coreaudio_only(self):
        source = (ROOT / "distro/darwin/native/ControlCenter.m").read_text()
        self.assertIn("[PDWiFi shared]", source)
        self.assertIn("setPower:", source)
        self.assertIn("AudioObjectSetPropertyData", source)
        self.assertIn("CitronGlassDrawSurface", source)
        self.assertNotIn("wifiutil", source)
        self.assertNotIn("NSTask", source)

    def test_renderer_is_the_same_shared_appkit_implementation(self):
        header = (ROOT / "distro/darwin/native/CitronGlass.h").read_text()
        renderer = (ROOT / "distro/darwin/native/CitronGlass.m").read_text()
        self.assertIn('FOUNDATION_EXPORT void CitronGlassDrawSurface', header)
        self.assertIn('void CitronGlassDrawSurface(', renderer)



    def test_patcher_applies_cleanly_to_the_pinned_upstream_layout(self):
        import importlib.util
        import tempfile
        from unittest.mock import patch

        patcher_path = ROOT / "distro/darwin/patch-upstream-menubar.py"
        spec = importlib.util.spec_from_file_location("citronos_menubar_patcher_test", patcher_path)
        self.assertIsNotNone(spec)
        patcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(patcher)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            menubar = root / "src/Userspace/MenuBar"
            resources = menubar / "Resources"
            resources.mkdir(parents=True)
            nix_file = root / "nix/pkgs/apps/menubar.nix"
            nix_file.parent.mkdir(parents=True)

            (nix_file).write_text(
                "for f in main.m MenuBarView.m AboutPanel.m WiFiMenu.m SoundMenu.m BatteryMenu.m CalendarMenu.m pdwifi.c PDWiFiUI.m; do\n"
                "for name in beak wifi volume search; do\n",
                encoding="utf-8",
            )

            common = (
                '#import "MenuBarView.h"\n'
                '    [(dark() ? c(44, 44, 46, 0.96) : c(250, 247, 245, 0.97)) setFill];\n'
                '    [frame fill];\n'
                '    [(dark() ? c(255, 255, 255, 0.12) : c(0, 0, 0, 0.12)) setStroke];\n'
                '    [frame stroke];\n'
            )
            (menubar / "WiFiMenu.m").write_text(common, encoding="utf-8")
            (menubar / "SoundMenu.m").write_text(common, encoding="utf-8")
            calendar = (
                '#import "MenuBarView.h"\n'
                '    [(dark() ? rgb(44, 44, 46, 0.96) : rgb(250, 247, 245, 0.97)) setFill];\n'
                '    [frame fill];\n'
                '    [(dark() ? rgb(255, 255, 255, 0.12) : rgb(0, 0, 0, 0.12)) setStroke];\n'
                '    [frame stroke];\n'
            )
            (menubar / "CalendarMenu.m").write_text(calendar, encoding="utf-8")

            menu_view = (
                '#import "AboutPanel.h"\n'
                '    for (NSString *name in @[ @"volume", @"search" ]) {\n'
                '    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(wifiChanged:) name:BatteryChangedNotification object:nil];\n'
                '// the left edge of the wi-fi glyph\'s slot, the first status item left of the image ones\n'
                '        // the speaker is highlighted while its menu is open and faint when the output is silent\n'
                '        // search is drawn first, the battery sits left of it\n'
                '        [(darkNow() ? lookoutRGB(44, 42, 44, 0.82) : lookoutRGB(240, 238, 236, 0.82)) setFill];\n'
                '        [panel fill];\n'
                '        [(darkNow() ? lookoutRGB(255, 255, 255, 0.12) : lookoutRGB(0, 0, 0, 0.25)) setStroke];\n'
                '        [panel setLineWidth:0.5];\n'
                '        [panel stroke];\n'
                '    BOOL onVolume = [_status count] == 2 && p.x >= [self volumeX] && p.x < [self volumeX] + IconSize + 2 * ItemPad;\n'
                '    if (!onVolume && [[SoundMenu shared] isOpen])\n'
                '    if ([_status count] == 2 && p.x >= [self volumeX] && p.x < [self volumeX] + IconSize + 2 * ItemPad) {\n'
            )
            (menubar / "MenuBarView.m").write_text(menu_view, encoding="utf-8")

            argv = ["patch-upstream-menubar.py", "--source", str(root)]
            with patch.object(patcher.subprocess, "check_output", return_value=patcher.EXPECTED_UPSTREAM), patch(
                "sys.argv", argv
            ):
                patcher.main()

            patched_view = (menubar / "MenuBarView.m").read_text(encoding="utf-8")
            patched_nix = nix_file.read_text(encoding="utf-8")
            self.assertIn('#import "ControlCenter.h"', patched_view)
            self.assertIn("ControlCenterChangedNotification", patched_view)
            self.assertIn("toggleAtX:", patched_view)
            self.assertIn("controlCenterX", patched_view)
            self.assertIn('@"control-center"', patched_view)
            self.assertIn("CitronGlassDrawSurface", (menubar / "WiFiMenu.m").read_text(encoding="utf-8"))
            self.assertIn("ControlCenter.m", patched_nix)
            self.assertIn("control-center", patched_nix)
            self.assertTrue((menubar / "ControlCenter.m").is_file())
            self.assertTrue((resources / "control-center.svg").is_file())

if __name__ == "__main__":
    unittest.main()

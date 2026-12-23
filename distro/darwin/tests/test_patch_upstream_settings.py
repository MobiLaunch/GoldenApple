#!/usr/bin/env python3
"""Regression contract for the pinned PureDarwin Settings glass integration."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]


class SettingsGlassPatchTests(unittest.TestCase):
    def test_patcher_stages_and_compiles_shared_renderer(self):
        patcher = (ROOT / "distro/darwin/patch-upstream-settings.py").read_text()
        self.assertIn('shutil.copyfile(glass_root / "CitronGlass.h", settings / "CitronGlass.h")', patcher)
        self.assertIn('shutil.copyfile(glass_root / "CitronGlass.m", settings / "CitronGlass.m")', patcher)
        self.assertIn('"src/Userspace/Settings/CitronGlass.m"', patcher)
        self.assertIn('SettingsView.m CitronGlass.m SettingsData.m', patcher)

    def test_cards_and_buttons_use_shared_surface_without_losing_actions(self):
        patcher = (ROOT / "distro/darwin/patch-upstream-settings.py").read_text()
        self.assertIn('CitronGlassDrawSurface(box, darkNow(), CitronGlassMaterialRegular', patcher)
        self.assertIn('CitronGlassDrawSurface(b, darkNow(), primary ? CitronGlassMaterialTinted', patcher)
        # Only the capsule paint call is replaced; the upstream hit target and
        # action block remain intact around that exact source anchor.
        self.assertIn("replace_once(view, '        drawCapsule(b, primary);'", patcher)

    def test_renderer_is_public_and_shared_by_native_controls(self):
        header = (ROOT / "distro/darwin/native/CitronGlass.h").read_text()
        renderer = (ROOT / "distro/darwin/native/CitronGlass.m").read_text()
        self.assertIn('FOUNDATION_EXPORT void CitronGlassDrawSurface', header)
        self.assertIn('void CitronGlassDrawSurface(', renderer)
        self.assertIn('CitronGlassDrawSurface([self bounds]', renderer)


if __name__ == "__main__":
    unittest.main()

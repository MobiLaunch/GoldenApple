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
        self.assertIn('MenuBarView.m CitronGlass.m AboutPanel.m', patcher)

    def test_wifi_sound_calendar_and_lookout_use_shared_material(self):
        patcher = (ROOT / "distro/darwin/patch-upstream-menubar.py").read_text()
        self.assertIn('for filename, colour_fn in (', patcher)
        self.assertIn('CitronGlassMaterialRegular, 14.0, nil, NO', patcher)
        self.assertIn('CitronGlassMaterialRegular, LookoutRadius, nil, NO', patcher)
        self.assertIn('expected exactly one patch anchor', patcher)

    def test_renderer_is_the_same_shared_appkit_implementation(self):
        header = (ROOT / "distro/darwin/native/CitronGlass.h").read_text()
        renderer = (ROOT / "distro/darwin/native/CitronGlass.m").read_text()
        self.assertIn('FOUNDATION_EXPORT void CitronGlassDrawSurface', header)
        self.assertIn('void CitronGlassDrawSurface(', renderer)


if __name__ == "__main__":
    unittest.main()

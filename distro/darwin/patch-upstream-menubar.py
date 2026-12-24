#!/usr/bin/env python3
"""Apply the shared CitronOS Liquid Glass renderer to pinned PureDarwin MenuBar popovers."""
from __future__ import annotations
import argparse
import pathlib
import shutil
import subprocess

EXPECTED_UPSTREAM = "111aea1a549e8a7df05f2bad6e38790393281016"


def replace_once(path: pathlib.Path, old: str, new: str) -> None:
    source = path.read_text()
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected exactly one patch anchor, found {count}: {old[:100]!r}")
    path.write_text(source.replace(old, new, 1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=pathlib.Path)
    args = parser.parse_args()
    root = args.source.resolve()
    menubar = root / "src/Userspace/MenuBar"
    nix_menubar = root / "nix/pkgs/apps/menubar.nix"
    if not menubar.is_dir() or not nix_menubar.is_file():
        raise SystemExit(f"PureDarwin MenuBar source not found: {menubar}")
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if sha != EXPECTED_UPSTREAM:
        raise SystemExit(f"Expected PureDarwin {EXPECTED_UPSTREAM}, found {sha}")

    glass_root = pathlib.Path(__file__).resolve().parent / "native"
    shutil.copyfile(glass_root / "CitronGlass.h", menubar / "CitronGlass.h")
    shutil.copyfile(glass_root / "CitronGlass.m", menubar / "CitronGlass.m")
    shutil.copyfile(glass_root / "ControlCenter.h", menubar / "ControlCenter.h")
    shutil.copyfile(glass_root / "ControlCenter.m", menubar / "ControlCenter.m")
    shutil.copyfile(pathlib.Path(__file__).resolve().parent / "assets" / "citronos-control-center.svg",
                    menubar / "Resources" / "control-center.svg")
    replace_once(nix_menubar,
        "for f in main.m MenuBarView.m AboutPanel.m WiFiMenu.m SoundMenu.m BatteryMenu.m CalendarMenu.m pdwifi.c PDWiFiUI.m; do",
        "for f in main.m MenuBarView.m CitronGlass.m ControlCenter.m AboutPanel.m WiFiMenu.m SoundMenu.m BatteryMenu.m CalendarMenu.m pdwifi.c PDWiFiUI.m; do")
    if (root / ".git").exists():
        subprocess.run(["git", "-C", str(root), "add", "-N", "--",
            "src/Userspace/MenuBar/CitronGlass.h",
            "src/Userspace/MenuBar/CitronGlass.m",
            "src/Userspace/MenuBar/ControlCenter.h",
            "src/Userspace/MenuBar/ControlCenter.m",
            "src/Userspace/MenuBar/Resources/control-center.svg"], check=True)

    replace_once(nix_menubar,
        "for name in beak wifi volume search; do",
        "for name in beak wifi volume control-center search; do")

    for filename, colour_fn in (
        ("WiFiMenu.m", "dark() ? c(44, 44, 46, 0.96) : c(250, 247, 245, 0.97)"),
        ("SoundMenu.m", "dark() ? c(44, 44, 46, 0.96) : c(250, 247, 245, 0.97)"),
        ("CalendarMenu.m", "dark() ? rgb(44, 44, 46, 0.96) : rgb(250, 247, 245, 0.97)"),
    ):
        view = menubar / filename
        replace_once(view, '#import "MenuBarView.h"\n',
            '#import "MenuBarView.h"\n#import "CitronGlass.h"\n')
        stroke_fn = ("dark() ? c(255, 255, 255, 0.12) : c(0, 0, 0, 0.12)"
                     if filename != "CalendarMenu.m" else
                     "dark() ? rgb(255, 255, 255, 0.12) : rgb(0, 0, 0, 0.12)")
        replace_once(view,
            f"    [({colour_fn}) setFill];\n    [frame fill];\n"
            f"    [({stroke_fn}) setStroke];\n    [frame stroke];",
            "    CitronGlassDrawSurface(NSInsetRect(b, 0.5, 0.5), dark(), "
            "CitronGlassMaterialRegular, 14.0, nil, NO);")

    view = menubar / "MenuBarView.m"
    replace_once(view, '#import "AboutPanel.h"\n',
        '#import "AboutPanel.h"\n#import "CitronGlass.h"\n#import "ControlCenter.h"\n')
    replace_once(view,
        "        [(darkNow() ? lookoutRGB(44, 42, 44, 0.82) : lookoutRGB(240, 238, 236, 0.82)) setFill];\n"
        "        [panel fill];\n"
        "        [(darkNow() ? lookoutRGB(255, 255, 255, 0.12) : lookoutRGB(0, 0, 0, 0.25)) setStroke];\n"
        "        [panel setLineWidth:0.5];\n"
        "        [panel stroke];",
        "        CitronGlassDrawSurface(NSInsetRect(b, 0.25, 0.25), darkNow(), "
        "CitronGlassMaterialRegular, LookoutRadius, nil, NO);")


    replace_once(view,
        "    for (NSString *name in @[ @\"volume\", @\"search\" ]) {",
        "    for (NSString *name in @[ @\"volume\", @\"control-center\", @\"search\" ]) {")
    replace_once(view,
        "    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(wifiChanged:) name:BatteryChangedNotification object:nil];\n",
        "    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(wifiChanged:) name:BatteryChangedNotification object:nil];\n"
        "    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(wifiChanged:) name:ControlCenterChangedNotification object:nil];\n")
    replace_once(view,
        "// the left edge of the wi-fi glyph's slot, the first status item left of the image ones\n",
        "- (CGFloat)controlCenterX\n{\n"
        "    return NSWidth([self bounds]) - ItemPad - [self widthOfText:[self clockText] bold:NO]\n"
        "         - 2 * (IconSize + 2 * ItemPad) - [self batteryWidth];\n"
        "}\n\n"
        "// the left edge of the wi-fi glyph's slot, the first status item left of the image ones\n")
    replace_once(view,
        "        // the speaker is highlighted while its menu is open and faint when the output is silent\n",
        "        if ([_status count] >= 3 && image == [_status objectAtIndex:1] && [[ControlCenter shared] isOpen])\n"
        "            [self drawHighlight:NSMakeRect(x, 0, IconSize + 2 * ItemPad, MenuBarHeight)];\n"
        "        // the speaker is highlighted while its menu is open and faint when the output is silent\n")
    replace_once(view,
        "    BOOL onVolume = [_status count] == 2 && p.x >= [self volumeX] && p.x < [self volumeX] + IconSize + 2 * ItemPad;\n",
        "    BOOL onVolume = [_status count] >= 3 && p.x >= [self volumeX] && p.x < [self volumeX] + IconSize + 2 * ItemPad;\n"
        "    BOOL onControlCenter = [_status count] >= 3 && p.x >= [self controlCenterX] && p.x < [self controlCenterX] + IconSize + 2 * ItemPad;\n")
    replace_once(view,
        "    if (!onVolume && [[SoundMenu shared] isOpen])\n",
        "    if (!onControlCenter && [[ControlCenter shared] isOpen])\n"
        "        [[ControlCenter shared] close];\n"
        "    if (!onVolume && [[SoundMenu shared] isOpen])\n")
    replace_once(view,
        "    if ([_status count] == 2 && p.x >= [self volumeX] && p.x < [self volumeX] + IconSize + 2 * ItemPad) {\n",
        "    CGFloat controlX = [self controlCenterX];\n"
        "    if ([_status count] >= 3 && p.x >= controlX && p.x < controlX + IconSize + 2 * ItemPad) {\n"
        "        NSPoint screen = [[self window] convertBaseToScreen:[self convertPoint:NSMakePoint(controlX, 0) toView:nil]];\n"
        "        [[ControlCenter shared] toggleAtX:screen.x];\n"
        "        [self setNeedsDisplay:YES];\n"
        "        return;\n"
        "    }\n"
        "    if ([_status count] >= 3 && p.x >= [self volumeX] && p.x < [self volumeX] + IconSize + 2 * ItemPad) {\n")


if __name__ == "__main__":
    main()

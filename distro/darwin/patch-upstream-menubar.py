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
    replace_once(nix_menubar,
        "for f in main.m MenuBarView.m AboutPanel.m WiFiMenu.m SoundMenu.m BatteryMenu.m CalendarMenu.m pdwifi.c PDWiFiUI.m; do",
        "for f in main.m MenuBarView.m CitronGlass.m AboutPanel.m WiFiMenu.m SoundMenu.m BatteryMenu.m CalendarMenu.m pdwifi.c PDWiFiUI.m; do")
    if (root / ".git").exists():
        subprocess.run(["git", "-C", str(root), "add", "-N", "--",
            "src/Userspace/MenuBar/CitronGlass.h",
            "src/Userspace/MenuBar/CitronGlass.m"], check=True)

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
        '#import "AboutPanel.h"\n#import "CitronGlass.h"\n')
    replace_once(view,
        "        [(darkNow() ? lookoutRGB(44, 42, 44, 0.82) : lookoutRGB(240, 238, 236, 0.82)) setFill];\n"
        "        [panel fill];\n"
        "        [(darkNow() ? lookoutRGB(255, 255, 255, 0.12) : lookoutRGB(0, 0, 0, 0.25)) setStroke];\n"
        "        [panel setLineWidth:0.5];\n"
        "        [panel stroke];",
        "        CitronGlassDrawSurface(NSInsetRect(b, 0.25, 0.25), darkNow(), "
        "CitronGlassMaterialRegular, LookoutRadius, nil, NO);")


if __name__ == "__main__":
    main()

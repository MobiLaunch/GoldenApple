#!/usr/bin/env python3
"""Add a safe Applications-folder launcher tile to the pinned PureDarwin Dock."""
from __future__ import annotations
import argparse
import pathlib
import shutil
import subprocess
import sys

EXPECTED_UPSTREAM = "111aea1a549e8a7df05f2bad6e38790393281016"


def replace_once(path: pathlib.Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one patch anchor, found {count}: {old[:100]!r}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, help="Pinned PureDarwin checkout root")
    parser.add_argument("--icon", required=True, type=pathlib.Path, help="CitronOS Applications tile SVG")
    args = parser.parse_args()
    root = pathlib.Path(args.source).resolve()
    dock = root / "src/Userspace/Dock"
    main_source = dock / "main.m"
    resources = dock / "Resources"
    strings = dock / "en.lproj/Localizable.strings"
    if not main_source.is_file() or not resources.is_dir() or not strings.is_file():
        raise SystemExit("Pinned PureDarwin Dock source tree is incomplete.")
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if sha != EXPECTED_UPSTREAM:
        raise SystemExit(f"Expected PureDarwin {EXPECTED_UPSTREAM}, found {sha}")
    if not args.icon.is_file():
        raise SystemExit(f"CitronOS Applications icon is missing: {args.icon}")

    replace_once(main_source,
        '        @[ NSLocalizedString(@"Files", @""), @"files", @"/System/Library/CoreServices/Finder.app" ],\n',
        '        @[ NSLocalizedString(@"Files", @""), @"files", @"/System/Library/CoreServices/Finder.app" ],\n'
        '        @[ NSLocalizedString(@"Applications", @""), @"applications", @"/Applications" ],\n')
    replace_once(main_source,
        '            if ([item->path length] > 0)\n'
        '                item->executable = [[[[NSBundle bundleWithPath:item->path] executablePath] lastPathComponent] retain];\n',
        '            if ([item->path isEqualToString:@"/Applications"])\n'
        '                item->executable = [@"CitronApplications" retain];\n'
        '            else if ([item->path length] > 0)\n'
        '                item->executable = [[[[NSBundle bundleWithPath:item->path] executablePath] lastPathComponent] retain];\n')
    replace_once(main_source,
        '    if (item->trash) {\n'
        '        [self openTrash:nil];\n'
        '        return;\n'
        '    }\n',
        '    if ([item->path isEqualToString:@"/Applications"]) {\n'
        '        [[NSWorkspace sharedWorkspace] openFile:item->path withApplication:@"/System/Library/CoreServices/Finder.app"];\n'
        '        return;\n'
        '    }\n'
        '    if (item->trash) {\n'
        '        [self openTrash:nil];\n'
        '        return;\n'
        '    }\n')
    replace_once(main_source,
        '    if (!installed)\n'
        '        return nil;\n',
        '    if ([item->path isEqualToString:@"/Applications"]) {\n'
        '        menuItem(menu, NSLocalizedString(@"Open", @""), @selector(openItem:), self, item);\n'
        '        return menu;\n'
        '    }\n'
        '    if (!installed)\n'
        '        return nil;\n')
    replace_once(main_source,
        '                               @"/Applications/Image Viewer.app", @"/Applications/Utilities/Screenshot.app", @"/Applications/Utilities/Disks.app" ])',
        '                               @"/Applications/Image Viewer.app", @"/Applications/Utilities/Screenshot.app", @"/Applications/Utilities/Disks.app",\n'
        '                               @"/Applications" ])')
    if "Applications" not in strings.read_text(encoding="utf-8"):
        with strings.open("a", encoding="utf-8") as stream:
            stream.write('\n/* CitronOS Applications folder tile. */\n"Applications" = "Applications";\n')
    target = resources / "applications.svg"
    if target.exists():
        raise SystemExit(f"Refusing to overwrite unexpected upstream resource: {target}")
    shutil.copyfile(args.icon, target)
    print("Patched PureDarwin Dock with a CitronOS Applications folder launcher.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

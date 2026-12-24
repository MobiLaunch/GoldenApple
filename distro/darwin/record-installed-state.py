#!/usr/bin/env python3
"""Record the exact CitronOS-managed files present in a freshly built image."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

MANAGED = (
    "Library/Themes/Default.theme/Info.plist",
    "System/Library/Desktop Pictures/Club Soda.jpg",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak@2x.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak-large.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center.png",
    "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center@2x.png",
    "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar",
    "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
    "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png",
    "Library/Application Support/CitronOS/Edition.plist",
    "etc/citronos-darwin-release",
    "usr/local/libexec/citronos-darwin-update.py",
    "usr/local/bin/citronos-update",
    "Applications/Settings.app/Contents/MacOS/Settings",
    "Applications/.PDSettings.app/Contents/MacOS/pdsettings",
    "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system",
)

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--branch", required=True)
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9A-Za-z.-]{1,40}", args.version):
        parser.error("invalid version")
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        parser.error("commit must be a full 40-character lowercase SHA")
    if args.branch != "darwin/citronos":
        parser.error("only darwin/citronos image state is supported")

    root = args.root.resolve(strict=True)
    files = {}
    for relative in MANAGED:
        path = root / relative
        if path.is_symlink():
            raise SystemExit(f"Refusing symlink in managed image path: {relative}")
        if not path.exists():
            continue
        if not path.is_file():
            raise SystemExit(f"Managed image path is not a regular file: {relative}")
        files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()

    required = {
        "Library/Themes/Default.theme/Info.plist",
        "System/Library/Desktop Pictures/Club Soda.jpg",
        "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
        "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak@2x.png",
        "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak-large.png",
        "usr/local/libexec/citronos-darwin-update.py",
        "usr/local/bin/citronos-update",
    }
    missing = sorted(required - files.keys())
    if missing:
        raise SystemExit("Missing required CitronOS-managed image files: " + ", ".join(missing))

    native_paths = [p for p in MANAGED if p.startswith("Applications/") or p.startswith(("System/Library/CoreServices/Dock.app/", "System/Library/CoreServices/MenuBar.app/"))]
    has_native_payload = all(p in files for p in native_paths)
    state = {
        "format": 1,
        "product": "CitronOS Darwin",
        "version": args.version,
        "branch": args.branch,
        "commit": args.commit,
        "tag": ("darwin-native-" if has_native_payload else "darwin-edge-") + args.commit[:12],
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "files": files,
    }
    destination = root / "Library/Application Support/CitronOS/UpdateState.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".UpdateState.", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, destination)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    print(f"Recorded {len(files)} CitronOS-managed files for {args.commit[:12]}.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

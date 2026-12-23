#!/usr/bin/env python3
"""Seed CitronOS first-login appearance without replacing existing user choices."""

from __future__ import annotations

import argparse
import os
import plistlib
import stat
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

MINIMUM_USER_ID = 501
DEFAULT_GROUP_ID = 20
DOCK_DEFAULTS: dict[str, Any] = {
    "DesktopPicture": "Club Soda",
    "DesktopPictureMode": "fill",
}
GLOBAL_DEFAULTS: dict[str, Any] = {
    # PureDarwin's login window uses this macOS-compatible accent index.
    "AppleAccentColor": 3,
    # AppKit reads this explicit override from the global preferences domain.
    "PDThemeAccentColor": "0.50 0.84 0.22 1",
}


def _first(record: dict[str, Any], key: str) -> Any:
    value = record.get(key)
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _integer(value: Any, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer") from exc
    if result < 0:
        raise ValueError(f"{label} must not be negative")
    return result


def _inside_root(root: Path, account_home: str) -> Path:
    home = PurePosixPath(account_home)
    if not home.is_absolute() or ".." in home.parts:
        raise ValueError(f"unsafe account home path: {account_home!r}")
    candidate = root.joinpath(*home.parts[1:])
    resolved = candidate.resolve(strict=False)
    if not resolved.is_relative_to(root):
        raise ValueError(f"account home escapes image root: {account_home!r}")
    if candidate.is_symlink():
        raise ValueError(f"account home must not be a symlink: {account_home!r}")
    return resolved


def _load_preferences(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"refusing to follow preferences symlink: {path}")
    if not path.exists():
        return {}
    with path.open("rb") as stream:
        value = plistlib.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"preferences root must be a dictionary: {path}")
    return value


def _store_preferences(
    path: Path,
    values: dict[str, Any],
    uid: int,
    gid: int,
) -> list[str]:
    library = path.parent.parent
    if library.is_symlink() or path.parent.is_symlink():
        raise ValueError(f"refusing to follow a preferences directory symlink: {path.parent}")
    if not path.parent.resolve(strict=False).is_relative_to(library.parent.resolve(strict=True)):
        raise ValueError(f"preferences directory escapes the user's home: {path.parent}")

    existing = _load_preferences(path)
    changed = [key for key, value in values.items() if key not in existing]
    if not changed:
        return []

    merged = dict(existing)
    for key in changed:
        merged[key] = values[key]

    old_mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    parent_existed = path.parent.exists()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            plistlib.dump(merged, stream, fmt=plistlib.FMT_XML, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, old_mode)
        # The image builder runs as root. Unit tests can run unprivileged.
        if os.geteuid() == 0:
            os.chown(temporary, uid, gid)
            if not parent_existed:
                os.chown(path.parent, uid, gid)
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return changed


def configure_root(root_path: Path) -> dict[str, int]:
    root = root_path.resolve(strict=True)
    wallpaper = root / "System/Library/Desktop Pictures/Club Soda.jpg"
    if not wallpaper.is_file() or wallpaper.is_symlink():
        raise FileNotFoundError(f"CitronOS wallpaper is missing or unsafe: {wallpaper}")

    users_dir = root / "var/db/dslocal/nodes/Default/users"
    if not users_dir.is_dir() or users_dir.is_symlink():
        raise FileNotFoundError(f"PureDarwin local-user database is missing: {users_dir}")

    accounts_configured = 0
    files_changed = 0
    for record_path in sorted(users_dir.glob("*.plist")):
        if record_path.is_symlink() or not record_path.is_file():
            continue
        with record_path.open("rb") as stream:
            record = plistlib.load(stream)
        if not isinstance(record, dict):
            raise ValueError(f"local account record is not a dictionary: {record_path}")

        name = record_path.stem
        uid_value = _first(record, "uid")
        if uid_value is None:
            continue
        uid = _integer(uid_value, f"{name}.uid")
        if uid < MINIMUM_USER_ID:
            continue

        gid_value = _first(record, "gid")
        gid = _integer(gid_value, f"{name}.gid") if gid_value is not None else DEFAULT_GROUP_ID
        home_value = _first(record, "home")
        home = str(home_value) if home_value else f"/Users/{name}"
        home_path = _inside_root(root, home)
        if not home_path.is_dir():
            # Do not fabricate a home for a damaged or incomplete account record.
            continue

        accounts_configured += 1
        preferences = home_path / "Library/Preferences"
        dock_changed = _store_preferences(
            preferences / "org.puredarwin.Dock.plist", DOCK_DEFAULTS, uid, gid
        )
        global_changed = _store_preferences(
            preferences / ".GlobalPreferences.plist", GLOBAL_DEFAULTS, uid, gid
        )
        files_changed += int(bool(dock_changed)) + int(bool(global_changed))
        if dock_changed or global_changed:
            print(
                f"{name}: added Dock defaults [{', '.join(dock_changed) or 'unchanged'}] "
                f"and global defaults [{', '.join(global_changed) or 'unchanged'}]"
            )
        else:
            print(f"{name}: existing appearance preferences preserved")

    if accounts_configured == 0:
        raise RuntimeError("no existing local account with a home directory was found")

    return {
        "accounts_configured": accounts_configured,
        "preference_files_changed": files_changed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="mounted PureDarwin root filesystem")
    args = parser.parse_args()
    result = configure_root(args.root)
    print(
        "CitronOS first-login defaults: "
        f"{result['accounts_configured']} account(s), "
        f"{result['preference_files_changed']} preference file(s) updated"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

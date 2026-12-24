#!/usr/bin/env python3
"""Read-only inventory of documented PureDarwin platform capabilities.

A path being present is evidence that a component is installed, not proof that
all APIs in that component work. UI features must still pass their own runtime
and VM acceptance tests before they are exposed to users.
"""
from __future__ import annotations

import argparse
import json
import platform as host_platform
import plistlib
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA_VERSION = 1

# These are the framework locations used by Darwin. Maturity reflects the
# published PureDarwin status for the pinned 2026.12.1 base, not a runtime test.
FRAMEWORKS: dict[str, tuple[str, str]] = {
    "AppKit": ("System/Library/Frameworks/AppKit.framework", "partial"),
    "CoreFoundation": ("System/Library/Frameworks/CoreFoundation.framework", "available"),
    "DiskArbitration": ("System/Library/Frameworks/DiskArbitration.framework", "available"),
    "Foundation": ("System/Library/Frameworks/Foundation.framework", "partial"),
    "IOKit": ("System/Library/Frameworks/IOKit.framework", "available"),
    "Security": ("System/Library/Frameworks/Security.framework", "available"),
    "SystemConfiguration": ("System/Library/Frameworks/SystemConfiguration.framework", "available"),
}

# Keep this list to utilities named in the PureDarwin handbook/source-tree map.
COMMAND_PATHS: dict[str, tuple[str, ...]] = {
    "launchctl": ("bin/launchctl", "usr/bin/launchctl", "usr/sbin/launchctl", "sbin/launchctl"),
    "mdnsd": ("usr/sbin/mdnsd", "usr/bin/mdnsd"),
    "netsetup": ("usr/sbin/netsetup", "usr/bin/netsetup"),
    "pdpowerd": ("usr/sbin/pdpowerd", "usr/bin/pdpowerd"),
    "security": ("usr/bin/security", "usr/sbin/security"),
    "sw_vers": ("usr/bin/sw_vers", "usr/sbin/sw_vers"),
    "tcc": ("usr/bin/tcc", "usr/sbin/tcc"),
    "wifiutil": ("usr/bin/wifiutil", "usr/sbin/wifiutil", "bin/wifiutil"),
    "ioreg": ("usr/sbin/ioreg", "usr/bin/ioreg"),
}

SERVICE_EVIDENCE: dict[str, tuple[str, str, str]] = {
    "session_supervision": ("command", "launchctl", "launchd job management"),
    "network_configuration": ("framework", "SystemConfiguration", "network configuration APIs"),
    "wifi_management": ("command", "wifiutil", "PureDarwin Wi-Fi utility"),
    "storage_discovery": ("framework", "DiskArbitration", "disk arbitration APIs"),
    "device_registry": ("framework", "IOKit", "device and driver registry"),
    "credentials_and_authorization": ("framework", "Security", "keychain and authorization APIs"),
    "native_app_ui": ("framework", "AppKit", "native application UI; upstream reports partial support"),
}


def _resolve_inside(root: Path, relative: str) -> Path | None:
    """Resolve an image path without accepting symlinks that escape its root."""
    parts = PurePosixPath(relative)
    if parts.is_absolute() or ".." in parts.parts:
        return None
    candidate = root.joinpath(*parts.parts)
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError):
        return None
    return resolved


def _find_file(root: Path, candidates: tuple[str, ...], *, executable: bool = False) -> str | None:
    for relative in candidates:
        resolved = _resolve_inside(root, relative)
        if resolved is None or not resolved.is_file():
            continue
        if executable and not (resolved.stat().st_mode & 0o111):
            continue
        return "/" + relative
    return None


def _read_system_version(root: Path) -> dict[str, str] | None:
    relative = "System/Library/CoreServices/SystemVersion.plist"
    path = _resolve_inside(root, relative)
    if path is None or not path.is_file():
        return None
    try:
        with path.open("rb") as stream:
            value = plistlib.load(stream)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return None
    if not isinstance(value, dict):
        return None
    keys = ("ProductName", "ProductVersion", "ProductBuildVersion")
    result = {key: str(value[key]) for key in keys if isinstance(value.get(key), (str, int, float))}
    return result or None


def probe(
    root_path: str | Path = "/",
    *,
    host_system: str | None = None,
    host_machine: str | None = None,
) -> dict[str, Any]:
    """Inspect a booted system or a mounted image root without executing tools."""
    root = Path(root_path).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)

    system = host_system if host_system is not None else host_platform.system()
    machine = host_machine if host_machine is not None else host_platform.machine()

    frameworks: dict[str, dict[str, str | bool]] = {}
    for name, (relative, maturity) in FRAMEWORKS.items():
        resolved = _resolve_inside(root, relative)
        present = resolved is not None and resolved.is_dir()
        frameworks[name] = {
            "path": "/" + relative,
            "present": present,
            "upstream_maturity": maturity,
        }

    commands: dict[str, dict[str, str | bool | None]] = {}
    for name, candidates in COMMAND_PATHS.items():
        path = _find_file(root, candidates, executable=True)
        commands[name] = {"present": path is not None, "path": path}

    services: dict[str, dict[str, str | bool]] = {}
    for name, (kind, component, description) in SERVICE_EVIDENCE.items():
        inventory = commands if kind == "command" else frameworks
        present = bool(inventory[component]["present"])
        upstream_maturity = "partial" if component == "AppKit" else "available"
        services[name] = {
            "present": present,
            "evidence": f"{kind}:{component}",
            "description": description,
            "upstream_maturity": upstream_maturity,
        }

    return {
        "schema_version": SCHEMA_VERSION,
        "host": {
            "system": system,
            "machine": machine,
            "is_darwin": system == "Darwin",
        },
        "target_root": str(root),
        "target_system_version": _read_system_version(root),
        "frameworks": frameworks,
        "commands": commands,
        "service_evidence": services,
        "limitations": [
            "Presence does not verify API completeness or runtime behavior.",
            "Wi-Fi and hardware support depend on the installed driver and machine.",
            "Audio, Bluetooth, power, and sleep are not advertised by this probe as complete services.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("/"), help="system root or mounted PureDarwin image root")
    args = parser.parse_args()
    print(json.dumps(probe(args.root), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

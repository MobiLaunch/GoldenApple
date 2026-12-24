#!/usr/bin/env python3
"""Tests for the read-only Darwin capability inventory."""
from __future__ import annotations

import importlib.util
import plistlib
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "platform_adapters/probe.py"
SPEC = importlib.util.spec_from_file_location("citronos_platform_probe", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load helper: {SCRIPT}")
probe_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe_module)


class PlatformProbeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def add_framework(self, relative: str) -> None:
        (self.root / relative).mkdir(parents=True, exist_ok=True)

    def add_command(self, relative: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture", encoding="utf-8")
        path.chmod(0o755)

    def test_reports_only_present_frameworks_and_tools(self) -> None:
        self.add_framework("System/Library/Frameworks/AppKit.framework")
        self.add_framework("System/Library/Frameworks/IOKit.framework")
        self.add_command("bin/launchctl")
        self.add_command("usr/bin/wifiutil")

        result = probe_module.probe(self.root, host_system="Darwin", host_machine="x86_64")

        self.assertTrue(result["host"]["is_darwin"])
        self.assertTrue(result["frameworks"]["AppKit"]["present"])
        self.assertEqual(result["frameworks"]["AppKit"]["upstream_maturity"], "partial")
        self.assertTrue(result["frameworks"]["IOKit"]["present"])
        self.assertFalse(result["frameworks"]["Security"]["present"])
        self.assertEqual(result["commands"]["launchctl"]["path"], "/bin/launchctl")
        self.assertTrue(result["service_evidence"]["session_supervision"]["present"])
        self.assertTrue(result["service_evidence"]["wifi_management"]["present"])
        self.assertFalse(result["service_evidence"]["storage_discovery"]["present"])

    def test_distinguishes_mounted_target_from_host_platform(self) -> None:
        self.add_framework("System/Library/Frameworks/Foundation.framework")
        result = probe_module.probe(self.root, host_system="Linux", host_machine="x86_64")
        self.assertFalse(result["host"]["is_darwin"])
        self.assertTrue(result["frameworks"]["Foundation"]["present"])

    def test_reads_target_system_version_without_executing_target_tools(self) -> None:
        version = self.root / "System/Library/CoreServices/SystemVersion.plist"
        version.parent.mkdir(parents=True)
        with version.open("wb") as stream:
            plistlib.dump({"ProductName": "PureDarwin", "ProductVersion": "2026.12.1"}, stream)
        result = probe_module.probe(self.root, host_system="Linux")
        self.assertEqual(result["target_system_version"]["ProductName"], "PureDarwin")
        self.assertEqual(result["target_system_version"]["ProductVersion"], "2026.12.1")

    def test_rejects_framework_symlink_that_escapes_root(self) -> None:
        outside = Path(self.temporary.name).parent / (Path(self.temporary.name).name + "-outside")
        outside.mkdir(exist_ok=True)
        try:
            link = self.root / "System/Library/Frameworks/IOKit.framework"
            link.parent.mkdir(parents=True)
            link.symlink_to(outside, target_is_directory=True)
            result = probe_module.probe(self.root, host_system="Darwin")
            self.assertFalse(result["frameworks"]["IOKit"]["present"])
        finally:
            try:
                outside.rmdir()
            except OSError:
                pass

    def test_missing_root_is_reported(self) -> None:
        with self.assertRaises(FileNotFoundError):
            probe_module.probe(self.root / "missing")


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Tests for the scoped per-user launchd adapter."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "platform_adapters/launchd.py"
SPEC = importlib.util.spec_from_file_location("citronos_launchd_adapter", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load helper: {SCRIPT}")
launchd = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = launchd
SPEC.loader.exec_module(launchd)


class RecordingRunner:
    def __init__(self, result: subprocess.CompletedProcess | None = None, error: Exception | None = None):
        self.result = result or subprocess.CompletedProcess([], 0, "", "")
        self.error = error
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, command: list[str], **kwargs):
        self.calls.append((command, kwargs))
        if self.error is not None:
            raise self.error
        return self.result


class LaunchdAdapterTests(unittest.TestCase):
    def adapter(self, runner: RecordingRunner) -> launchd.LaunchdUserAdapter:
        with patch.object(launchd.os, "getuid", return_value=501):
            return launchd.LaunchdUserAdapter(launchctl="/usr/bin/launchctl", runner=runner)

    def test_lists_only_citronos_jobs(self) -> None:
        output = "PID\tStatus\tLabel\n123\t0\torg.citronos.menu-bar\n-\t78\tcom.apple.some-service\n-\t0\torg.citronos.update-agent\n"
        runner = RecordingRunner(subprocess.CompletedProcess([], 0, output, ""))
        adapter = self.adapter(runner)
        with patch.object(launchd.os, "getuid", return_value=501):
            jobs = adapter.list_jobs()
        self.assertEqual([job.label for job in jobs], ["org.citronos.menu-bar", "org.citronos.update-agent"])
        self.assertEqual(jobs[0].pid, 123)
        self.assertIsNone(jobs[1].pid)
        self.assertEqual(runner.calls[0][0], ["/usr/bin/launchctl", "list"])

    def test_inspect_and_restart_use_only_callers_gui_domain(self) -> None:
        runner = RecordingRunner(subprocess.CompletedProcess([], 0, "service details", ""))
        adapter = self.adapter(runner)
        with patch.object(launchd.os, "getuid", return_value=501):
            self.assertEqual(adapter.inspect("org.citronos.menu-bar"), "service details")
            adapter.restart("org.citronos.menu-bar")
        self.assertEqual(runner.calls[0][0], ["/usr/bin/launchctl", "print", "gui/501/org.citronos.menu-bar"])
        self.assertEqual(runner.calls[1][0], ["/usr/bin/launchctl", "kickstart", "-k", "gui/501/org.citronos.menu-bar"])

    def test_rejects_non_citronos_labels_without_running_command(self) -> None:
        runner = RecordingRunner()
        adapter = self.adapter(runner)
        with patch.object(launchd.os, "getuid", return_value=501):
            with self.assertRaises(ValueError):
                adapter.restart("system/org.puredarwin.wifi-autojoin")
        self.assertEqual(runner.calls, [])

    def test_rejects_targeting_another_user(self) -> None:
        with patch.object(launchd.os, "getuid", return_value=501):
            with self.assertRaises(ValueError):
                launchd.LaunchdUserAdapter(launchctl="/usr/bin/launchctl", uid=502)

    def test_refuses_root_session(self) -> None:
        with patch.object(launchd.os, "getuid", return_value=0):
            with self.assertRaises(launchd.LaunchdError):
                launchd.LaunchdUserAdapter(launchctl="/usr/bin/launchctl")

    def test_rejects_non_launchctl_executable(self) -> None:
        with patch.object(launchd.os, "getuid", return_value=501):
            with self.assertRaises(launchd.LaunchdError):
                launchd.LaunchdUserAdapter(launchctl="/usr/bin/sh")

    def test_reports_launchctl_failure(self) -> None:
        runner = RecordingRunner(subprocess.CompletedProcess([], 5, "", "service not found"))
        adapter = self.adapter(runner)
        with patch.object(launchd.os, "getuid", return_value=501):
            with self.assertRaisesRegex(launchd.LaunchdError, "service not found"):
                adapter.restart("org.citronos.menu-bar")

    def test_reports_timeout(self) -> None:
        runner = RecordingRunner(error=subprocess.TimeoutExpired(cmd="launchctl", timeout=1))
        adapter = self.adapter(runner)
        with patch.object(launchd.os, "getuid", return_value=501):
            with self.assertRaisesRegex(launchd.LaunchdError, "timeout"):
                adapter.list_jobs()


if __name__ == "__main__":
    unittest.main(verbosity=2)

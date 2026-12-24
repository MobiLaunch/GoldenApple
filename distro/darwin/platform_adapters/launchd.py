"""Conservative adapter for CitronOS-owned per-user launchd jobs.

This adapter deliberately cannot inspect or mutate arbitrary system jobs. It
only targets the current non-root user's GUI domain and labels in the
org.citronos.* namespace.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

_LABEL = re.compile(r"org\.citronos\.[A-Za-z0-9][A-Za-z0-9.-]{0,126}\Z")


class LaunchdError(RuntimeError):
    """A launchd operation failed or could not be completed safely."""


@dataclass(frozen=True)
class LaunchdJob:
    label: str
    pid: int | None
    last_exit_status: int


Runner = Callable[..., Any]


class LaunchdUserAdapter:
    """Read/restart CitronOS jobs in the caller's GUI launchd domain only."""

    def __init__(
        self,
        *,
        launchctl: str | None = None,
        uid: int | None = None,
        runner: Runner = subprocess.run,
        timeout: float = 12.0,
    ) -> None:
        current_uid = os.getuid()
        if uid is not None and uid != current_uid:
            raise ValueError("the adapter cannot target another user's launchd domain")
        if current_uid <= 0:
            raise LaunchdError("a non-root logged-in user is required for the CitronOS GUI domain")
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")

        executable = launchctl or shutil.which("launchctl")
        if not executable or not Path(executable).is_absolute() or Path(executable).name != "launchctl":
            raise LaunchdError("the documented launchctl utility was not found")

        self._launchctl = executable
        self._uid = current_uid
        self._runner = runner
        self._timeout = timeout

    @property
    def domain(self) -> str:
        return f"gui/{self._uid}"

    def _label(self, label: str) -> str:
        if not isinstance(label, str) or _LABEL.fullmatch(label) is None:
            raise ValueError("only labels in the org.citronos.* namespace are allowed")
        return label

    def _target(self, label: str) -> str:
        return f"{self.domain}/{self._label(label)}"

    def _run(self, *arguments: str) -> str:
        command: Sequence[str] = (self._launchctl, *arguments)
        try:
            completed = self._runner(
                list(command),
                check=False,
                capture_output=True,
                text=True,
                timeout=self._timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise LaunchdError("launchctl did not respond before the timeout") from exc
        except OSError as exc:
            raise LaunchdError(f"could not execute launchctl: {exc}") from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "launchctl returned an error").strip()
            raise LaunchdError(detail[:500])
        return completed.stdout or ""

    def list_jobs(self) -> list[LaunchdJob]:
        """List visible CitronOS jobs, ignoring unrelated upstream/system jobs."""
        jobs: list[LaunchdJob] = []
        for line in self._run("list").splitlines():
            fields = line.split(None, 2)
            if len(fields) != 3:
                continue
            pid_text, status_text, label = fields
            if _LABEL.fullmatch(label) is None:
                continue
            try:
                status = int(status_text)
                pid = None if pid_text == "-" else int(pid_text)
            except ValueError:
                continue
            jobs.append(LaunchdJob(label=label, pid=pid, last_exit_status=status))
        return sorted(jobs, key=lambda job: job.label)

    def inspect(self, label: str) -> str:
        """Return launchctl's diagnostic description for one CitronOS job."""
        return self._run("print", self._target(label))

    def restart(self, label: str) -> None:
        """Restart one already-registered CitronOS user agent."""
        self._run("kickstart", "-k", self._target(label))

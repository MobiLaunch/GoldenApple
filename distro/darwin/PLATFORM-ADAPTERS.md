# CitronOS Darwin platform adapters

This directory is the first platform boundary for the PureDarwin edition. It is intentionally small: one read-only capability inventory and one narrow launchd user-agent adapter. It does not register services, mutate the running system, or claim that the platform service layer is complete.

## Capability probe

Run against the booted system:

    python3 -I distro/darwin/platform_adapters/probe.py

Inspect an image mounted at a directory:

    python3 -I distro/darwin/platform_adapters/probe.py --root /mnt/citronos-root

The JSON report separates the host that runs the probe from the target root being inspected. It reads SystemVersion.plist and checks known framework directories and executable utility paths. It never runs a binary from the target root. Symlinks that resolve outside the target root are rejected.

A present framework or utility means only that its path exists. It does not prove that an API is complete, a driver works, or a device is supported. The upstream maturity field is a documentation note, not a local runtime measurement. The probe deliberately does not advertise complete audio, Bluetooth, power, or sleep adapters.

The image builder also runs this probe against the mounted target root before compression. It publishes a sanitized platform-capabilities.json beside the image and includes a summary in build-manifest.json, so the release records what was actually present in that built image. The temporary mount path is removed from the published report.

The framework list and maturity notes are based on the PureDarwin 2026.12 release notes and status inventory:
- https://puredarwin.org/handbook/release-notes/2026.12.html
- https://puredarwin.org/handbook/status.html

## launchd user-agent adapter

The adapter module exports LaunchdUserAdapter and LaunchdJob. It is a narrow wrapper for the current logged-in non-root user's GUI launchd domain. The only permitted labels begin with org.citronos. Inspect and restart operations are explicitly targeted to gui/<uid>; the list operation uses the launchctl context of the calling GUI session.

Example integration from Python code running in the user's GUI session:

    from platform_adapters.launchd import LaunchdUserAdapter

    launchd = LaunchdUserAdapter()
    for job in launchd.list_jobs():
        print(job.label, job.pid, job.last_exit_status)

    details = launchd.inspect("org.citronos.menu-bar")
    launchd.restart("org.citronos.menu-bar")

The adapter does not load, bootstrap, enable, disable, install, remove, or register jobs. It cannot target system, login, or another user's domain, and it does not accept arbitrary service labels or command arguments. A job must already exist before it can be inspected or restarted.

Current integration status: no CitronOS LaunchAgents are installed or registered by this change. The adapter is not yet wired to Settings, MenuBar, or the session. Before adding the first agent, separately verify its plist keys, executable ownership and permissions, bootstrap/teardown behavior, logging, crash handling, and clean uninstall on the pinned VM image.

The launchd usage and command examples follow the PureDarwin command-line and system-layer documentation:
- https://puredarwin.org/handbook/user-guide/command-line.html
- https://puredarwin.org/handbook/frameworks/system.html

## Acceptance boundary

This first slice does not implement Wi-Fi joining, network configuration, volume mounting, audio routing, power management, notifications, accounts, keychain access, software catalogs, or system updates. The capability probe provides evidence for planning those adapters; it is not a substitute for testing the relevant framework on PureDarwin 2026.12.1.

Keep future service implementations behind small adapters with explicit error types, bounded timeouts, and tests that do not require system mutation. Expose a Settings control only after its backend has a source-backed contract and passes VM acceptance.

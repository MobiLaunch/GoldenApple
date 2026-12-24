# CitronOS Darwin Porting Matrix

This is the initial engineering map from the current CitronOS 4.0 Club Soda source tree to a PureDarwin-based edition. It is deliberately conservative: a component is not considered portable merely because it is written in QML, Python, JavaScript, or shell.

## Platform baseline

| Area | Current CitronOS edition | Darwin edition direction | Status |
|---|---|---|---|
| Kernel and userland | Arch Linux | PureDarwin 2026.12.1 / XNU 25.5.0 | Pinned signed base image |
| Display session | Hyprland + Quickshell | PureDarwin Argon desktop on `neuswc` | Upstream x86_64 desktop is marked working; CitronOS image/theme visual acceptance remains pending |
| Desktop UI | QML / Quickshell | Native AppKit/Argon integration first; evaluate Qt only after a real build | Upstream x86_64 desktop baseline exists; CitronOS theme and visual acceptance remain pending |\n| Control Center | Quick Settings panels | Native MenuBar popover using PDWiFi, CoreAudio and shared CitronGlass | Source, patcher and fixture tests added; native image compilation and VM acceptance pending |
| Window effects | HyprGlass + Hyprland | Supported AppKit theme effects and compositor capabilities | Partial; no assumed one-to-one mapping |
| Branding and first-login appearance | Shared Citron design tokens and Club Soda artwork | AppKit theme bundle, system desktop-picture catalog, per-user Dock/GlobalPreferences | Theme + wallpaper shipped; missing defaults seeded without overwriting saved user choices |
| System services | systemd user services and Linux daemons | launchd jobs and Darwin-native services | Initial scoped per-user launchd adapter; no CitronOS jobs registered yet |
| IPC and settings | D-Bus, GSettings, Linux desktop portals | XPC / CoreFoundation / native preferences where available | Port required |
| Networking | NetworkManager / `nmcli` | configd / IPConfiguration, SystemConfiguration, wifiutil, and native PDWiFiUI | Upstream DHCP/DNS/TCP and several Wi-Fi paths are marked working. Native Wi-Fi scan/status/join UI exists; Control Center adds radio power and opens the native network chooser. CitronOS-owned service contracts, Ethernet/DNS/proxy controls, and target hardware verification remain open |
| Bluetooth | BlueZ and Linux helpers | IOKit / available Bluetooth framework or driver support | Upstream BLE keyboards/mice are experimental and not release-validated; CitronOS integration remains unported |
| Storage | udisks, Linux block devices, pacman | DiskArbitration, IOKit, and native filesystem APIs | Core frameworks are present upstream; CitronOS volume lifecycle, repair, permissions, and Files integration are not yet implemented/verified |
| Audio | PipeWire / WirePlumber | CoreAudio HAL and PureDarwin Intel HDA driver | Upstream audio is marked working on Intel HDA controllers only; AMD/other HDA support is not complete. Control Center exposes CoreAudio mute/volume where the device publishes those properties; audio-service contract and target-device verification remain open |
| Packaging | pacman, AUR, Flatpak | New package format and signed image/update pipeline | Design required |
| Login and setup | SDDM, systemd, account helper | PureDarwin login flow plus Citron first-run assistant | Existing login retained; wallpaper/accent defaults seeded; Citron setup assistant not yet ported |
| Boot and image | Archiso | Signed PureDarwin release image + CitronOS overlay | Signed-base builder and CI artifact verified; latest report-enabled image rebuild is running; VM visual acceptance remains pending |

## Reuse candidates

| Existing source | What can carry forward | What must change |
|---|---|---|
| `design/tokens.json` and token documentation | Design intent, type scale, spacing, radii, color roles, motion curves | Add a Darwin-specific output only for keys the native toolkit actually supports |
| `icons/GoldenGate/` | Original Citron app artwork and symbolic concepts | Convert to AppKit-supported PNG/ICNS artwork and map bundle identifiers/file types |
| `apps/lib/` | Component behavior, interaction patterns, layout rules, names, and visual references | QML runtime and Qt module availability must be proven; otherwise implement native AppKit controls |
| `apps/*.qml` | Product behavior, screen hierarchy, labels, interaction flows | Replace Linux-only imports and connect to Darwin service adapters |
| `apps/*/helper.py` and Python modules | Platform-neutral algorithms, parsing, formatting, data models | Remove Linux-only subprocesses, paths, D-Bus, systemd, pacman, and package-manager assumptions |
| `apps/intelligence/` | Citron Intelligence identity, conversation UX, writing workflows, provider abstraction | Rebuild microphone, speech, privacy, key storage, and background-service integration for Darwin |
| `apps/lcode/` | Editor UX, project model, visual designer, templates, code library | Replace Linux build tools, packaging, debugger and simulator adapters with target-verified toolchains |
| `themes/` and wallpapers | Artwork, palette intent, sound design, branding | Replace SDDM, Plymouth, keyd and Linux fontconfig integration with supported Darwin equivalents |
| `distro/archiso/` | Product requirements and installer flow | Do not reuse its ArchISO scripts or package lists; create a separate Darwin image builder |

## Explicitly Linux-specific

These are not Darwin dependencies and must not silently leak into the new edition:

- Hyprland, HyprGlass, Quickshell's Linux-specific system integrations.
- systemd user/system units, `systemctl`, journald assumptions.
- D-Bus services and Linux desktop portals unless a compatible implementation is verified.
- NetworkManager and `nmcli`.
- udisks and Linux block-device assumptions.
- pacman, AUR, Arch repositories, and Flatpak integration as currently implemented.
- BlueZ, PipeWire/WirePlumber, keyd, SDDM and Plymouth integration.
- Linux-specific paths such as `/etc/skel`, `/usr/share`, `/usr/lib/systemd`, and `~/.config/hypr`.

Do not replace these with guessed command names. Each platform adapter needs a documented API or a tested system utility.

## Pinned upstream baseline (PureDarwin 2026.12.1)

The official PureDarwin status page (https://puredarwin.org/handbook/status.html) describes the release baseline, not CitronOS feature completion:

- Networking: DHCP, DNS and TCP clients work through configd/IPConfiguration; wifiutil and native MenuBar Wi-Fi controls are the supported Wi-Fi path. Driver support is hardware-specific.
- Bluetooth: BLE keyboards and mice are experimental and were not release-validated.
- Audio: Intel HDA audio works on Intel controllers; AMD and other HD Audio controllers are not covered by that working status.
- Storage/frameworks: DiskArbitration and IOKit are present, but this does not provide CitronOS's full Storage/Files experience by itself.
- Desktop: the x86_64 Argon desktop is marked working upstream; the CitronOS image still needs its own theme, first-login, and hardware acceptance.

The wifiutil join command accepts a passphrase as a command-line argument. New CitronOS code must not wrap that credential path in a subprocess. Use the upstream in-process PDWiFiUI/pdwifi interface for credential entry, and preserve its native password sheet.

## Initial Darwin adapter baseline

The initial source layer now includes a read-only inventory of known framework and utility presence plus a conservative launchd adapter for the current user's GUI domain. This establishes a platform boundary without claiming that any complete network, storage, audio, power, notification, account, or software-management service has been ported.

The capability probe distinguishes the host running the probe from the target root being inspected. It does not execute target binaries and rejects paths that resolve outside a mounted image root. A framework marked present is evidence of an installed path only; it is not proof that its APIs are complete.

The launchd adapter accepts only org.citronos.* labels, refuses root and cross-user operation, and pins inspect/restart requests to gui/<uid>. It does not create, load, enable, bootstrap, or register jobs. Before a CitronOS agent is added, its plist, permissions, ownership, lifecycle, logging, and clean-uninstall behavior need independent tests.

See [PLATFORM-ADAPTERS.md](PLATFORM-ADAPTERS.md) for the implementation and source-backed constraints.

## Native integration seams

Create adapters rather than scattering platform checks across application code:

- **Session:** login, session start/stop, autostart, logout, restart and shutdown.
- **Preferences:** appearance, accessibility, keyboard, display, date/time and language.
- **Network:** interface discovery, Wi-Fi scan/join, status, DNS and proxy settings.
- **Devices:** Bluetooth, audio devices, displays, cameras, battery and power.
- **Storage:** volumes, mount/eject, free space, permissions, file operations and trash.
- **Notifications:** delivery, actions, focus modes and notification history.
- **Accounts and security:** local users, credential storage, permissions and privileged helpers.
- **Software:** catalog, package install/remove, update checks, signing and rollback.
- **Diagnostics:** logs, crash reports, health checks and support bundles.

All adapters should expose stable contracts to UI code and be tested independently of the visual layer.

## First port candidates

The first app set should prove the application and service architecture before the larger suite is attempted.

1. **Settings:** About, Appearance, Accessibility, Date & Time, Displays, Network, Sound, Storage and Software Update. Only expose a pane when its backing service works.
2. **Files:** browsing, search, copy/move, rename, trash, volume mounting and Quick Look integration.
3. **Terminal:** shell launch, profiles, font and key behavior, with no Linux-only assumptions.
4. **Calculator:** mostly platform-neutral and a good UI/token validation target.
5. **Citron Intelligence:** after secure credential storage, permissions and audio paths are proven.

## Acceptance gates

A port is not complete until it has:

- A source-backed platform API or documented upstream dependency.
- A clean install test and a rollback/uninstall path.
- Light and dark appearance coverage, keyboard navigation, focus visibility, and reduced-motion behavior where applicable.
- A smoke test on the VM image.
- Logs that make failures diagnosable without leaking secrets.
- No references to Linux services in its Darwin runtime path.


| Capability | Status | Notes |
|---|---|---|
| CitronOS software updates | Implemented (managed layer) | GitHub-published, commit-pinned edge bundles; SHA-256 verification, atomic writes, local-change preservation and rollback. PureDarwin base/kernel updates remain out of scope. |


| Capability | Status | Notes |
|---|---|---|
| Native Settings integration | Implemented in source/build pipeline | AppKit Software Update pane; check, progress and admin-authorized install through PureDarwin's existing SecurityAgent helper. |
| Native MenuBar branding | Implemented in image/update pipeline | CitronOS lime mark replaces the upstream MenuBar beak and About-panel artwork; existing MenuBar, status items, Lookout, and menu protocol remain native PureDarwin components. |
| Native Dock Applications tile | Implemented in source/build pipeline | Adds a CitronOS-styled Applications tile that opens a searchable AppKit grid of installed apps; its context menu can open `/Applications` in Finder. Dock app management, magnification, running indicators, and menus remain native. |

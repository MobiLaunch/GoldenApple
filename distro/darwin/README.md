# CitronOS Darwin Edition

CitronOS stays CitronOS. This is a Darwin-based edition of **CitronOS 4.0 Club Soda**, not a replacement for the existing Arch edition and not a macOS theme pack.

The goal is to carry Citron's own design system, applications, services, and first-run experience onto a redistributable Darwin foundation. The existing Linux edition remains intact; this work is isolated under `distro/darwin/` and on the `darwin/citronos` branch.

## Status

**The first signed-base Darwin image builds successfully in CI.** The developer has confirmed that the image reaches PureDarwin's login screen in VirtualBox after enabling UEFI. The latest theme/image still needs visual acceptance in the VM.

- [x] Preserve the complete CitronOS source tree as the porting baseline.
- [x] Add a vibrant AppKit Liquid Glass theme using documented PureDarwin theme keys.
- [x] Add a safe user/system theme installer that validates the plist and backs up an existing theme.
- [x] Pin and verify the signed PureDarwin 2026.12.1 x86_64 Wayland image.
- [x] Add a reproducible image builder and QEMU runner helper.
- [x] Brand the native PureDarwin menu bar and About panel with the CitronOS mark.
- [x] Add a native Dock Applications tile that opens the searchable Launchpad grid; its context menu also opens the Applications folder in Finder.
- [x] Ship the credited Club Soda wallpaper and seed only missing per-user wallpaper/accent defaults.
- [x] Build and publish the Darwin VM disk image through GitHub Actions.
- [ ] Visually accept the latest theme and first-login appearance in the VM.
- [x] Add the initial read-only platform capability probe and scoped per-user launchd adapter.
- [ ] Integrate independently verified network, storage, audio, power, and notification adapters.
- [ ] Port the CitronOS shell and first-party applications incrementally.

Nothing in this directory claims that the image, hardware support, or application ports are complete.

## Platform adapter baseline

The first reusable Darwin platform layer is in place. It is intentionally an inventory and a narrow service-management seam, not a claim that the operating system's services are fully ported.

- The read-only capability probe reports framework and utility presence, upstream maturity notes, and the target SystemVersion.plist. It can inspect the booted system or a mounted image root without executing binaries from that target.
- The per-user launchd adapter only accepts labels in the org.citronos.* namespace. Inspect and restart operations are pinned to the current non-root user's gui/<uid> domain. It does not target system daemons, other users, or arbitrary labels.
- No CitronOS launch agents are registered or enabled by this change. The adapter is not yet wired into Settings or the desktop.

See [PLATFORM-ADAPTERS.md](PLATFORM-ADAPTERS.md) for commands, usage, source references, limitations, and acceptance requirements.

To inspect the running system:

    python3 -I distro/darwin/platform_adapters/probe.py

To inspect a mounted image without executing its binaries:

    python3 -I distro/darwin/platform_adapters/probe.py --root /mnt/citronos-root

## Foundation

The initial target is the **x86_64 PureDarwin 2026.12.1 Wayland image**.

- Upstream release: [PureDarwin v2026.12.1](https://github.com/PureDarwin/PureDarwin/releases/tag/v2026.12.1)
- Release notes: [2026.12 / 2026.12.1](https://puredarwin.org/handbook/release-notes/2026.12.html)
- Build guide: [PureDarwin Building](https://puredarwin.org/handbook/building.html)
- VM guide: [PureDarwin Getting Started](https://puredarwin.org/handbook/getting-started.html)
- Theme contract: [PureDarwin Themes](https://puredarwin.org/handbook/user-guide/theming.html)

PureDarwin 2026.12.1 is based on Darwin 25.5.0. It is an experimental developer-oriented system, not a safe daily-driver replacement. Keep test data disposable and do not use it as the only copy of important data.

### Why PureDarwin

We want the open Darwin core without depending on Apple's proprietary macOS installer, private frameworks, or assets. PureDarwin builds Darwin from open-source releases and supplies its own drivers, frameworks, desktop, and bootable image pipeline. CitronOS will add its own work on top and keep all required third-party notices and source offers.

### First upstream build

On a Linux build host:

1. Install Nix and enable the `nix-command` and `flakes` experimental features.
2. Reserve at least 60 GB for a full image build.
3. Clone and build the upstream desktop image:

```sh
git clone https://github.com/PureDarwin/PureDarwin
cd PureDarwin
git checkout v2026.12.1
nix build .#image-wayland
```

For a VM, follow the upstream Getting Started guide and use its QEMU runner. A KVM-capable x86_64 host with `/dev/kvm` is recommended; without KVM, desktop boot can be very slow. For a prebuilt image, download the x86_64 `wayland` asset from the release page, verify the signed `SHA256SUMS` and image checksum using the upstream instructions, unpack it with `zstd`, and boot a disposable copy.

Do not skip signature or checksum verification. Do not write the test image to a physical disk until the VM baseline is understood.

## Build a CitronOS Darwin image

The checked-in builder uses the official PureDarwin release image as its base. It verifies the signed `SHA256SUMS` with the pinned upstream release public key and checks the exact x86_64 Wayland image digest before changing anything.

On a Linux host with root access, `curl`, `openssh-client`, `zstd`, `e2fsprogs`, `util-linux`, Python 3, and `librsvg2-bin`:

```sh
sudo bash distro/darwin/build-image.sh
```

The script creates a separate copy, mounts the ext4 root partition, installs the CitronOS theme under `/Library/Themes/Default.theme/Info.plist`, adds `Club Soda.jpg` to PureDarwin's desktop-picture catalog, replaces the native MenuBar beak artwork with the CitronOS lime mark at 1x/2x/About sizes, adds a native Control Center status item with Wi-Fi power, network selection, mute and output-volume controls, and seeds missing wallpaper/accent keys in existing local user records. The Control Center uses the in-process PDWiFi/CoreAudio backends; network credentials stay in the upstream native join sheet rather than a subprocess argument. Explicitly saved user preferences are never replaced. It then adds edition metadata and emits a compressed image plus a checksum and provenance manifest.

The CI build also cross-compiles the pinned PureDarwin AppKit Settings application with the CitronOS **Software Update** pane and the native Dock with its searchable **Launchpad** grid. It installs the Settings authorization helpers and Dock assets into the image. For the same native integration in a local build, prepare the pinned upstream source and build both derivations:

```sh
git clone https://github.com/PureDarwin/PureDarwin.git
cd PureDarwin
git checkout 111aea1a549e8a7df05f2bad6e38790393281016
git submodule update --init --recursive
cd ..
python3 -I distro/darwin/patch-upstream-settings.py --source ./PureDarwin
python3 -I distro/darwin/patch-upstream-dock.py --source ./PureDarwin --icon ./distro/darwin/assets/citronos-applications.svg
nix build -L ./PureDarwin#legacyPackages.x86_64-linux.pd.x86_64.settings --out-link ./out/native-settings
nix build -L ./PureDarwin#legacyPackages.x86_64-linux.pd.x86_64.dock --out-link ./out/native-dock
sudo bash distro/darwin/build-image.sh --native-settings-dir ./out/native-settings --native-dock-dir ./out/native-dock
```

Omitting either native output directory leaves that upstream component unchanged; the GitHub CI build always supplies both.

To choose output and work directories:

```sh
sudo bash distro/darwin/build-image.sh \
  --output-dir ./out/darwin \
  --work-dir /var/tmp/citronos-darwin-build
```

To boot the resulting image using PureDarwin's pinned QEMU runner:

```sh
bash distro/darwin/boot-vm.sh out/darwin/CitronOS-Club-Soda-4.0-Darwin-2026.12.1-x86_64.img.zst
```

The VM helper decompresses a disposable copy. The original artifact remains unchanged. KVM is used when available; otherwise the helper falls back to QEMU software emulation.

The build also runs the read-only platform probe against the mounted target root and publishes its report as platform-capabilities.json. The provenance manifest records the detected framework and utility paths. This report is inventory evidence, not proof that an API or device works. [CitronOS Darwin image CI](https://github.com/MobiLaunch/GoldenApple/actions/workflows/darwin-image.yml) uploads the image, checksum, manifest, and capability report together.

## CitronOS integration rules

1. **Keep the existing edition safe.** No Darwin work should change `distro/archiso/`, the existing Arch package set, or the Linux install path unless a shared source change is demonstrably platform-neutral.
2. **Preserve Citron's identity.** Keep the CitronOS name, Club Soda release identity, original artwork, product decisions, and design language. Darwin is a platform edition, not a rebrand.
3. **Keep one design source.** `design/tokens.json` remains the design intent. Add Darwin output to the token build only after verifying the mapping; do not hand-maintain a divergent palette.
4. **Use native platform services.** Darwin integration must not assume systemd, D-Bus, NetworkManager, udisks, pacman, AUR, Hyprland, or Linux-specific filesystem conventions.
5. **Do not assume the Linux shell is portable.** Quickshell, Hyprland, and HyprGlass are Linux-oriented. PureDarwin currently ships the Argon desktop on its `neuswc` Wayland compositor. Start by theming and testing that stack; replace or extend the shell only through a verified compatibility path.
6. **Port frontends separately from backends.** QML components and interaction design are valuable source material, but Qt/Qt Quick availability and the required modules must be proven on the target before they become a dependency.
7. **Use only verified AppKit theme keys.** PureDarwin's theme engine is new and partial. Unknown keys are ignored. Keep experimental visuals behind tested changes and retain accessible contrast.
8. **Keep the system recoverable.** Every installer or updater must preserve a rollback path and must never overwrite the only known-good boot image.

## Initial visual target

The first theme carries forward Citron's existing design decisions:

- SF-inspired, compact typography hierarchy, with Inter as the initial documented AppKit font fallback.
- Citron lime as the primary accent and aqua as the secondary system/link color, with supporting spectrum colors in the wider design system.
- The original, credited Club Soda oil-bubble wallpaper as the desktop and login background.
- 22 pt window corners, 28 pt Dock corners, 18 pt menu panels, translucent surfaces, fine specular borders, layered shadows and subtle accent glow.
- Light and dark appearance values, with first-login defaults applied only when the user has not already saved a choice.
- Readability and native accessibility behavior take priority over decorative effects.

PureDarwin's theme engine can style AppKit windows and controls, the menu bar, Dock, Finder, fonts, colors, radii, fills, gradients, shadows, window blur, opacity, and state transitions. It does not automatically skin every application: upstream notes that some applications draw parts of their UI with fixed colors, and the feature is still incomplete. Treat this as the first native visual layer, not the final CitronOS shell.

### Install the bootstrap theme

From the repository root on a booted PureDarwin system:

```sh
bash distro/darwin/install-theme.sh --user
```

For a machine-wide theme:

```sh
sudo bash distro/darwin/install-theme.sh --system
```

The installer checks `Info.plist`, installs to `~/Library/Themes/Default.theme` by default (or `/Library/Themes/Default.theme` with `--system`), and backs up an existing theme before replacing it. Log out and back in so the menu bar, Dock, and Finder reload the theme.

To restore the previous user-level appearance, remove `~/Library/Themes/Default.theme`; the backup is retained beside it with a `.backup-<timestamp>` suffix.

## Porting order

1. **Baseline and hardware:** boot PureDarwin in QEMU; record display, input, storage, network, audio, shutdown, and sleep behavior.
2. **Visual foundation:** validate the theme, then map Citron's tokens and original icons to the native theme and desktop.
3. **System integration:** design launchd-managed services and native adapters for notifications, networking, storage, power, audio, accounts, and updates.
4. **Desktop experience:** evolve the native desktop into CitronOS while preserving the stable compositor and session boundary.
5. **Applications:** port a small first-party set first (Settings, Files, Terminal, Calculator), then bring over the rest based on API availability.
6. **Distribution:** build a reproducible image, first-run setup, installer, updater, recovery path, and release checks.
7. **Hardware:** test real hardware only after the VM image is repeatable. Intel UHD 46B3 / Alder Lake graphics acceleration is not assumed and must be verified independently.

See [PORTING-MATRIX.md](PORTING-MATRIX.md) for the initial source-to-platform inventory.


## Software updates

Every successful Darwin image build publishes a matching **Darwin Edge** update to GitHub Releases. It is tied to the exact source commit whose image and checks passed; the updater does not install an unfinished branch commit while CI is still running.

On an already-booted CitronOS Darwin image, install the updater once:

```sh
curl -fsSL https://raw.githubusercontent.com/MobiLaunch/GoldenApple/darwin/citronos/distro/darwin/install-updater.sh | sudo sh
```

Then check and install:

```sh
citronos-update check
sudo citronos-update install
```


Each successful CI build publishes two update assets under separate release tags. The `darwin-edge` compatibility release contains only paths understood by older updater versions and upgrades the updater itself. The `darwin-native` release contains the same managed layer plus the patched Settings app and authorization helpers; only the newer updater recognizes that tag. This two-step handoff prevents an older installed updater from rejecting the new Settings binaries.

An image that already has the updater from the earlier CLI-only build may need two installs: first `sudo citronos-update install` to take the compatibility update, then run `citronos-update check` and `sudo citronos-update install` again to install the native Settings components. Images that receive the current bootstrap script, or are built by the current CI workflow, can consume the native payload directly.

The first update asks before replacing the small set of CitronOS-managed files. Later updates compare each file with the last version CitronOS installed. A locally modified file is left in place, and its replacement is saved beside it with a `.citronos-new` suffix. Writes are atomic and a failed transaction restores the previous files. The bundle and every file inside it are checked against SHA-256 metadata published with the GitHub Release.

This updater changes only the CitronOS layer: the AppKit theme, Club Soda wallpaper, MenuBar brand artwork, the Dock Applications tile, edition metadata, updater, and patched Settings components. It deliberately does **not** replace the PureDarwin kernel, boot files, system frameworks, user accounts, home directories, or personal wallpaper/accent preferences. A PureDarwin base-system upgrade needs its own tested boot/rollback path; this is not a whole-disk or kernel updater.

New images already include the updater. The one-time bootstrap is only needed on images built before it was added.


### Software Update in Settings

The Darwin edition now uses PureDarwin's native AppKit **Settings** application. Its **Software Update** pane checks the latest successfully built CitronOS Darwin release on GitHub, shows the installed build and update status, and offers an **Install Update** action. Installing asks for administrator authorization using PureDarwin's existing SecurityAgent flow; the privileged helper is restricted to one fixed updater command and never accepts a command or path from the UI.

The update installs the CitronOS theme, wallpaper, edition metadata, updater, the native MenuBar brand mark and Liquid Glass Control Center, the patched Dock with its Applications tile, and the patched Settings app plus its two authorization-helper executables. The pane reads real progress written by the updater. Modified files remain in place and the new copy is saved beside them. The PureDarwin kernel and boot files remain outside this update channel.

An existing image built before the native pane was added needs the one-time updater bootstrap, followed by one terminal update to install the new Settings binaries:

```sh
curl -fsSL https://raw.githubusercontent.com/MobiLaunch/GoldenApple/darwin/citronos/distro/darwin/install-updater.sh | sudo sh
sudo citronos-update install
```

After the first update, open **Settings → Software Update** for future checks and installs. Images built by the current CI workflow include the native pane and updater from first boot.

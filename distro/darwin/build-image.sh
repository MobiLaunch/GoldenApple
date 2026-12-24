#!/usr/bin/env bash
set -Eeuo pipefail

readonly RELEASE_TAG="v2026.12.1"
readonly RELEASE_VERSION="2026.12.1"
readonly IMAGE_NAME="puredarwin-wayland-2026.12.1.20261218.1115.111aea1-x86_64.img.zst"
readonly IMAGE_SHA256="f5fa46c6b9d020dc620112a17ca6a8884155ef7126f69f01c43343f9d4d598a7"
readonly RELEASE_BASE="https://github.com/PureDarwin/PureDarwin/releases/download/$RELEASE_TAG"
readonly EXPECTED_UPSTREAM_COMMIT="111aea1a549e8a7df05f2bad6e38790393281016"
readonly CLUB_SODA_GIT_BLOB_SHA1="a859707febc29c9d75434826174cfe6bcc4644f2"

script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
repo_root="$(cd -- "$script_dir/../.." && pwd)"
theme_plist="$script_dir/theme/Default.theme/Info.plist"
wallpaper_source="$repo_root/themes/wallpapers/club-soda.jpg"
menu_mark="$script_dir/assets/citronos-menu-mark.svg"
allowed_signers="$script_dir/vendor/puredarwin-allowed_signers"

output_dir="$repo_root/out/darwin"
work_dir=""
keep_raw=0
native_settings_dir=""
native_dock_dir=""
native_menubar_dir=""

usage() {
  cat <<'EOF'
Usage: sudo bash distro/darwin/build-image.sh [options]

Builds a CitronOS Darwin disk image from the pinned, signed PureDarwin
2026.12.1 Wayland release. The upstream image is never modified in place.

Options:
  --output-dir DIR  Directory for the finished image and manifest.
  --work-dir DIR    Retain downloads and intermediate images in DIR.
  --native-settings-dir DIR  Optional compiled PureDarwin Settings.app package output.
  --native-dock-dir DIR      Optional compiled PureDarwin Dock.app package output.
  --native-menubar-dir DIR   Optional compiled PureDarwin MenuBar.app package output.
  --keep-raw        Keep the uncompressed output .img beside the .img.zst.
  -h, --help        Show this help.

The build requires Linux, root privileges, curl, ssh-keygen, sha256sum,
zstd, python3, rsvg-convert, losetup, udevadm, blkid and the ext4 mount utilities.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir)
      [[ $# -ge 2 ]] || { echo "error: --output-dir needs a path" >&2; exit 2; }
      output_dir="$2"
      shift 2
      ;;
    --work-dir)
      [[ $# -ge 2 ]] || { echo "error: --work-dir needs a path" >&2; exit 2; }
      work_dir="$2"
      shift 2
      ;;
    --native-settings-dir)
      [[ $# -ge 2 ]] || { echo "error: --native-settings-dir needs a path" >&2; exit 2; }
      native_settings_dir="$2"
      shift 2
      ;;
    --native-dock-dir)
      [[ $# -ge 2 ]] || { echo "error: --native-dock-dir needs a path" >&2; exit 2; }
      native_dock_dir="$2"
      shift 2
      ;;
    --native-menubar-dir)
      [[ $# -ge 2 ]] || { echo "error: --native-menubar-dir needs a path" >&2; exit 2; }
      native_menubar_dir="$2"
      shift 2
      ;;
    --keep-raw)
      keep_raw=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      usage >&2
      exit 2
      ;;
  esac
done

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "error: image patching requires a Linux host" >&2
  exit 1
fi
if [[ "$(id -u)" -ne 0 ]]; then
  echo "error: run this script with sudo; it needs loop devices and an ext4 mount" >&2
  exit 1
fi

for command_name in curl ssh-keygen sha256sum zstd python3 rsvg-convert losetup udevadm blkid mount umount sync; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "error: required command not found: $command_name" >&2
    exit 1
  }
done

if [[ ! -f "$theme_plist" || ! -f "$allowed_signers" || ! -f "$wallpaper_source" || ! -f "$menu_mark" ]]; then
  echo "error: required theme, Club Soda wallpaper, CitronOS menu mark, or pinned PureDarwin signing key is missing" >&2
  exit 1
fi

python3 -I -c 'import plistlib,sys; plistlib.load(open(sys.argv[1],"rb")); print("CitronOS AppKit theme plist: OK")' "$theme_plist"
python3 -I - "$wallpaper_source" "$CLUB_SODA_GIT_BLOB_SHA1" <<'PY'
import hashlib
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
expected = sys.argv[2]
data = path.read_bytes()
git_object = b"blob " + str(len(data)).encode("ascii") + bytes([0]) + data
actual = hashlib.sha1(git_object).hexdigest()
if actual != expected:
    raise SystemExit(f"Club Soda wallpaper Git blob mismatch: expected {expected}, got {actual}")
print("CitronOS Club Soda wallpaper: pinned Git blob verified")
PY

mkdir -p "$output_dir"
output_dir="$(cd -- "$output_dir" && pwd)"

work_dir_created=0
if [[ -z "$work_dir" ]]; then
  work_dir="$(mktemp -d /tmp/citronos-darwin-build.XXXXXX)"
  work_dir_created=1
else
  mkdir -p "$work_dir"
  work_dir="$(cd -- "$work_dir" && pwd)"
fi

download_dir="$work_dir/upstream"
mkdir -p "$download_dir"

loop_device=""
mount_point=""
mounted=0

cleanup() {
  local status=$?
  set +e
  if [[ "$mounted" -eq 1 && -n "$mount_point" ]]; then
    umount "$mount_point"
  fi
  if [[ -n "$loop_device" ]]; then
    losetup -d "$loop_device"
  fi
  if [[ "$work_dir_created" -eq 1 ]]; then
    rm -rf "$work_dir"
  fi
  exit "$status"
}
trap cleanup EXIT

download() {
  local name="$1"
  local url="$2"
  local destination="$download_dir/$name"
  if [[ ! -s "$destination" ]]; then
    echo "Downloading $name"
    curl --fail --location --retry 3 --retry-delay 2 --silent --show-error "$url" -o "$destination"
  fi
}

download "$IMAGE_NAME" "$RELEASE_BASE/$IMAGE_NAME"
download "SHA256SUMS" "$RELEASE_BASE/SHA256SUMS"
download "SHA256SUMS.sig" "$RELEASE_BASE/SHA256SUMS.sig"

echo "Verifying PureDarwin release signature"
ssh-keygen -Y verify \
  -n puredarwin-release \
  -f "$allowed_signers" \
  -I release@puredarwin.org \
  -s "$download_dir/SHA256SUMS.sig" < "$download_dir/SHA256SUMS"

echo "Verifying the pinned official Wayland image checksum"
actual_sha="$(sha256sum "$download_dir/$IMAGE_NAME" | cut -d ' ' -f 1)"
if [[ "$actual_sha" != "$IMAGE_SHA256" ]]; then
  echo "error: upstream image SHA-256 mismatch" >&2
  echo "expected: $IMAGE_SHA256" >&2
  echo "actual:   $actual_sha" >&2
  exit 1
fi
(
  cd "$download_dir"
  sha256sum --check --ignore-missing SHA256SUMS
)

base_image="$work_dir/puredarwin-base.img"
raw_image="$output_dir/CitronOS-Club-Soda-4.0-Darwin-$RELEASE_VERSION-x86_64.img"
compressed_image="$raw_image.zst"
manifest="$output_dir/build-manifest.json"
capability_report="$output_dir/platform-capabilities.json"

echo "Unpacking the signed upstream disk image"
zstd --decompress --stdout -- "$download_dir/$IMAGE_NAME" > "$base_image"

echo "Creating a separate CitronOS image copy"
cp --reflink=auto --sparse=always "$base_image" "$raw_image"

loop_device="$(losetup --find --show --partscan "$raw_image")"
udevadm settle --timeout=10 || true

root_partition="$(printf '%sp2' "$loop_device")"
if [[ ! -b "$root_partition" ]]; then
  echo "error: root partition was not exposed by losetup: $root_partition" >&2
  echo "The pinned PureDarwin image is expected to have an EFI partition 1 and ext4 root partition 2." >&2
  sfdisk --dump "$raw_image" >&2 || true
  exit 1
fi

root_type="$(blkid -s TYPE -o value "$root_partition")"
if [[ "$root_type" != "ext4" ]]; then
  echo "error: expected an ext4 root partition, found: $root_type" >&2
  exit 1
fi

mount_point="$work_dir/root"
mkdir -p "$mount_point"
mount -t ext4 -o rw "$root_partition" "$mount_point"
mounted=1

# PureDarwin searches ~/Library/Themes, /Library/Themes, then
# /System/Library/Themes. This system-wide overlay wins without replacing
# the upstream file in /System.
stock_theme="$mount_point/System/Library/Themes/Default.plist"
if [[ ! -f "$stock_theme" ]]; then
  echo "error: expected PureDarwin AppKit theme is missing: $stock_theme" >&2
  exit 1
fi

theme_destination="$mount_point/Library/Themes/Default.theme/Info.plist"
mkdir -p "$(dirname "$theme_destination")"
if [[ -e "$theme_destination" ]]; then
  if ! cmp -s "$theme_plist" "$theme_destination"; then
    echo "error: base image already has a different /Library Citron theme; refusing to overwrite it" >&2
    exit 1
  fi
else
  install -m 0644 "$theme_plist" "$theme_destination"
fi

# Ship the original, credited Club Soda artwork as a native desktop picture.
# PureDarwin's loginwindow and Dock read each account's org.puredarwin.Dock
# preferences; this helper fills only missing wallpaper/accent keys.
desktop_pictures="$mount_point/System/Library/Desktop Pictures"
mkdir -p "$desktop_pictures"
wallpaper_destination="$desktop_pictures/Club Soda.jpg"
if [[ -e "$wallpaper_destination" ]]; then
  if ! cmp -s "$wallpaper_source" "$wallpaper_destination"; then
    echo "error: base image already contains a different Club Soda.jpg; refusing to overwrite it" >&2
    exit 1
  fi
else
  install -m 0644 "$wallpaper_source" "$wallpaper_destination"
fi

# Give the native PureDarwin menu bar and its About panel CitronOS identity.
bash "$script_dir/install-branding.sh" --root "$mount_point" --mark "$menu_mark"
python3 -I "$script_dir/configure-first-boot.py" --root "$mount_point"
install -d -m 0755 "$mount_point/usr/local/libexec" "$mount_point/usr/local/bin"
install -m 0755 "$script_dir/update-agent.py" "$mount_point/usr/local/libexec/citronos-darwin-update.py"
install -m 0755 "$script_dir/citronos-update" "$mount_point/usr/local/bin/citronos-update"

if [[ -n "$native_settings_dir" ]]; then
  [[ -d "$native_settings_dir" ]] || { echo "error: native Settings output directory does not exist" >&2; exit 1; }
  native_settings_dir="$(cd -- "$native_settings_dir" && pwd)"
  native_files=(
    "Applications/Settings.app/Contents/MacOS/Settings"
    "Applications/.PDSettings.app/Contents/MacOS/pdsettings"
    "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system"
  )
  for relative in "${native_files[@]}"; do
    [[ -f "$native_settings_dir/$relative" ]] || { echo "error: native Settings output is missing $relative" >&2; exit 1; }
    install -D -m 0755 "$native_settings_dir/$relative" "$mount_point/$relative"
  done
fi
if [[ -n "$native_dock_dir" ]]; then
  [[ -d "$native_dock_dir" ]] || { echo "error: native Dock output directory does not exist" >&2; exit 1; }
  native_dock_dir="$(cd -- "$native_dock_dir" && pwd)"
  dock_executable="System/Library/CoreServices/Dock.app/Contents/MacOS/Dock"
  dock_icon="System/Library/CoreServices/Dock.app/Contents/Resources/applications.png"
  [[ -f "$native_dock_dir/$dock_executable" ]] || {
    echo "error: native Dock executable is missing: $native_dock_dir/$dock_executable" >&2; exit 1;
  }
  [[ -f "$native_dock_dir/$dock_icon" ]] || {
    echo "error: native Dock Applications icon is missing: $native_dock_dir/$dock_icon" >&2; exit 1;
  }
  install -D -m 0755 "$native_dock_dir/$dock_executable" "$mount_point/$dock_executable"
  install -D -m 0644 "$native_dock_dir/$dock_icon" "$mount_point/$dock_icon"
fi
if [[ -n "$native_menubar_dir" ]]; then
  [[ -d "$native_menubar_dir" ]] || { echo "error: native MenuBar output directory does not exist" >&2; exit 1; }
  native_menubar_dir="$(cd -- "$native_menubar_dir" && pwd)"
  menubar_executable="System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar"
  menubar_resources="System/Library/CoreServices/MenuBar.app/Contents/Resources"
  [[ -f "$native_menubar_dir/$menubar_executable" ]] || { echo "error: native MenuBar executable is missing: $native_menubar_dir/$menubar_executable" >&2; exit 1; }
  for icon in control-center.png control-center@2x.png; do
    [[ -s "$native_menubar_dir/$menubar_resources/$icon" ]] || {
      echo "error: native MenuBar Control Center icon is missing: $native_menubar_dir/$menubar_resources/$icon" >&2; exit 1;
    }
    install -D -m 0644 "$native_menubar_dir/$menubar_resources/$icon" "$mount_point/$menubar_resources/$icon"
  done
  install -D -m 0755 "$native_menubar_dir/$menubar_executable" "$mount_point/$menubar_executable"
fi

metadata_dir="$mount_point/Library/Application Support/CitronOS"
mkdir -p "$metadata_dir"
cat > "$metadata_dir/Edition.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Name</key><string>CitronOS</string>
  <key>Release</key><string>Club Soda</string>
  <key>Version</key><string>4.0</string>
  <key>Edition</key><string>Darwin</string>
  <key>BaseSystem</key><string>PureDarwin</string>
  <key>BaseRelease</key><string>2026.12.1</string>
</dict>
</plist>
PLIST
chmod 0644 "$metadata_dir/Edition.plist"

build_commit="$(printenv CITRONOS_BUILD_COMMIT || printf unknown)"
build_branch="$(printenv CITRONOS_BUILD_BRANCH || printf local)"
cat > "$mount_point/etc/citronos-darwin-release" <<EOF
NAME=CitronOS
PRETTY_NAME="CitronOS Club Soda 4.0 (Darwin Edition)"
EDITION=darwin
VERSION=4.0
CODENAME="Club Soda"
BASE=PureDarwin
BASE_VERSION=$RELEASE_VERSION
BASE_COMMIT=$EXPECTED_UPSTREAM_COMMIT
CITRONOS_COMMIT=$build_commit
CITRONOS_BRANCH=$build_branch
EOF
chmod 0644 "$mount_point/etc/citronos-darwin-release"
python3 -I "$script_dir/record-installed-state.py" --root "$mount_point" --version "4.0" --commit "$build_commit" --branch "$build_branch"

# Capture the real capabilities present in the mounted target image. The probe
# reads metadata and paths only; it never executes binaries from the image.
python3 -I "$script_dir/platform_adapters/probe.py" --root "$mount_point" > "$capability_report"
python3 -I - "$capability_report" <<'PY'
import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
report = json.loads(path.read_text(encoding="utf-8"))
if not report.get("target_system_version"):
    raise SystemExit("The mounted image did not expose SystemVersion.plist to the capability probe.")
# Do not leak the temporary build mount path into a published artifact.
report.pop("target_root", None)
path.write_text(json.dumps(report, indent=2, sort_keys=True) + chr(10), encoding="utf-8")
PY
sync
umount "$mount_point"
mounted=0
losetup -d "$loop_device"
loop_device=""

echo "Compressing the finished CitronOS disk image"
zstd --threads=0 --ultra -10 --long --force "$raw_image" -o "$compressed_image"
output_sha="$(sha256sum "$compressed_image" | cut -d ' ' -f 1)"
printf '%s  %s\n' "$output_sha" "$(basename "$compressed_image")" > "$compressed_image.sha256"

theme_sha="$(sha256sum "$theme_plist" | cut -d ' ' -f 1)"
python3 - "$manifest" "$compressed_image" "$output_sha" "$theme_sha" "$native_dock_dir" "$native_menubar_dir" "$capability_report" <<'PY'
import json
import os
import sys

manifest, image, image_sha, theme_sha, native_dock_dir, native_menubar_dir, capability_report = sys.argv[1:]
data = {
    "distribution": "CitronOS Club Soda 4.0 Darwin Edition",
    "architecture": "x86_64",
    "upstream": {
        "project": "PureDarwin",
        "release": "2026.12.1",
        "commit": "111aea1a549e8a7df05f2bad6e38790393281016",
        "image": "puredarwin-wayland-2026.12.1.20261218.1115.111aea1-x86_64.img.zst",
        "image_sha256": "f5fa46c6b9d020dc620112a17ca6a8884155ef7126f69f01c43343f9d4d598a7",
        "signature_verified": True,
    },
    "citronos": {
        "version": "4.0",
        "codename": "Club Soda",
        "edition": "Darwin",
        "theme": "Library/Themes/Default.theme/Info.plist",
        "theme_sha256": theme_sha,
        "wallpaper": "System/Library/Desktop Pictures/Club Soda.jpg",
        "wallpaper_git_blob_sha1": "a859707febc29c9d75434826174cfe6bcc4644f2",
        "first_login_defaults": {
            "desktop_picture": "Club Soda",
            "appearance_accent": "citron-green",
            "only_fill_missing_preferences": True,
        },
    },
    "build": {"branch": os.environ.get("CITRONOS_BUILD_BRANCH", "local"), "commit": os.environ.get("CITRONOS_BUILD_COMMIT", "unknown")},
    "artifact": {
        "filename": os.path.basename(image),
        "sha256": image_sha,
    },
}
data["citronos"]["native_shell"] = {
    "menu_bar_mark": "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
}
if native_dock_dir:
    data["citronos"]["native_shell"]["dock_applications_tile"] = "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png"
if native_menubar_dir:
    data["citronos"]["native_shell"]["native_menu_bar"] = "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar"
    data["citronos"]["native_shell"]["control_center_icons"] = [
        "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center.png",
        "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center@2x.png",
    ]

with open(capability_report, "r", encoding="utf-8") as stream:
    capabilities = json.load(stream)
data["platform_capabilities"] = {
    "report": os.path.basename(capability_report),
    "schema_version": capabilities.get("schema_version"),
    "target_system_version": capabilities.get("target_system_version"),
    "detected_frameworks": sorted(
        name for name, value in capabilities.get("frameworks", {}).items() if value.get("present")
    ),
    "detected_commands": sorted(
        name for name, value in capabilities.get("commands", {}).items() if value.get("present")
    ),
}

with open(manifest, "w", encoding="utf-8") as stream:
    json.dump(data, stream, indent=2, sort_keys=True)
    stream.write("\n")
PY

if [[ "$keep_raw" -ne 1 ]]; then
  rm -f "$raw_image"
fi

echo
echo "CitronOS Darwin image built successfully:"
echo "  Image:    $compressed_image"
echo "  SHA-256:  $output_sha"
echo "  Manifest: $manifest"
echo "  Platform: $capability_report"
echo
echo "Included: CitronOS AppKit theme, Club Soda wallpaper, native MenuBar branding, and non-destructive first-login appearance defaults."
if [[ -n "$native_dock_dir" ]]; then echo "Included: native Dock Applications launcher."; fi
if [[ -n "$native_menubar_dir" ]]; then echo "Included: native MenuBar with shared Liquid Glass popovers."; fi
echo "The native desktop shell and first-party application ports remain in development."

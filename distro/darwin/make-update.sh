#!/usr/bin/env bash
set -Eeuo pipefail
script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
repo_root="$(cd -- "$script_dir/../.." && pwd)"
version="4.0"; branch="darwin/citronos"; commit=""; tag_prefix="darwin-edge"; output_dir="$repo_root/out/darwin-update"; native_settings_dir=""; native_dock_dir=""; native_menubar_dir=""
usage(){ echo "Usage: bash distro/darwin/make-update.sh --commit SHA [--tag-prefix darwin-edge|darwin-native] [--native-settings-dir DIR] [--native-dock-dir DIR] [--native-menubar-dir DIR] [--branch NAME] [--version VERSION] [--output-dir DIR]"; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --commit) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; commit="$2"; shift 2 ;;
    --branch) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; branch="$2"; shift 2 ;;
    --version) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; version="$2"; shift 2 ;;
    --output-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; output_dir="$2"; shift 2 ;;
    --native-settings-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; native_settings_dir="$2"; shift 2 ;;
    --native-dock-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; native_dock_dir="$2"; shift 2 ;;
    --native-menubar-dir) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; native_menubar_dir="$2"; shift 2 ;;
    --tag-prefix) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; tag_prefix="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "A full 40-character Git SHA is required." >&2; exit 1; }
[[ "$branch" == "darwin/citronos" ]] || { echo "Only darwin/citronos updates may be published." >&2; exit 1; }
[[ "$version" =~ ^[0-9A-Za-z.-]{1,40}$ ]] || { echo "Invalid version." >&2; exit 1; }

[[ "$tag_prefix" == "darwin-edge" || "$tag_prefix" == "darwin-native" ]] || { echo "Tag prefix must be darwin-edge or darwin-native." >&2; exit 1; }
if [[ "$tag_prefix" == "darwin-edge" && ( -n "$native_settings_dir" || -n "$native_dock_dir" ) ]]; then
  echo "The darwin-edge compatibility bundle must not contain native application payloads." >&2
  exit 1
fi
native_files=(
  "Applications/Settings.app/Contents/MacOS/Settings"
  "Applications/.PDSettings.app/Contents/MacOS/pdsettings"
  "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system"
)
if [[ "$tag_prefix" == "darwin-native" && -z "$native_settings_dir" ]]; then
  echo "The darwin-native bundle requires the compiled Settings app output." >&2
  exit 1
fi
if [[ "$tag_prefix" == "darwin-native" && -z "$native_dock_dir" ]]; then
  echo "The darwin-native bundle requires the compiled Dock output." >&2
  exit 1
fi
if [[ "$tag_prefix" == "darwin-native" && -z "$native_menubar_dir" ]]; then
  echo "The darwin-native bundle requires the compiled MenuBar output." >&2
  exit 1
fi
native_dock_files=(
  "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock"
  "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png"
)
if [[ -n "$native_dock_dir" ]]; then
  [[ -d "$native_dock_dir" ]] || { echo "Native Dock output directory does not exist." >&2; exit 1; }
  native_dock_dir="$(cd -- "$native_dock_dir" && pwd)"
  for relative in "${native_dock_files[@]}"; do
    [[ -f "$native_dock_dir/$relative" ]] || { echo "Native Dock build is missing: $relative" >&2; exit 1; }
  done
fi
if [[ -n "$native_menubar_dir" ]]; then
  [[ -d "$native_menubar_dir" ]] || { echo "Native MenuBar output directory does not exist." >&2; exit 1; }
  native_menubar_dir="$(cd -- "$native_menubar_dir" && pwd)"
  menubar_executable="System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar"
  menubar_resources="System/Library/CoreServices/MenuBar.app/Contents/Resources"
  [[ -f "$native_menubar_dir/$menubar_executable" ]] || { echo "Native MenuBar build is missing: $menubar_executable" >&2; exit 1; }
  for icon in control-center.png control-center@2x.png; do
    [[ -s "$native_menubar_dir/$menubar_resources/$icon" ]] || { echo "Native MenuBar build is missing: $menubar_resources/$icon" >&2; exit 1; }
  done
fi
if [[ "$tag_prefix" == "darwin-native" ]]; then
  [[ -s "$script_dir/assets/citronos-menu-mark.svg" ]] || { echo "CitronOS menu mark is missing." >&2; exit 1; }
  command -v rsvg-convert >/dev/null 2>&1 || { echo "rsvg-convert (librsvg2-bin) is required for native updates." >&2; exit 1; }
fi
if [[ -n "$native_settings_dir" ]]; then
  [[ -d "$native_settings_dir" ]] || { echo "Native Settings output directory does not exist." >&2; exit 1; }
  native_settings_dir="$(cd -- "$native_settings_dir" && pwd)"
  for relative in "${native_files[@]}"; do
    [[ -f "$native_settings_dir/$relative" ]] || { echo "Native Settings build is missing: $relative" >&2; exit 1; }
  done
fi
for file in "$script_dir/theme/Default.theme/Info.plist" "$repo_root/themes/wallpapers/club-soda.jpg" "$script_dir/update-agent.py" "$script_dir/citronos-update"; do
  [[ -s "$file" ]] || { echo "Missing update file: $file" >&2; exit 1; }
done
mkdir -p "$output_dir"; output_dir="$(cd -- "$output_dir" && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
root="$work/root"
mkdir -p "$root/Library/Themes/Default.theme" "$root/System/Library/Desktop Pictures" \
 "$root/Library/Application Support/CitronOS" "$root/etc" "$root/usr/local/libexec" "$root/usr/local/bin" \
 "$root/System/Library/CoreServices/MenuBar.app/Contents/Resources"
if [[ -n "$native_settings_dir" ]]; then
  for relative in "${native_files[@]}"; do install -D -m 0755 "$native_settings_dir/$relative" "$root/$relative"; done
fi
if [[ -n "$native_dock_dir" ]]; then
  install -D -m 0755 "$native_dock_dir/System/Library/CoreServices/Dock.app/Contents/MacOS/Dock" "$root/System/Library/CoreServices/Dock.app/Contents/MacOS/Dock"
  install -D -m 0644 "$native_dock_dir/System/Library/CoreServices/Dock.app/Contents/Resources/applications.png" "$root/System/Library/CoreServices/Dock.app/Contents/Resources/applications.png"
fi
if [[ -n "$native_menubar_dir" ]]; then
  install -D -m 0755 "$native_menubar_dir/System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar" "$root/System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar"
  for icon in control-center.png control-center@2x.png; do
    install -D -m 0644 "$native_menubar_dir/System/Library/CoreServices/MenuBar.app/Contents/Resources/$icon" "$root/System/Library/CoreServices/MenuBar.app/Contents/Resources/$icon"
  done
fi
if [[ "$tag_prefix" == "darwin-native" ]]; then
  resources="$root/System/Library/CoreServices/MenuBar.app/Contents/Resources"
  rsvg-convert -w 16 -h 16 "$script_dir/assets/citronos-menu-mark.svg" -o "$resources/beak.png"
  rsvg-convert -w 32 -h 32 "$script_dir/assets/citronos-menu-mark.svg" -o "$resources/beak@2x.png"
  rsvg-convert -w 192 -h 192 --keep-aspect-ratio "$script_dir/assets/citronos-menu-mark.svg" -o "$resources/beak-large.png"
fi
install -m 0644 "$script_dir/theme/Default.theme/Info.plist" "$root/Library/Themes/Default.theme/Info.plist"
install -m 0644 "$repo_root/themes/wallpapers/club-soda.jpg" "$root/System/Library/Desktop Pictures/Club Soda.jpg"
install -m 0755 "$script_dir/update-agent.py" "$root/usr/local/libexec/citronos-darwin-update.py"
install -m 0755 "$script_dir/citronos-update" "$root/usr/local/bin/citronos-update"
cat > "$root/Library/Application Support/CitronOS/Edition.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Name</key><string>CitronOS</string><key>Release</key><string>Club Soda</string>
<key>Version</key><string>4.0</string><key>Edition</key><string>Darwin</string>
<key>BaseSystem</key><string>PureDarwin</string><key>BaseRelease</key><string>2026.12.1</string>
</dict></plist>
PLIST
cat > "$root/etc/citronos-darwin-release" <<EOF
NAME=CitronOS
PRETTY_NAME="CitronOS Club Soda $version (Darwin Edition)"
EDITION=darwin
VERSION=$version
CODENAME="Club Soda"
BASE=PureDarwin
BASE_VERSION=2026.12.1
BASE_COMMIT=111aea1a549e8a7df05f2bad6e38790393281016
CITRONOS_COMMIT=$commit
CITRONOS_BRANCH=$branch
EOF
chmod 0644 "$root/Library/Application Support/CitronOS/Edition.plist" "$root/etc/citronos-darwin-release"
short="$(printf '%s' "$commit" | cut -c1-12)"
archive="$output_dir/citronos-darwin-update-$short.tar.gz"
manifest="$output_dir/citronos-darwin-update-$short.json"
python3 - "$root" "$archive" "$manifest" "$version" "$branch" "$commit" "$tag_prefix" <<'PY'
import hashlib,json,pathlib,sys,tarfile
root,archive,manifest,version,branch,commit,tag_prefix=sys.argv[1:8]; root=pathlib.Path(root); files=[]
for p in sorted(x for x in root.rglob("*") if x.is_file()):
 rel=p.relative_to(root).as_posix(); mode=0o755 if rel in ("usr/local/libexec/citronos-darwin-update.py","usr/local/bin/citronos-update","Applications/Settings.app/Contents/MacOS/Settings","Applications/.PDSettings.app/Contents/MacOS/pdsettings","Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system","System/Library/CoreServices/Dock.app/Contents/MacOS/Dock","System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar") else 0o644
 data=p.read_bytes(); files.append({"path":rel,"sha256":hashlib.sha256(data).hexdigest(),"size":len(data),"mode":mode})
with tarfile.open(archive,"w:gz",format=tarfile.PAX_FORMAT) as tar:
 for item in files:
  p=root/item["path"]; info=tar.gettarinfo(str(p),arcname=item["path"]); info.uid=info.gid=0; info.uname=info.gname="root"; info.mtime=0
  with p.open("rb") as stream: tar.addfile(info,stream)
digest=hashlib.sha256(pathlib.Path(archive).read_bytes()).hexdigest()
record={"format":1,"product":"CitronOS Darwin","repository":"MobiLaunch/GoldenApple","branch":branch,
 "version":version,"commit":commit,"tag":tag_prefix+"-"+commit[:12],"bundle":pathlib.Path(archive).name,
 "bundle_sha256":digest,"files":files}
pathlib.Path(manifest).write_text(json.dumps(record,indent=2,sort_keys=True)+"\n",encoding="utf-8")
PY
echo "Created $archive and $manifest"

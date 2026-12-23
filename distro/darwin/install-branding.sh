#!/usr/bin/env bash
set -Eeuo pipefail

root=""
mark=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --root) [[ $# -ge 2 ]] || exit 2; root="$2"; shift 2 ;;
    --mark) [[ $# -ge 2 ]] || exit 2; mark="$2"; shift 2 ;;
    -h|--help) echo "Usage: install-branding.sh --root IMAGE_ROOT --mark citronos-mark.svg"; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
[[ -d "$root" && -f "$mark" ]] || { echo "Image root and CitronOS mark are required." >&2; exit 1; }
command -v rsvg-convert >/dev/null 2>&1 || { echo "rsvg-convert (librsvg2-bin) is required." >&2; exit 1; }

resources="$root/System/Library/CoreServices/MenuBar.app/Contents/Resources"
[[ -d "$resources" && ! -L "$resources" ]] || { echo "PureDarwin MenuBar resources are missing or unsafe: $resources" >&2; exit 1; }
for name in beak.png beak@2x.png beak-large.png; do
  [[ -f "$resources/$name" && ! -L "$resources/$name" ]] || { echo "Expected upstream MenuBar resource is missing or unsafe: $name" >&2; exit 1; }
done

temporary="$(mktemp -d "$resources/.citronos-branding.XXXXXX")"
cleanup() { rm -rf "$temporary"; }
trap cleanup EXIT
rsvg-convert -w 16 -h 16 "$mark" -o "$temporary/beak.png"
rsvg-convert -w 32 -h 32 "$mark" -o "$temporary/beak@2x.png"
rsvg-convert -w 192 -h 192 --keep-aspect-ratio "$mark" -o "$temporary/beak-large.png"
for name in beak.png beak@2x.png beak-large.png; do
  [[ -s "$temporary/$name" ]] || { echo "CitronOS mark rendering failed: $name" >&2; exit 1; }
  install -m 0644 "$temporary/$name" "$resources/$name"
done
echo "Installed CitronOS branding in the native PureDarwin menu bar and About panel."

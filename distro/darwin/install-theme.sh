#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage: install-theme.sh [--user | --system]

  --user    Install for the current account (default).
  --system  Install for all accounts under /Library/Themes (requires root).

The installer validates the theme plist and keeps a timestamped backup of an
existing Default.theme before installing the CitronOS theme.
EOF
}

mode="user"
case "${1:-}" in
  "") ;;
  --user) mode="user" ;;
  --system) mode="system" ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source_theme="$script_dir/theme/Default.theme"
plist="$source_theme/Info.plist"

if [[ ! -f "$plist" ]]; then
  printf 'error: theme plist not found: %s\n' "$plist" >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 is required to validate Info.plist" >&2
  exit 1
fi

python3 -I -c 'import plistlib,sys; plistlib.load(open(sys.argv[1],"rb")); print("CitronOS theme plist: OK")' "$plist"

if [[ "$mode" == "system" ]]; then
  if [[ "$(id -u)" -ne 0 ]]; then
    echo "error: --system requires root; rerun with sudo" >&2
    exit 1
  fi
  theme_root="/Library/Themes"
else
  if [[ -z "${HOME:-}" ]]; then
    echo "error: HOME is not set" >&2
    exit 1
  fi
  theme_root="$HOME/Library/Themes"
fi

destination="$theme_root/Default.theme"
mkdir -p "$theme_root"

# Stage on the destination filesystem so the final rename is atomic.
staging="$(mktemp -d "$theme_root/.citronos-theme.XXXXXX")"
cleanup() {
  rm -rf "$staging"
}
trap cleanup EXIT

cp -R "$source_theme" "$staging/Default.theme"

if [[ -e "$destination" ]]; then
  stamp="$(date '+%Y%m%d-%H%M%S')"
  backup="$destination.backup-$stamp"
  if [[ -e "$backup" ]]; then
    echo "error: backup already exists: $backup" >&2
    exit 1
  fi
  mv "$destination" "$backup"
  printf 'Previous theme backed up to: %s\n' "$backup"
fi

mv "$staging/Default.theme" "$destination"
printf 'CitronOS theme installed: %s\n' "$destination"
echo "Log out and back in to reload the menu bar, Dock, and Finder."

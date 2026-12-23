#!/bin/sh
# One-time updater bootstrap for images built before CitronOS updates shipped.
set -eu
base="https://raw.githubusercontent.com/MobiLaunch/GoldenApple/darwin/citronos/distro/darwin"
[ "$(uname -s)" = "Darwin" ] || { echo "This installer is for CitronOS Darwin." >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "Run this installer with sudo." >&2; exit 1; }
[ -f /etc/citronos-darwin-release ] || { echo "CitronOS Darwin installation not detected." >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "curl is required." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "Python 3 is required." >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT HUP INT TERM
curl --fail --location --silent --show-error "$base/update-agent.py" -o "$work/update-agent.py"
curl --fail --location --silent --show-error "$base/citronos-update" -o "$work/citronos-update"
/usr/bin/python3 -I -m py_compile "$work/update-agent.py"
mkdir -p /usr/local/libexec /usr/local/bin
install -m 0755 "$work/update-agent.py" /usr/local/libexec/citronos-darwin-update.py
install -m 0755 "$work/citronos-update" /usr/local/bin/citronos-update
echo "CitronOS updater installed. Run: citronos-update check"

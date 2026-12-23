#!/usr/bin/env bash
set -Eeuo pipefail

readonly UPSTREAM_FLAKE="github:PureDarwin/PureDarwin/v2026.12.1"

usage() {
  cat <<'EOF'
Usage: bash distro/darwin/boot-vm.sh IMAGE.img[.zst]

Boots a disposable copy of the CitronOS Darwin image using PureDarwin's
official Nix/QEMU runner. The original image is never modified.

Useful overrides:
  PUREDARWIN_VM_DISPLAY=none
  PUREDARWIN_VM_MEMORY=8192
  PUREDARWIN_VM_SMP=4
EOF
}

if [[ $# -ne 1 || "$1" == "-h" || "$1" == "--help" ]]; then
  usage
  [[ $# -eq 1 ]] && exit 0 || exit 2
fi

source_image="$1"
if [[ ! -f "$source_image" ]]; then
  echo "error: image not found: $source_image" >&2
  exit 1
fi
for command_name in nix zstd; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "error: required command not found: $command_name" >&2
    exit 1
  }
done
if [[ "$(uname -s)" != "Linux" ]]; then
  echo "error: the PureDarwin QEMU runner requires a Linux host" >&2
  exit 1
fi

work_dir="$(mktemp -d /tmp/citronos-darwin-vm.XXXXXX)"
cleanup() {
  local status=$?
  set +e
  rm -rf "$work_dir"
  exit "$status"
}
trap cleanup EXIT

vm_image="$work_dir/pd.img"
if [[ "$source_image" == *.zst ]]; then
  echo "Preparing a disposable VM copy"
  zstd --decompress --stdout -- "$source_image" > "$vm_image"
else
  cp --reflink=auto --sparse=always "$source_image" "$vm_image"
fi

runner="vm"
if [[ -e /dev/kvm && -r /dev/kvm && -w /dev/kvm ]]; then
  runner="kvm"
  echo "Using KVM acceleration"
else
  echo "KVM is unavailable; using QEMU software emulation"
fi

export PUREDARWIN_IMAGE="$vm_image"
nix --extra-experimental-features "nix-command flakes" run "$UPSTREAM_FLAKE#$runner"

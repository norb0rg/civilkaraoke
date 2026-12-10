#!/bin/bash
# Fixes the find_vma warnings from the Hailo driver 4.23.0 on kernel 6.18.
#   sudo ./install.sh         patch, build and install the driver
#   sudo ./install.sh undo    go back to the original driver
# Restart the Pi afterwards: the running driver isn't touched until then.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PATCH=$HERE/hailo-find-vma-lock.patch
SRC=/usr/src/hailo_pci-4.23.0
MOD=hailo_pci/4.23.0
K=$(uname -r)

[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
[ -d "$SRC" ] || { echo "Driver 4.23.0 isn't installed; this fix is only for that version."; exit 1; }

rebuild() { dkms build "$MOD" -k "$K" --force && dkms install "$MOD" -k "$K" --force; }

if [ "${1:-}" = undo ]; then
    patch -d "$SRC" -p1 -R --forward --dry-run < "$PATCH" >/dev/null || { echo "The fix isn't installed."; exit 1; }
    patch -d "$SRC" -p1 -R < "$PATCH"
    rebuild
    echo "Original driver is back. Restart the Pi to use it."
    exit
fi

patch -d "$SRC" -p1 --forward --dry-run < "$PATCH" >/dev/null || { echo "Already installed, or the source has changed. Nothing done."; exit 1; }
patch -d "$SRC" -p1 < "$PATCH"
if ! rebuild; then
    echo "Build failed: putting the original source and driver back."
    patch -d "$SRC" -p1 -R < "$PATCH"
    rebuild
    exit 1
fi
echo "Fixed driver installed. Restart the Pi to use it."

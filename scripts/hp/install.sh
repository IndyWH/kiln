#!/bin/sh
# Installs the helper that holds the cable to the HP (docs/HP.md). The owner runs it: sudo scripts/hp/install.sh
# Safe to run again. To take it all back: sudo scripts/hp/install.sh remove
set -eu
[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
HERE=$(dirname "$(realpath "$0")")
UNIT=kiln-hp-line.service

if [ "${1:-}" = remove ]; then
    systemctl stop "$UNIT" 2>/dev/null || true
    rm -f /etc/systemd/system/kiln-hp-line.service /usr/local/bin/hp /usr/local/lib/kiln-hp/hp-lined
    rmdir /usr/local/lib/kiln-hp 2>/dev/null || true
    systemctl daemon-reload
    echo "Removed. The log in /var/log/kiln-hp and the user kiln-hp stay."
    exit 0
fi

echo "1. Tests"
sudo -u "${SUDO_USER:?run this with sudo, not as root}" python3 -B "$HERE/../../tests/hp/test_hp.py" >/dev/null 2>&1 || {
    echo "The tests failed, so nothing was installed."; exit 1; }

echo "2. The helper, its own user and its service"
getent passwd kiln-hp >/dev/null || useradd --system --no-create-home --home-dir / --shell /usr/bin/nologin kiln-hp
install -d -m 755 /usr/local/lib/kiln-hp
install -m 755 "$HERE/hp-lined" /usr/local/lib/kiln-hp/hp-lined
install -m 755 "$HERE/hp" /usr/local/bin/hp
install -m 644 "$HERE/kiln-hp-line.service" /etc/systemd/system/kiln-hp-line.service
systemctl daemon-reload
systemd-analyze verify "/etc/systemd/system/$UNIT"

echo "3. A first try"
systemctl restart "$UNIT" || true
sleep 2
if systemctl is-active --quiet "$UNIT" && [ -S /run/kiln-hp/line.sock ]; then
    echo "Done. The helper is in place and holds the cable."
else
    systemctl stop "$UNIT" || true
    echo "Installed, but the helper does not hold the cable. Is the cable plugged in? Tell Claude."
    exit 1
fi

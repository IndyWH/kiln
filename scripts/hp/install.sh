#!/bin/sh
# Installs the helper that holds the cable to the HP (docs/HP.md). The owner runs it: sudo scripts/hp/install.sh
# Safe to run again. To take it all back: sudo scripts/hp/install.sh remove
# To let Claude give the HP a new version of GermOS, the owner runs: sudo scripts/hp/install.sh seed FILE
# and to take all of those off the list again: sudo scripts/hp/install.sh unseed
set -eu
[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
HERE=$(dirname "$(realpath "$0")")
UNIT=kiln-hp-line.service
SEEDS=/var/lib/kiln-hp/seeds

if [ "${1:-}" = seed ]; then
    [ "$#" = 2 ] && [ -f "$2" ] || { echo "Which file? sudo $0 seed FILE"; exit 1; }
    install -d -m 755 /var/lib/kiln-hp "$SEEDS"
    new=$(mktemp "$SEEDS/new.XXXXXX")
    trap 'rm -f "$new"' EXIT
    cat "$2" > "$new"
    size=$(stat -c %s "$new")
    [ "$size" -gt 0 ] && [ "$size" -le 1048064 ] || { echo "That file is not a seed: $size bytes."; exit 1; }
    [ "$(head -c 2 "$new")" = MZ ] || { echo "That file is not a seed."; exit 1; }
    sum=$(sha256sum "$new" | cut -d ' ' -f 1)
    chmod 644 "$new"
    mv "$new" "$SEEDS/$sum.efi"
    trap - EXIT
    echo "Claude may now give the HP this version: $sum"
    exit 0
fi

if [ "${1:-}" = unseed ]; then
    rm -f /var/lib/kiln-hp/seeds/*.efi
    echo "Claude may not give the HP any new version now."
    exit 0
fi

if [ "${1:-}" = remove ]; then
    systemctl stop "$UNIT" 2>/dev/null || true
    rm -f /etc/systemd/system/kiln-hp-line.service /usr/local/bin/hp /usr/local/lib/kiln-hp/hp-lined /usr/local/lib/kiln-hp/hp-mcp
    rmdir /usr/local/lib/kiln-hp 2>/dev/null || true
    systemctl daemon-reload
    echo "Removed. The log in /var/log/kiln-hp, the seeds in $SEEDS and the user kiln-hp stay."
    exit 0
fi

[ "$#" = 0 ] || { echo "Not a word I know: $1. Nothing was changed."; exit 1; }

echo "1. Tests"
for test in test_hands test_hp; do
    sudo -u "${SUDO_USER:?run this with sudo, not as root}" python3 -B "$HERE/../../tests/hp/$test.py" >/dev/null 2>&1 || {
        echo "The tests failed, so nothing was installed."; exit 1; }
done

echo "2. The helper, its own user and its service"
getent passwd kiln-hp >/dev/null || useradd --system --no-create-home --home-dir / --shell /usr/bin/nologin kiln-hp
install -d -m 755 /usr/local/lib/kiln-hp
install -m 755 "$HERE/hp-lined" /usr/local/lib/kiln-hp/hp-lined
install -m 755 "$HERE/hp-mcp" /usr/local/lib/kiln-hp/hp-mcp
install -d -m 755 /var/lib/kiln-hp "$SEEDS"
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

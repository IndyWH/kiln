#!/bin/sh
# Kiln v2: installs the safety hooks, the change log, undo, restore and the machine rules.
# The owner runs this by hand, because the guard stops Claude changing these places.
# Run after guard/install.sh, with: sudo sidekick/install.sh   Safe to run again.
set -eu
[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
HERE=$(dirname "$(realpath "$0")")
REPO=$(dirname "$HERE")
OWNER=${SUDO_USER:-indy}
GUARD=/usr/local/lib/kiln-guard
[ -e "$GUARD/kiln_guard.py" ] || { echo "Install the disk guard first."; exit 1; }

echo "1. Tests"
sudo -u "$OWNER" python3 -B "$REPO/tests/sidekick/test_rules.py" >/dev/null 2>&1 || {
    echo "The tests failed, so nothing was installed."; exit 1; }
# A settings file that is not valid JSON stops Claude Code from starting: check before
# anything is installed.
for f in rules-settings.json secrets-settings.json; do
    python3 -m json.tool "$HERE/$f" >/dev/null || { echo "Not valid JSON: $f. Nothing was installed."; exit 1; }
done

echo "2. Hook, undo and restore commands"
install -m 755 "$HERE/kiln_rules.py" "$GUARD/kiln_rules.py"
install -m 755 "$HERE/undo" /usr/local/bin/undo
install -m 755 "$HERE/restore" /usr/local/bin/restore
install -m 755 "$HERE/project" /usr/local/bin/project  # walled project windows: docs/PROJECTS.md
install -m 644 "$REPO/config/kilnprojects.slice" /etc/systemd/system/kilnprojects.slice
install -m 644 "$REPO/config/kilnprojects.nft" "$GUARD/kilnprojects.nft"
systemctl daemon-reload

echo "3. Change log, in /var/log/kiln/changes.log"
install -d -m 2775 -g "$OWNER" /var/log/kiln /var/log/kiln/pending
touch /var/log/kiln/changes.log /var/log/kiln/last-session
chgrp "$OWNER" /var/log/kiln/changes.log /var/log/kiln/last-session
chmod 664 /var/log/kiln/changes.log /var/log/kiln/last-session

echo "4. Snapshots of the home folder"
if ! snapper list-configs | grep -q '^home '; then
    snapper -c home create-config /home
fi
install -m 640 "$REPO/config/snapper/home" /etc/snapper/configs/home
install -m 644 "$REPO/config/snapper/root" /etc/snapper/configs/root  # NUMBER_LIMIT 50-500: see lessons/snapshots.md
systemctl enable --now snapper-cleanup.timer limine-snapper-sync.service

echo "5. Machine rules and hook settings"
install -m 644 "$REPO/policy/CLAUDE.md" /etc/claude-code/CLAUDE.md
install -d -m 755 /etc/claude-code/managed-settings.d
install -m 644 "$HERE/rules-settings.json" /etc/claude-code/managed-settings.d/50-kiln-rules.json
# Claude may not read or change the owner's secrets (17 Nov 2026). The rules hook checks the same list.
install -m 644 "$HERE/secrets-settings.json" /etc/claude-code/managed-settings.d/60-kiln-secrets.json

echo "6. Reading it back"
python3 -m json.tool /etc/claude-code/managed-settings.d/50-kiln-rules.json >/dev/null
python3 -m json.tool /etc/claude-code/managed-settings.d/60-kiln-secrets.json >/dev/null
cmp "$HERE/kiln_rules.py" "$GUARD/kiln_rules.py"
snapper -c home list >/dev/null
sudo -u "$OWNER" sudo -n snapper -c home list >/dev/null
sudo -u "$OWNER" test -w /var/log/kiln/changes.log
python3 "$GUARD/kiln_rules.py" rescue
python3 "$GUARD/kiln_guard.py" status | tail -1
echo "Done. Restart Claude Code so it loads the new hooks and rules."

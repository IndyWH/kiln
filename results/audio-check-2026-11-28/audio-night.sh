#!/bin/bash
# Audio check, night of 28-29 Nov 2026: as things are (twice), then with ananicy-cpp stopped and
# Hyprland back at nice 0. ananicy-cpp is started again at the end, which sets -12 again.
# Kept with the results so the method is on record. Run from the repo folder.
set -u
cd /home/indy/Projects/kiln || exit 1
export KILN_AUDIO_DAY=2026-11-28
restore() { sudo systemctl start ananicy-cpp; echo "ananicy-cpp: $(systemctl is-active ananicy-cpp)"; }
scripts/measure.sh audio now-1
scripts/measure.sh audio now-2
sudo systemctl stop ananicy-cpp
trap restore EXIT
# Stopping ananicy-cpp leaves what it set; put Hyprland's threads back to nice 0 (the 1.1.49 state).
for t in $(ps -L -o tid= -p "$(pgrep -x Hyprland | head -1)"); do sudo renice -n 0 -p "$t" >/dev/null; done
echo "ananicy-cpp: $(systemctl is-active ananicy-cpp); Hyprland nice $(ps -o ni= -C Hyprland | head -1)"
scripts/measure.sh audio no-ananicy

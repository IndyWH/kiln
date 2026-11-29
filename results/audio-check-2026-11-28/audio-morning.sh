#!/bin/bash
# Audio check, morning of 29 Nov 2026: the monitor's DP output, as things are, twice.
# Same method as audio-night.sh. Run from the repo folder.
set -u
cd /home/indy/Projects/kiln || exit 1
export KILN_AUDIO_DAY=2026-11-28
echo "sink: $(pactl get-default-sink)"
scripts/measure.sh audio dp-1
echo "sink: $(pactl get-default-sink)"
scripts/measure.sh audio dp-2
echo "sink: $(pactl get-default-sink)"

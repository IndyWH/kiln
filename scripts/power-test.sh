#!/bin/bash
# power-test.sh: the power test of 1 Jan 2027 (lessons/hardware.md). Each setting twice, in a mixed order, about
# 12 minutes. Only lowers the processor's power limit, at run time, and puts the old one back however it ends.
set -u
R=/sys/class/powercap/intel-rapl:0
long=$(cat $R/constraint_0_power_limit_uw) short=$(cat $R/constraint_1_power_limit_uw)
limit() { echo "$1" | sudo tee $R/constraint_0_power_limit_uw >/dev/null; echo "$2" | sudo tee $R/constraint_1_power_limit_uw >/dev/null; }
trap 'limit $long $short; echo "limits back at $(cat $R/constraint_0_power_limit_uw) and $(cat $R/constraint_1_power_limit_uw)"' EXIT
trap 'exit 1' INT TERM HUP

run() {  # LABEL CPUS WATTS
  [ "$(systemctl is-active kiln-builder.service)" = active ] && { echo "the builder is running: stopped"; exit 1; }
  limit $(($3 * 1000000)) $(($3 * 1000000))
  sleep 15   # the same cool start for each
  bash /home/indy/Projects/kiln/scripts/power-job.sh "$2" "$1"
}
echo "start $(date +%H:%M), load $(cut -d' ' -f1 /proc/loadavg)"
run all-253-a 0-31 253
run all-150-a 0-31 150
run small-253-a 16-31 253
run all-180-a 0-31 180
run all-125-a 0-31 125
run all-125-b 0-31 125
run all-180-b 0-31 180
run small-253-b 16-31 253
run all-150-b 0-31 150
run all-253-b 0-31 253
echo "end $(date +%H:%M)"

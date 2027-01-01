#!/bin/bash
# power-soak.sh: does the heat still hold when the cooler is warm through? (lessons/hardware.md, 1 Jan 2027)
# Six runs of the job on all cores one after another at each limit, about 4 minutes each; then the old limit again.
set -u
R=/sys/class/powercap/intel-rapl:0
long=$(cat $R/constraint_0_power_limit_uw) short=$(cat $R/constraint_1_power_limit_uw)
limit() { echo "$1" | sudo tee $R/constraint_0_power_limit_uw >/dev/null; echo "$2" | sudo tee $R/constraint_1_power_limit_uw >/dev/null; }
trap 'limit $long $short; echo "limits back at $(cat $R/constraint_0_power_limit_uw) and $(cat $R/constraint_1_power_limit_uw)"' EXIT
trap 'exit 1' INT TERM HUP
for watts in 150 180 253; do
  [ "$(systemctl is-active kiln-builder.service)" = active ] && { echo "the builder is running: stopped"; exit 1; }
  limit $((watts * 1000000)) $((watts * 1000000))
  for n in 1 2 3 4 5 6; do bash /home/indy/Projects/kiln/scripts/power-job.sh 0-31 "soak-$watts-$n"; done
  sleep 60
done

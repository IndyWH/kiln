#!/bin/bash
# power-job.sh CPUS LABEL: one run of the power test's job (lessons/hardware.md, 1 Jan 2027).
# Builds three copies of Tenorite at once from nothing, without debug information (with it, one run wrote 150 GB),
# in a sealed unit with no network, on the processors CPUS. Once a second it notes temperature, power and clock.
# Prints one line: label, seconds, hottest second, the heat of its hottest tenth, average, watts, clocks, exit codes.
set -u
W=/home/indy/.cache/kiln-power-test
cpus=${1:?cpus} label=${2:?label}
R=/sys/class/powercap/intel-rapl:0
T=
for h in /sys/class/hwmon/hwmon*; do [ "$(cat "$h/name")" = coretemp ] && T=$h/temp1_input; done
[ -n "$T" ] || { echo "no temperature sensor"; exit 1; }
rm -rf "$W/out/1" "$W/out/2" "$W/out/3" "$W/out/rc1" "$W/out/rc2" "$W/out/rc3"

(while :; do
   echo "$(date +%s.%N) $(cat "$T") $(cat /sys/devices/system/cpu/cpu4/cpufreq/scaling_cur_freq) $(cat /sys/devices/system/cpu/cpu20/cpufreq/scaling_cur_freq)"
   sleep 1
 done) > "$W/out/$label.samples" &
watch=$!
trap 'kill $watch 2>/dev/null' EXIT

e0=$(sudo cat $R/energy_uj) s=$(date +%s.%N)
sudo systemd-run --quiet --wait --pipe --collect --unit=kiln-power-job --uid=indy --gid=indy \
  -p AllowedCPUs="$cpus" -p Nice=10 -p CPUWeight=20 -p MemoryMax=60G \
  -p NoNewPrivileges=yes -p CapabilityBoundingSet= -p ProtectSystem=strict -p ProtectHome=tmpfs \
  -p PrivateTmp=yes -p PrivateDevices=yes -p PrivateNetwork=yes -p BindPaths="$W" \
  --setenv=CARGO_HOME="$W/cargo" --setenv=CARGO_NET_OFFLINE=true --setenv=CARGO_PROFILE_DEV_DEBUG=0 --setenv=CARGO_INCREMENTAL=0 --setenv=HOME="$W/out" --setenv=PATH=/usr/bin \
  /usr/bin/bash -c "for i in 1 2 3; do (cd $W/t\$i && CARGO_TARGET_DIR=$W/out/\$i cargo build --workspace -q > $W/out/log\$i 2>&1; echo \$? > $W/out/rc\$i) & done; wait"
e=$(date +%s.%N) e1=$(sudo cat $R/energy_uj)
kill $watch

max=$(cat $R/max_energy_range_uj)
awk -v l="$label" -v s="$s" -v e="$e" -v a="$e0" -v b="$e1" -v m="$max" -v rc="$(cat "$W"/out/rc? | tr '\n' ' ')" '
  { t = $2 / 1000; c[int(t)]++; if (t > hot) hot = t; sum += t; p += $3; q += $4; n++ }
  END { d = b - a; if (d < 0) d += m
        for (k = int(hot); k > 0; k--) { u += c[k]; if (u >= n / 10) break }
        printf "%-14s %6.1f s  hottest %3d C  top tenth %3d C  average %3d C  %4d W  big %.1f small %.1f GHz  exits %s\n",
               l, e - s, hot, k, sum / n, d / 1e6 / (e - s), p / n / 1e6, q / n / 1e6, rc }' "$W/out/$label.samples"

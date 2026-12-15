#!/usr/bin/env bash
# Kiln scheduler benchmark: BORE (the kernel's own) against sched-ext schedulers in their
# performance modes. For fun, and to see whether any is worth keeping.
#
#   scripts/sched-bench.sh          the full run, about 40 minutes; keep the machine idle
#   scripts/sched-bench.sh --short  a quick check that everything works, kept apart
#   scripts/sched-bench.sh --plan scripts/sched-plans/round1.txt --repeats 3 --sink NODE
#                                   repeated rounds from a plan file (added 15 Dec 2026), on a fixed audio output
#
# Per scheduler: CPU throughput (7-Zip, idle); NVMe speed (fio on a 2 GB file in ~/.cache, idle);
# then under a compile load on every thread: wake-up delay (cyclictest, the desktop
# responsiveness stand-in), NVMe latency, and audio at 128, 64 and 32 samples.
# BORE runs first and again last, to show how much the machine drifts on its own.
# Changes for the run only: the power profile (performance, then put back) and the scheduler
# (sched-ext schedulers are stopped after each run; the kernel falls back to BORE by itself).
# Writes results/sched-ext-DATE/ in this repo, and the test file, deleted at the end.

set -u
export LC_ALL=C
SELF=$(readlink -f "$0")
cd "$(dirname "$SELF")/.." || exit 1

SHORT=0 PLAN= REPEATS=1 SINK_WANT= LIST=0
while (($#)); do
  case $1 in
    --short) SHORT=1 ;;
    --plan) PLAN=$2; shift ;;        # a file of "label|scheduler|arguments" lines; bore's line is "bore|bore|"
    --repeats) REPEATS=$2; shift ;;  # rounds; each round rotates the order, and BORE opens, splits and closes it
    --sink) SINK_WANT=$2; shift ;;   # a PipeWire node name, so every run uses the same output
    --list) LIST=1 ;;                # print the runs and stop
    *) echo "Usage: $0 [--short] [--plan FILE] [--repeats N] [--sink NODE] [--list]"; exit 1 ;;
  esac
  shift
done
if ((SHORT)); then
  T_FIO=3 T_SEQ=2 T_CYC=5 T_AUDIO=5 SETTLE=3 SEVEN_PASSES=1 OUT=results/sched-ext-$(date +%F)-short
  SCHEDS=("bore|" "lavd|--performance")
else
  T_FIO=20 T_SEQ=10 T_CYC=60 T_AUDIO=30 SETTLE=10 SEVEN_PASSES=3 OUT=results/sched-ext-$(date +%F)
  SCHEDS=("bore|" "lavd|--performance" "bpfland|-m performance" "flash|-m performance"
          "cosmos|-m performance" "p2dq|--sched-mode performance" "cake|" "bore-again|")
fi
# With --plan: the list of runs is built from the file, REPEATS rounds of it. Each entry becomes
# "label|scheduler|args|round". Round r starts the list r-1 places further on, and BORE runs first,
# in the middle and last of every round, to show drift.
RUNS=()
[ -n "$PLAN" ] && OUT=$OUT-$(basename "$PLAN" .txt)
if [ -n "$PLAN" ]; then
  mapfile -t LINES < <(grep -v -e '^#' -e '^[[:space:]]*$' "$PLAN" | grep -v '^bore|')
  n=${#LINES[@]}
  ((n)) || { echo "No schedulers in $PLAN"; exit 1; }
  for ((r = 1; r <= REPEATS; r++)); do
    RUNS+=("bore|bore||$r")
    for ((i = 0; i < n; i++)); do
      RUNS+=("${LINES[(i + r - 1) % n]}|$r")
      ((i == n / 2 - 1)) && RUNS+=("bore-mid|bore||$r")
    done
    RUNS+=("bore-end|bore||$r")
  done
else
  for e in "${SCHEDS[@]}"; do RUNS+=("${e%%|*}|${e%%|*}|${e#*|}|1"); done
fi
if ((LIST)); then printf '%s\n' "${RUNS[@]}"; echo "${#RUNS[@]} runs, into $OUT"; exit 0; fi
BUFFERS="128 64 32"
CORES=$(nproc)
FIO_DIR=$HOME/.cache/kiln-bench
FIO_FILE=$FIO_DIR/fio.dat
STREAM=kiln-sched-bench
LOAD_PIDS=() PW_PID= OLD_PROFILE=

[ "$(id -u)" = 0 ] && { echo "Run this as your normal user, not with sudo."; exit 1; }
for t in fio cyclictest 7z pw-cat pw-top wpctl jq gcc powerprofilesctl; do
  command -v "$t" >/dev/null || { echo "Missing: $t"; exit 1; }
done
if [ -n "$SINK_WANT" ]; then
  pw-cli ls Node 2>/dev/null | grep -q "node.name = \"$SINK_WANT\"" || { echo "No audio output $SINK_WANT."; exit 1; }
  SINK=$SINK_WANT
else
  SINK=$(wpctl inspect @DEFAULT_AUDIO_SINK@ 2>/dev/null | sed -n 's/.*node\.name = "\(.*\)".*/\1/p')
fi
[ -n "$SINK" ] || { echo "No audio output found."; exit 1; }
[ "$(cat /sys/kernel/sched_ext/state)" = disabled ] || { echo "A sched-ext scheduler is already running."; exit 1; }

mkdir -p "$OUT" "$FIO_DIR"
LOG=$OUT/run.log
CSV=$OUT/results.csv
say() { echo "$(date +%T) $*" | tee -a "$LOG"; }

# --- Load, as in measure.sh: one gcc loop per thread, writing nothing to disk ---
gen_source() {
  awk 'BEGIN { for (i = 0; i < 4000; i++) {
    printf "static int t%d[64];\n", i
    printf "int f%d(int x, int y) { int s = x; for (int i = 0; i < 64; i++) {", i
    printf " t%d[i] = (s * %d + y) ^ i; if (t%d[i] & 1) s += t%d[i]; else s -= i * y; }", i, i + 3, i, i
    printf " return s; }\n" } }'
}
export -f gen_source
start_load() {
  local i
  for ((i = 0; i < CORES; i++)); do
    setsid bash -c 'while :; do gen_source | gcc -x c -O2 -pipe -S -o /dev/null -; done' >/dev/null 2>&1 &
    LOAD_PIDS+=($!)
  done
  sleep "$SETTLE"
}
stop_load() {
  local p
  for p in "${LOAD_PIDS[@]}"; do kill -TERM -- "-$p" 2>/dev/null; done
  ((${#LOAD_PIDS[@]})) && wait "${LOAD_PIDS[@]}" 2>/dev/null
  LOAD_PIDS=()
}

# --- Schedulers ---
stop_scx() {
  sudo pkill -INT -f '^/usr/bin/scx_|^scx_' 2>/dev/null
  local i
  for ((i = 0; i < 50; i++)); do
    [ "$(cat /sys/kernel/sched_ext/state)" = disabled ] && return 0
    sleep 0.2
  done
  sudo pkill -KILL -f '^/usr/bin/scx_|^scx_' 2>/dev/null
  sleep 1
  [ "$(cat /sys/kernel/sched_ext/state)" = disabled ]
}
start_scx() { # name, args; 0 when it is running
  local name=$1 args=$2 i
  # shellcheck disable=SC2086
  sudo /usr/bin/scx_"$name" $args >>"$OUT/scx-$name.log" 2>&1 &
  for ((i = 0; i < 50; i++)); do
    [ "$(cat /sys/kernel/sched_ext/state)" = enabled ] && return 0
    sleep 0.2
  done
  return 1
}
active() {
  if [ "$(cat /sys/kernel/sched_ext/state)" = enabled ]; then cat /sys/kernel/sched_ext/root/ops 2>/dev/null
  else echo bore; fi
}

cleanup() {
  [ -n "$PW_PID" ] && kill "$PW_PID" 2>/dev/null
  stop_load
  stop_scx
  [ -n "$OLD_PROFILE" ] && powerprofilesctl set "$OLD_PROFILE"
  rm -f "$FIO_FILE"
  rmdir "$FIO_DIR" 2>/dev/null
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# --- Tests ---
seven() {
  7z b "$SEVEN_PASSES" -mmt="$CORES" -md25 2>&1 | tee -a "$LOG" | awk '/^Tot:/{print $NF}'
}
fio_run() { # label, then fio options; prints iops mean_us p99_us p999_us MBps
  local label=$1; shift
  fio --name="$label" --filename="$FIO_FILE" --direct=1 --ioengine=io_uring --time_based \
    --output-format=json "$@" 2>>"$LOG" | tee "$OUT/fio-$CUR-$label.json" |
    jq -r '.jobs[0].read | [(.iops | floor), (.clat_ns.mean / 1000 | . * 10 | round / 10),
      (.clat_ns.percentile["99.000000"] / 1000 | floor), (.clat_ns.percentile["99.900000"] / 1000 | floor),
      (.bw * 1024 / 1000000 | floor)] | @tsv'
}
cyclic() { # prints p50_us p99_us p999_us worst_us
  local raw=$OUT/cyclictest-$CUR.log
  cyclictest --policy=other -t 8 -i 1000 -D "$T_CYC" -q --laptop -h 100000 >"$raw" 2>&1
  awk '
    /^[0-9]/ { for (i = 2; i <= NF; i++) { c[$1 + 0] += $i; total += $i } }
    /Histogram Overflows:/ { for (i = 4; i <= NF; i++) { total += $i + 0 } }
    /Max Latencies:/ { for (i = 4; i <= NF; i++) if ($i + 0 > max) max = $i + 0 }
    END {
      if (!total) { print "- - - -"; exit }
      p50 = p99 = p999 = -1
      for (u = 0; u <= 100000; u++) { seen += c[u]
        if (p50 < 0 && seen >= total * 0.5) p50 = u
        if (p99 < 0 && seen >= total * 0.99) p99 = u
        if (p999 < 0 && seen >= total * 0.999) p999 = u }
      if (p99 < 0) p99 = max
      if (p999 < 0) p999 = max
      print p50, p99, p999, max }' "$raw"
}
audio() { # buffer; prints dropouts, or "nodata"
  local q=$1 res
  pw-cat -p -a --rate 48000 --channels 2 --format s16 --latency "$q" --target "$SINK" \
    -P "{ node.name = $STREAM }" - </dev/zero >>"$LOG" 2>&1 &
  PW_PID=$!
  sleep 3
  res=$(pw-top -b -n $((T_AUDIO + 1)) 2>&1 | awk '$1 == "R"' |
    awk -v sink="$SINK" -v stream="$STREAM" '
      $NF == sink || $NF == stream {
        if (!($NF in first)) first[$NF] = $9
        last[$NF] = $9
        if ($NF == sink) { n++; used = $3 } }
      END { for (k in last) d += last[k] - first[k]; print n + 0, used + 0, d + 0 }')
  kill "$PW_PID" 2>/dev/null; wait "$PW_PID" 2>/dev/null; PW_PID=
  local n used d
  read -r n used d <<<"$res"
  if ((n < T_AUDIO * 8 / 10)); then echo nodata
  elif ((used != q)); then echo "wrong-buffer($used)"
  else echo "$d"; fi
}

# --- Run ---
{
  echo "=== Scheduler benchmark, $(date '+%F %T')"
  echo "Kernel: $(uname -r)  Threads: $CORES  Load: $(cut -d' ' -f1-3 /proc/loadavg)"
  echo "Audio output: $SINK  scx-scheds: $(pacman -Q scx-scheds)"
  echo "fio: $(fio --version)  file: $FIO_FILE (on the Crucial P2, btrfs, copy-on-write as usual)"
} >>"$LOG"
awk '$1 > 4 {print "Warning: the machine is already busy; results will be noisy."}' /proc/loadavg | tee -a "$LOG"

OLD_PROFILE=$(powerprofilesctl get)
powerprofilesctl set performance
say "Power profile: performance for the run (was $OLD_PROFILE)"

say "Writing the 2 GB test file"
fio --name=prep --filename="$FIO_FILE" --rw=write --bs=1M --size=2G --direct=1 --ioengine=io_uring \
  --refill_buffers >>"$LOG" 2>&1 || { say "Could not write the test file"; exit 1; }

echo "scheduler,round,running,7zip_mips,qd1_iops,qd1_mean_us,qd1_p99_us,qd1_p999_us,qd32x4_iops,seq_MBps,wake_p50_us,wake_p99_us,wake_p999_us,wake_worst_us,load_qd1_mean_us,load_qd1_p99_us,load_qd1_p999_us,audio_128,audio_64,audio_32,still_running" >"$CSV"

for entry in "${RUNS[@]}"; do
  IFS='|' read -r label name args round <<<"$entry"
  CUR=$label-r$round
  say "=== $label (round $round): $name ${args:-(default)}"
  if [[ $name == bore* ]]; then
    running=bore
  elif start_scx "$name" "$args"; then
    sleep 2
    running=$(active)
  else
    say "$name did not start; see $OUT/scx-$name.log"
    echo "$label,$round,failed" >>"$CSV"
    stop_scx
    continue
  fi
  say "Running: $running"

  mips=$(seven); say "7-Zip, all threads: $mips MIPS"
  read -r q1i q1m q1p q1pp _ < <(fio_run qd1 --rw=randread --bs=4k --iodepth=1 --runtime="$T_FIO")
  say "NVMe 4k random read, one at a time: $q1i IOPS, mean $q1m us, 99% $q1p us, 99.9% $q1pp us"
  read -r q32i _ _ _ _ < <(fio_run qd32x4 --rw=randread --bs=4k --iodepth=32 --numjobs=4 \
    --group_reporting --runtime="$T_FIO")
  say "NVMe 4k random read, 4 x 32 at once: $q32i IOPS"
  read -r _ _ _ _ seq < <(fio_run seq --rw=read --bs=1M --iodepth=8 --runtime="$T_SEQ")
  say "NVMe sequential read: $seq MB/s"

  say "Compile load on all $CORES threads"
  start_load
  read -r w50 w99 w999 wmax < <(cyclic)
  say "Wake-up delay under load: median $w50 us, 99% $w99 us, 99.9% $w999 us, worst $wmax us"
  read -r _ l1m l1p l1pp _ < <(fio_run loadqd1 --rw=randread --bs=4k --iodepth=1 --runtime="$T_FIO")
  say "NVMe one at a time under load: mean $l1m us, 99% $l1p us, 99.9% $l1pp us"
  a=()
  for q in $BUFFERS; do
    r=$(audio "$q"); a+=("$r")
    say "Audio under load, buffer $q: dropouts $r"
  done
  stop_load

  still=$(active)
  [[ $name == bore* ]] || stop_scx || say "Could not stop $name"
  echo "$label,$round,$running,$mips,$q1i,$q1m,$q1p,$q1pp,$q32i,$seq,$w50,$w99,$w999,$wmax,$l1m,$l1p,$l1pp,${a[0]},${a[1]},${a[2]},$still" >>"$CSV"
  sleep 5
done

say "Finished"
column -s, -t "$CSV" | tee -a "$LOG"

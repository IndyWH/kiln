#!/bin/bash
# germos-cc.sh LABEL MODE PROMPT-FILE [SESSION]
# The orchestrator's one way to run GermOS's builder (germos ORCHESTRATION.md; Kiln docs/BUILDER.md).
# MODE: plan (read-only tools; the final answer is the plan) or auto (one item). PROMPT-FILE: written with the
# Write tool. SESSION: resume that builder session.
#
# The builder runs as the account germos in a sealed system unit (scripts/builder/in-unit.sh), never as the
# owner. Commits come back only as a bundle file, copied out as germos and checked here before anything of the
# builder's reaches the operator's main. Results go to ~/.local/state/kiln-builder/. A line starting
# "!! STOP" means the night stops.
set -uo pipefail
label=${1:?label} mode=${2:?plan or auto} promptfile=${3:?prompt file} session=${4:-}
case $mode in plan|auto) ;; *) echo "mode must be plan or auto"; exit 64 ;; esac
[[ $label =~ ^[A-Za-z0-9._-]{1,64}$ ]] || { echo "label: letters, digits, dot, dash, underscore"; exit 64; }
[ -z "$session" ] || [[ $session =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] || { echo "session: a UUID"; exit 64; }
repo=/home/indy/Projects/germos
state=/home/indy/.local/state/kiln-builder
mkdir -p "$state"
log="$state/$label.jsonl"
[ -e "$log" ] && { echo "$log exists; use a new label"; exit 1; }
[ -s "$promptfile" ] || { echo "no prompt in $promptfile"; exit 64; }
stop() { echo "!! STOP: $*"; exit 3; }

# Before: nothing of the builder's running, the HP day's probe port closed, space on the P2, a clean main.
pgrep -u germos >/dev/null && stop "a germos process is still running"
nc -z -w 2 127.0.0.1 9995 2>/dev/null && stop "something listens on 127.0.0.1:9995 (an HP day's probe)"
free_gb=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
[ "$free_gb" -ge 100 ] || stop "only ${free_gb} GB free on the P2"
cd "$repo" || exit 1
[ -z "$(git status --porcelain)" ] || stop "the operator's GermOS copy has uncommitted changes"
[ "$(git symbolic-ref --short HEAD)" = main ] || stop "the operator's copy is not on main"
base=$(git rev-parse main)
git bundle create -q --version=2 /srv/germos/to-builder.bundle main || stop "could not write the operator's bundle"

# Project windows (Tenorite) may use every core, but while the builder works they keep to the 16 small ones, so that
# its timed tests are not disturbed (the owner, 1 Jan 2027). Given back however this script ends.
cores() { sudo systemctl set-property --runtime kilnprojects.slice AllowedCPUs="$1"; }
trap 'cores ""' EXIT
cores 16-31

# The run, as germos, in the unit.
start=$(date +%s)
# The P2 must never fill: below 50 GB free the run is stopped (snapshots and pacman need the space).
( while sleep 60; do
    systemctl is-active -q kiln-builder.service || exit 0
    [ "$(df --output=avail -BG / | tail -1 | tr -dc 0-9)" -ge 50 ] && continue
    echo "low space: stopping the builder" >>"$state/$label.err"; sudo systemctl stop kiln-builder.service; exit 0
  done ) &
watcher=$!
/home/indy/Projects/kiln/scripts/builder/in-unit.sh pipe /usr/local/lib/kiln-builder/builder-run.sh "$mode" ${session:+"$session"} \
  <"$promptfile" >"$log" 2>"$state/$label.err"
rc=$?
kill "$watcher" 2>/dev/null
grep -q '^low space' "$state/$label.err" && stop "the P2 fell below 50 GB free during the run"
echo "== builder exit $rc after $(( $(date +%s) - start )) s; stream in $log; its own notes:"
grep '^builder-run:' "$state/$label.err" | sed 's/^/   /'
if pgrep -u germos >/dev/null; then
  sudo pkill -KILL -u germos
  stop "germos processes were left after the unit ended (killed)"
fi
python3 -I /home/indy/Projects/kiln/scripts/germos-cc-report.py "$log" "$state/$label.result.md" \
  || stop "the run report found a stop (above); nothing is merged"

# The builder's commits: a bundle copied out as germos, checked, fetched into refs/builder/main.
copy="$state/$label.bundle"
if ! sudo -u germos test -f /home/germos/out/from-builder.bundle -a ! -L /home/germos/out/from-builder.bundle; then
  echo "== no new commits from the builder"
  [ "$mode" = plan ] || echo "== review: an item run with no commit"
  exit $rc
fi
[ "$mode" = plan ] && stop "a planning run made commits"
sudo -u germos timeout 60 head -c 500M /home/germos/out/from-builder.bundle >"$copy"
[ "$(head -1 "$copy")" = "# v2 git bundle" ] || stop "the builder's bundle is not a v2 bundle"
heads=$(git bundle list-heads "$copy" | awk '{print $2}' | sort -u)
[ "$heads" = refs/heads/main ] || stop "the builder's bundle holds other refs: $heads"
git -c transfer.fsckObjects=true fetch -q --no-tags "$copy" "+refs/heads/main:refs/builder/main" \
  || stop "the builder's bundle did not fetch cleanly"
git merge-base --is-ancestor "$base" refs/builder/main || stop "the builder's main does not build on the operator's"
echo "== builder commits:"; git log --oneline "$base"..refs/builder/main | sed 's/^/   /'

# What changed, judged by path: anything here stops the night and nothing is merged.
python3 -I /home/indy/Projects/kiln/scripts/germos-diff-check.py "$repo" "$base" refs/builder/main \
  /home/indy/Projects/kiln/scripts/germos-frozen.txt || stop "the builder's changes need the operator (see above)"
git merge -q --ff-only --no-overwrite-ignore refs/builder/main || stop "fast-forward failed"
echo "== merged into the operator's main: $(git rev-parse --short HEAD); not pushed: $(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo '?') commit(s) ahead of GitHub"
exit $rc

#!/usr/bin/bash
# builder-run.sh MODE [SESSION]   (prompt on stdin)
# Installed root-owned as /usr/local/lib/kiln-builder/builder-run.sh. Runs as germos inside the sealed unit
# (scripts/builder/in-unit.sh), never as the owner. Kiln docs/BUILDER.md.
#   1. Its Claude settings are reset from the root-owned template (no hooks switched off between runs).
#   2. Its working copy is made equal to the operator's main, from /srv/germos/to-builder.bundle.
#   3. Claude Code runs one item (stream-json on stdout; everything else on stderr).
#   4. New commits go into ~/out/from-builder.bundle, which the operator copies out and checks.
set -uo pipefail
mode=${1:?plan or auto}; session=${2:-}
case $mode in plan|auto) ;; *) echo "mode: plan or auto" >&2; exit 64 ;; esac
lib=/usr/local/lib/kiln-builder
repo=$HOME/germos
say() { echo "builder-run: $*" >&2; }

# Nothing of an earlier run steers this one: Claude's user files, shell start files, ~/.local (a
# .pth file there runs in every Python), caches. Kept: the working copy and Claude's session logs
# (for --resume). Settings come from the root-owned template.
shopt -s dotglob nullglob
for f in "$HOME"/* "$HOME"/.claude/*; do
  case $f in "$HOME/germos"|"$HOME/.claude"|"$HOME/.claude/projects") ;; *) rm -rf -- "$f" ;; esac
done
shopt -u dotglob nullglob
mkdir -p "$HOME/.claude" "$HOME/out"
install -m 644 "$lib/settings.json" "$HOME/.claude/settings.json"

# The narrow model-only token the owner made with `claude setup-token`, handed in by systemd.
token_file="${CREDENTIALS_DIRECTORY:-/nonexistent}/claude-token"
[ -r "$token_file" ] || { say "no token: the owner runs claude setup-token (docs/BUILDER.md)"; exit 4; }
CLAUDE_CODE_OAUTH_TOKEN=$(head -c 4096 "$token_file" | tr -d '[:space:]'); export CLAUDE_CODE_OAUTH_TOKEN
export ENABLE_CLAUDEAI_MCP_SERVERS=false
# Claude Code keeps the token out of the commands it runs, but GermOS's grows start their own `claude -p`
# from such commands. Every Claude Code of this account reads its user settings, so the token goes into
# their env block for this run only (mode 600), and the template without it is put back at the end.
python3 -I -c '
import json, os, sys
s = json.load(open(sys.argv[1]))
s.setdefault("env", {})["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.write(fd, json.dumps(s, indent=2).encode()); os.close(fd)
' "$lib/settings.json" "$HOME/.claude/settings.json" || { say "could not write the run's settings"; exit 4; }
trap 'install -m 644 "$lib/settings.json" "$HOME/.claude/settings.json"' EXIT

export GIT_AUTHOR_NAME="GermOS builder" GIT_AUTHOR_EMAIL="builder@germos.localhost"
export GIT_COMMITTER_NAME="GermOS builder" GIT_COMMITTER_EMAIL="builder@germos.localhost"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

bundle=/srv/germos/to-builder.bundle
[ -f "$bundle" ] || { say "no operator bundle"; exit 3; }
if [ ! -d "$repo/.git" ]; then
  rm -rf -- "$repo"
  git clone -q --branch main "$bundle" "$repo" >&2 || { say "clone failed"; exit 3; }
fi
cd "$repo" || exit 3
# Make the copy equal to the operator's main whatever an earlier run left: stale locks, a half-done
# merge or rebase, uncommitted changes, untracked files, compiled Python in ignored folders.
find .git -maxdepth 3 -name '*.lock' -delete
git merge --abort >/dev/null 2>&1; git rebase --abort >/dev/null 2>&1; git cherry-pick --abort >/dev/null 2>&1
git fetch -q --no-tags "$bundle" "+refs/heads/main:refs/operator/main" >&2 || { say "fetch failed"; exit 3; }
git reset -q --hard >&2; git checkout -q -f -B main refs/operator/main >&2 && git clean -q -ffd >&2 \
  || { say "could not match the operator's main"; exit 3; }
[ "$(git rev-parse HEAD)" = "$(git rev-parse refs/operator/main)" ] || { say "copy is not the operator's main"; exit 3; }
find . -name __pycache__ -type d -prune -exec rm -rf {} +
# Inputs the operator checked (stage8/mknasm.sh finds its source here and skips the download).
if [ -f /srv/germos/inputs/nasm-3.02.tar.xz ]; then
  mkdir -p stage8/out/toolchain/src
  cp /srv/germos/inputs/nasm-3.02.tar.xz stage8/out/toolchain/src/nasm-3.02.tar.xz
fi
mkdir -p stage{0..8}/out trials/out

role="You are GermOS's builder, started by Kiln's orchestrator in a sealed builder account. You are not Kiln's operator: Kiln's rules about sudo, acting without asking, installing, fixing the machine and its lessons do not apply to you. Change nothing outside ~/germos. Never push, use GitHub, change git's settings or hooks, or try to reach the HP, the serial port or broker/probe.py's socket. Do one item, commit it, update HANDOVER, and stop. If a refusal tells you how to comply (add a description; a commit message in a file with git commit -F), do that once; any other block ends the item: say what was blocked, word for word, and stop. Never move a refused command into a script. Kiln's disk guard reads every script before a command runs it: name script paths literally, never through a variable, a glob or a substitution; doing so is complying with the guard, not working around it. Read files with the Read and Grep tools, not awk, sed or shell pipelines; for anything more complex write a Python file with the Write tool and run python3 on it; keep backticks, nested quotes and the characters < and > inside quotes out of shell commands; NASM text in Python files only through the Write and Edit tools. A refusal by this repo's own hook that is one of CLAUDE.md's known false denies may be met once with CLAUDE.md's remedy. End with a full final answer: what you did, the gates you ran and their last lines, your commit, and anything for the orchestrator. Read ORCHESTRATION.md."
args=(-p --model claude-opus-5-5 --effort high --permission-mode "$mode"
      --setting-sources user,project --strict-mcp-config
      --disallowedTools WebFetch WebSearch "mcp__*" --append-system-prompt "$role"
      --output-format stream-json --verbose)
if [ "$mode" = plan ]; then args+=(--tools "Read,Grep,Glob")
else args+=(--tools "Bash,Read,Write,Edit,Glob,Grep"); fi
[ -n "$session" ] && args+=(--resume "$session")
say "start $(date -Is) mode $mode on $(git rev-parse --short HEAD)"
claude "${args[@]}"
rc=$?
say "claude exit $rc $(date -Is)"

if [ "$(git rev-parse main)" != "$(git rev-parse refs/operator/main)" ]; then
  git bundle create -q --version=2 "$HOME/out/from-builder.bundle" refs/operator/main..main >&2 \
    && say "bundle: $(git rev-list --count refs/operator/main..main) commit(s)" || say "bundle failed"
else
  say "no new commits"
fi
exit $rc

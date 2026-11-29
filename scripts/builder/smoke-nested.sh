#!/usr/bin/bash
# smoke-nested.sh: runs as germos in the unit. Shows that a `claude -p` started WITHOUT the token in its
# environment (as GermOS's broker starts one from a builder command) signs in through the run's user settings.
# One tiny call. Prints only success or failure and the answer's first words, never the token.
set -uo pipefail
lib=/usr/local/lib/kiln-builder
token_file="${CREDENTIALS_DIRECTORY:-/nonexistent}/claude-token"
[ -r "$token_file" ] || { echo "no token handed in"; exit 4; }
mkdir -p "$HOME/.claude" "$HOME/smoke"
CLAUDE_CODE_OAUTH_TOKEN=$(head -c 4096 "$token_file" | tr -d '[:space:]') python3 -I -c '
import json, os, sys
s = json.load(open(sys.argv[1]))
s.setdefault("env", {})["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.write(fd, json.dumps(s, indent=2).encode()); os.close(fd)
' "$lib/settings.json" "$HOME/.claude/settings.json"
cd "$HOME/smoke" || exit 3
env -u CLAUDE_CODE_OAUTH_TOKEN ENABLE_CLAUDEAI_MCP_SERVERS=false claude -p --model claude-opus-5-5 \
  --output-format json "Reply with the single word ok" 2>&1 | python3 -I -c '
import json, sys
t = sys.stdin.read()
try:
    d = json.loads(t)
    print("nested call: is_error", d.get("is_error"), "answer:", str(d.get("result"))[:60])
except ValueError:
    print("nested call: not json:", t[:200])
'
install -m 644 "$lib/settings.json" "$HOME/.claude/settings.json"
rm -rf "$HOME/smoke"

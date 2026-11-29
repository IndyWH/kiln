#!/usr/bin/bash
# smoke-test.sh: runs as germos in the unit. One tiny Claude Code call with the owner's token, to show the token
# works, no connector or web tools are loaded, and Kiln's rules see the builder. Prints a short summary only.
set -uo pipefail
token_file="${CREDENTIALS_DIRECTORY:-/nonexistent}/claude-token"
[ -r "$token_file" ] || { echo "no token handed in"; exit 4; }
CLAUDE_CODE_OAUTH_TOKEN=$(head -c 4096 "$token_file" | tr -d '[:space:]'); export CLAUDE_CODE_OAUTH_TOKEN
export ENABLE_CLAUDEAI_MCP_SERVERS=false
mkdir -p "$HOME/.claude" "$HOME/smoke"
install -m 644 /usr/local/lib/kiln-builder/settings.json "$HOME/.claude/settings.json"
cd "$HOME/smoke" || exit 3
claude -p --model claude-opus-5-5 --setting-sources user,project --strict-mcp-config \
  --disallowedTools WebFetch WebSearch "mcp__*" --output-format stream-json --verbose --max-turns 2 \
  "Reply with the single word ok, then run the shell command: ls /home" 2>&1 | python3 -I -c '
import json, sys
for line in sys.stdin:
    try: e = json.loads(line)
    except ValueError: print("non-json:", line.strip()[:200]); continue
    if e.get("type") == "system" and e.get("subtype") == "init":
        t = e.get("tools") or []
        print("init: version", e.get("claude_code_version"), "login", e.get("apiKeySource"), "model", e.get("model"))
        print("tools:", len(t), "mcp/web:", [x for x in t if x.startswith("mcp__") or x in ("WebFetch","WebSearch")], "servers:", e.get("mcp_servers"))
    elif e.get("type") == "user":
        for b in (e.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                c = b.get("content"); c = c if isinstance(c, str) else json.dumps(c)
                print("tool result (error %s): %s" % (b.get("is_error"), " ".join(c.split())[:300]))
    elif e.get("type") == "result":
        print("result:", e.get("subtype"), "error", e.get("is_error"), "answer:", str(e.get("result"))[:200])
        print("models:", list((e.get("modelUsage") or {}).keys()))
'
rm -rf "$HOME/smoke"

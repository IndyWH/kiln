"""germos-cc-report.py STREAM RESULT-FILE: the short report of one builder run, from its stream-json file.
Prints the session, version, login source, tools and servers it was given (to check no web or connector
tools), the result, turns, time, tokens with cache, the models used and every refused tool call, word for word.
Writes the builder's whole final answer (for a planning run, the plan) to RESULT-FILE."""
import json
import sys

stops = 0

init, result, refused = None, None, []
with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
    for line in f:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "system" and e.get("subtype") == "init":
            init = e
        elif e.get("type") == "result":
            result = e
        elif e.get("type") == "user":
            for b in (e.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                    text = b.get("content")
                    if isinstance(text, list):
                        text = " ".join(x.get("text", "") for x in text if isinstance(x, dict))
                    text = str(text)
                    if any(w in text for w in ("BLOCKED", "blocked", "Refused", "denied", "Denied")):
                        refused.append(" ".join(text.split()))

if init:
    tools = init.get("tools") or []
    odd = [t for t in tools if t.startswith("mcp__") or t in ("WebFetch", "WebSearch")]
    servers = init.get("mcp_servers") or []
    print("== session %s, Claude Code %s, model %s, permission %s, login %s" % (
        init.get("session_id"), init.get("claude_code_version"), init.get("model"),
        init.get("permissionMode"), init.get("apiKeySource")))
    print("== tools (%d): %s" % (len(tools), ", ".join(tools)))
    if odd or servers:
        print("!! STOP: web or connector tools or servers were available: %s %s" % (odd, servers))
        stops += 1
else:
    print("!! STOP: no start record: the run did not start")
    stops += 1
if result:
    u = result.get("usage") or {}
    print("== result: %s, is_error %s, %s turns, %.0f s, cost estimate %s" % (
        result.get("subtype"), result.get("is_error"), result.get("num_turns"),
        (result.get("duration_ms") or 0) / 1000, result.get("total_cost_usd")))
    print("== tokens: in %s, out %s, cache read %s, cache write %s" % (
        u.get("input_tokens"), u.get("output_tokens"), u.get("cache_read_input_tokens"),
        u.get("cache_creation_input_tokens")))
    for model, mu in (result.get("modelUsage") or {}).items():
        print("== model %s: in %s, out %s" % (model, mu.get("inputTokens"), mu.get("outputTokens")))
    for d in result.get("permission_denials") or []:
        print("== permission denied: %s" % json.dumps(d)[:2000])
    with open(sys.argv[2], "w", encoding="utf-8") as out:
        out.write(str(result.get("result") or ""))
    print("== final answer in %s; its last lines:" % sys.argv[2])
    print("\n".join(str(result.get("result") or "").splitlines()[-15:]))
else:
    print("!! STOP: no result record: the run did not finish")
    stops += 1
for r in refused:
    print("== refused: " + r)
sys.exit(1 if stops else 0)

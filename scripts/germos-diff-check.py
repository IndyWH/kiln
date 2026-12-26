"""germos-diff-check.py REPO BASE TIP FROZEN-LIST
Judges the builder's commits by path before the operator fast-forwards to them (Kiln docs/BUILDER.md).
Exit 0 only if nothing needs the operator: no frozen or watched file, no plan, no Claude or git settings at any
depth, no symlink, submodule or mode change, no compiled Python or shared library, and no file named after a
Python standard module (it would be imported in place of the real one by tools the owner runs)."""
import subprocess
import sys

repo, base, tip, frozen_list = sys.argv[1:5]
frozen = {l.strip() for l in open(frozen_list) if l.strip() and not l.startswith("#")}
# Tools the owner runs by hand on HP days: a change to them must be read before his next day.
# trials/hp-stick.sh runs stage8/mkimage.sh and stage8/mkstick.py, then sudo; molt.py and hp-day.py put
# broker/ and stage8/ first on Python's path and import from both. claude_backend.py runs every nasm through
# nasmbox.py, and witness.py makes the real regrow (ring 8d item 28).
OWNER_TOOLS = {"broker/probe.py", "broker/molt.py", "broker/relay.py", "broker/claude_backend.py",
               "broker/chart.py", "broker/nasmbox.py", "broker/witness.py", "stage8/hp-day.py", "stage8/mkstick.py", "stage8/mkimage.sh",
               "trials/hp-stick.sh",
               # Ring 8d: run by the owner as root on the HP, or judging its copy (items 22 to 24).
               "stage8/copy8d.py", "stage8/hp-copy.sh", "stage8/hp-flash8d.sh", "stage8/dup8d.py"}
STDLIB = set(sys.stdlib_module_names) | {"sitecustomize", "usercustomize"}

def git(*args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True).stdout


out = git("diff", "-z", "--raw", "--no-renames", base, tip).decode("utf-8", "replace")
# Every Python module name in the tip, by folder: a new or changed module whose name another folder
# also uses, or the standard library, can be imported in place of the real one.
files = git("ls-tree", "-r", "-z", "--name-only", tip).decode("utf-8", "replace").split("\0")
module_dirs = {}
for f in files:
    if f.endswith(".py"):
        module_dirs.setdefault(f.rsplit("/", 1)[-1][:-3], set()).add(f.rsplit("/", 1)[0] if "/" in f else "")
    if f.endswith("/__init__.py"):
        pkg = f[:-len("/__init__.py")]
        module_dirs.setdefault(pkg.rsplit("/", 1)[-1], set()).add(pkg.rsplit("/", 1)[0] if "/" in pkg else "")
fields = out.split("\0")
problems = []
i = 0
while i < len(fields) - 1:
    meta, path = fields[i], fields[i + 1]
    i += 2
    if not meta.startswith(":"):
        continue
    old_mode, new_mode, _, _, status = meta[1:].split()
    parts = path.split("/")
    name = parts[-1]
    why = []
    if path in frozen:
        why.append("frozen or watched")
    if path in OWNER_TOOLS:
        why.append("a tool the owner runs by hand")
    if any(p in (".claude", ".git", ".github", ".vscode") for p in parts) or name in (
            "CLAUDE.md", ".gitattributes", ".gitmodules", ".envrc", ".mcp.json"):
        why.append("Claude, git or editor settings")
    if parts[0] == "plans" or (name.startswith("plan") and name.endswith(".md")):
        why.append("a plan (plans are run as code by the bench, or are the orchestrator's)")
    if "__pycache__" in parts or name.endswith((".pyc", ".pyo", ".so")):
        why.append("compiled code")
    if name.endswith(".py") and name[:-3] in STDLIB:
        why.append("named after a Python standard module")
    if name.endswith(".py") and status != "D" and len(module_dirs.get(name[:-3], ())) > 1:
        why.append("a module name used in more than one folder (could shadow another)")
    if name == "__init__.py" and status != "D":
        pkg = parts[-2] if len(parts) > 1 else ""
        if pkg in STDLIB or len(module_dirs.get(pkg, ())) > 1:
            why.append("a package named after another module")
    if name in ("CLAUDE.local.md", "AGENTS.md") or name.endswith(".pth"):
        why.append("instructions or start-up code for tools")
    if status == "A" and new_mode == "100755":
        why.append("a new executable file")
    if status != "D" and subprocess.run(["git", "-C", repo, "check-ignore", "--no-index", "-q", path]).returncode == 0:
        why.append("added under an ignored path (force-added)")
    if new_mode in ("120000", "160000") or old_mode in ("120000", "160000"):
        why.append("a symlink or submodule")
    if status == "M" and old_mode != new_mode:
        why.append("a mode change %s to %s" % (old_mode, new_mode))
    if why:
        problems.append("%s %s: %s" % (status, path, "; ".join(why)))

for p in problems[:200]:
    print("!! " + "".join(c if c.isprintable() else "?" for c in p))
if len(problems) > 200:
    print("!! ... and %d more" % (len(problems) - 200))
print("== diff check: %d path(s) need the operator" % len(problems))
sys.exit(1 if problems else 0)

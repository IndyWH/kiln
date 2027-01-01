#!/usr/bin/python3
"""Kiln v2 safety rules, as Claude Code hooks, and the undo command.

Commands:
  pre      PreToolUse hook. A change is snapshotted and logged, then runs without asking.
  post     PostToolUse hook. Takes the after snapshot, checks the rescue entry.
  session  SessionStart hook. Tells Claude what changed since the last session.
  undo     Rolls back the last change. Run as root, through /usr/local/bin/undo.
  rescue   Says whether the rescue LTS kernel would boot (used by install.sh).
  walls    Tries the walls of a project window from the inside (`project NAME --check`).

Act, then inform (docs/PHILOSOPHY.md). Only outward actions, such as git push, ask.
Hard limits block silently: the rescue pieces and the owner's personal files.
Only the operator changes the machine: helper agents (subagents) are read-only, and
only one Claude window at a time may make changes (docs/PHILOSOPHY.md, Agents).
A builder account listed in /etc/kiln/builders (29 Nov 2026, docs/BUILDER.md) runs fenced by
the operating system; here it gets checks against accidents, its own log, no snapshots, no
lock and no permission decision. Any other account is refused every change.
A project window (29 Dec 2026, docs/PROJECTS.md) runs walled in to one project folder. The hook
tests the walls themselves, never a name or a promise: only then no snapshot, no lock, and
helpers may write too. Any wall missing, and it is an ordinary window under the full rules.

This reads command text, so it can misjudge. Anything it does not recognise counts
as a change, which only means one more snapshot. The disk guard runs beside it and
does not depend on it.
"""
import fcntl
import fnmatch
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import kiln_guard
from kiln_guard import CannotParse, base, strip_wrappers, substitutions, tokenize

LOG_DIR = "/var/log/kiln"
LOG = LOG_DIR + "/changes.log"
PENDING = LOG_DIR + "/pending"
STALE = 60 * 60  # seconds: a change with no after step by then never ran
LAST_SESSION = LOG_DIR + "/last-session"
OPERATOR = LOG_DIR + "/operator.json"
OPERATOR_IDLE = 15 * 60  # seconds without a change before another window may take over
WATCH_REPORT = LOG_DIR + "/watch/latest.txt"
SENTRY_REPORT = LOG_DIR + "/sentry/latest.txt"
PACMAN_LOG = "/var/log/pacman.log"
GUARD_FILE = "/usr/local/lib/kiln-guard/kiln_guard.py"
OWNER_HOME = "/home/indy"

READ, CHANGE, OUTWARD = "read", "change", "outward"

# Programs that only read, whatever their arguments.
READ_PROGRAMS = {
    "ls", "stat", "file", "readlink", "realpath", "lsblk", "blkid", "findmnt", "cat",
    "head", "tail", "grep", "egrep", "fgrep", "rg", "od", "hexdump", "cmp", "diff",
    "sha1sum", "sha256sum", "sha512sum", "md5sum", "b2sum", "wc", "echo", "printf",
    "test", "[", "[[", "true", "false", "df", "du", "dirname", "basename", "sleep",
    "lspci", "lsusb", "lscpu", "lsmod", "free", "uptime", "who", "whoami", "id",
    "which", "type", "uniq", "cut", "tr", "paste", "strings", "nproc", "sensors",
    "ps", "pgrep", "ping", "getent", "uname", "cd", "pwd", "for", "export", "read",
    "wait", "seq", "column", "rev", "tac", "nl", "set", "nvidia-smi", "checkupdates",
    "pacman-conf", "limine-snapper-list", "inxi", "fastfetch", "visudo",
}
# Programs that only read, unless given one of these arguments.
READ_UNLESS = {
    "journalctl": ("--vacuum", "--rotate", "--flush", "--relinquish", "--sync", "--setup-keys"),
    "date": ("-s", "--set"),
    "ss": ("-K", "--kill"),
}
SAFE_PROGRAM_DIRS = ("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/", "/usr/local/bin/")
# Program -> the first arguments that only read.
READ_SUBCOMMANDS = {
    "systemctl": {"status", "is-active", "is-enabled", "is-failed", "is-system-running",
                  "list-units", "list-unit-files", "list-timers", "show", "cat", "--failed"},
    "hyprctl": {"version", "monitors", "clients", "workspaces", "activewindow",
                "activeworkspace", "binds", "devices", "layers", "systeminfo",
                "configerrors", "getoption", "cursorpos", "animations"},
    "wpctl": {"status", "get-volume", "inspect"},
    "pactl": {"list", "info", "stat"},
    "snapper": {"list", "status", "diff", "get-config", "list-configs"},
    "networkctl": {"list", "status"},
    "resolvectl": {"status", "query"},
    "localectl": {"status"},
    "timedatectl": {"status"},
}
# Git work that stays inside the repo, or only reads.
GIT_FREE = {"status", "log", "show", "diff", "add", "commit", "rev-list", "rev-parse",
            "ls-files", "ls-remote", "blame", "grep", "fetch", "check-ignore", "describe",
            "merge-base", "cat-file", "for-each-ref", "shortlog"}
PACKAGE_TOOLS = ("pacman", "paru", "yay")

# The rescue pieces (rule 2 of docs/PHILOSOPHY.md): the LTS kernel in the boot menu,
# the boot loader, and the snapshots with their boot menu entries.
RESCUE_PACKAGES = ("linux-cachyos-lts", "linux-cachyos-lts-nvidia-open", "limine",
                   "limine-snapper-sync", "limine-mkinitcpio-hook", "snapper", "snap-pac",
                   "btrfs-progs")
RESCUE_UNITS = ("limine-snapper-sync", "limine-snapper-watcher", "snapper-cleanup")
RESCUE_ENTRY = "//linux-cachyos-lts"
BOOT_MENU = "/boot/limine.conf"
PACMAN_LOCK = "/var/lib/pacman/db.lck"
REMOVERS = {"rm", "shred", "unlink", "rmdir", "trash", "trash-put", "gio"}
# The owner's secrets, relative to their home. Everything Claude reads goes to Anthropic as
# part of the conversation, so Claude neither reads nor changes these (owner, 17 Nov 2026).
SECRET_PATHS = (".ssh", ".gnupg", ".local/share/keyrings", ".password-store", ".netrc",
                ".git-credentials", ".pki", ".aws", ".kube", ".docker/config.json",
                ".config/gh", ".config/google-chrome", ".config/chromium",
                ".config/BraveSoftware", ".mozilla", ".config/mozilla", ".config/Claude",
                # Copies and other places that hold secrets (reviewer, 17 Nov 2026)
                ".cache/kiln-keyring-backup", ".claude/.credentials.json", ".claude.json",                ".local/share/fish/fish_history", ".bash_history", ".zsh_history", ".histfile")
# Outside the home folder: every home snapshot holds a copy of all of the above; and the
# system's own secrets, which sudo reaches (owner, 17 Nov 2026): password hashes, Wi-Fi
# passwords, this machine's ssh host keys, and root's folder.
SECRET_ABSOLUTE = ("/home/.snapshots", "/etc/shadow", "/etc/shadow-", "/etc/gshadow",
                   "/etc/gshadow-", "/etc/NetworkManager/system-connections",
                   "/etc/ssh/ssh_host_ed25519_key", "/etc/ssh/ssh_host_rsa_key",
                   "/etc/ssh/ssh_host_ecdsa_key", "/root")
# The GermOS builder's home holds its own Claude login and history: the same list applies
# there (29 Nov 2026, docs/BUILDER.md).
SECRET_ABSOLUTE += tuple("/home/germos/" + p for p in SECRET_PATHS) + (
    "/etc/kiln/builder-token",
    "/home/germos/.claude/settings.json")  # holds the token during a run (builder-run.sh)
# Each project window (docs/PROJECTS.md) has a Claude login of its own in its room, so these names
# are secret wherever they are.
CLAUDE_LOGINS = (".credentials.json", ".claude.json")
PROJECT_ROOMS = OWNER_HOME + "/.cache/kiln-project/"
READ_TOOLS = ("Read", "Grep", "Glob", "NotebookRead")
# Programs that read whole folders: given a parent of a secret, they read the secret too.
FOLDER_READERS = {"grep", "egrep", "fgrep", "zgrep", "ugrep", "rg", "ag", "ack", "tar", "bsdtar",
                  "cp", "rsync", "scp", "zip", "7z", "rclone", "find", "diff"}
# Flags whose value is a separate word, so that word is not taken as the pattern or a folder.
_GREP_VALUE = {"-A", "-B", "-C", "-m", "-e", "-f", "-d", "-D", "--include", "--exclude",
               "--exclude-dir", "--regexp", "--file", "--max-count", "--context"}
VALUE_FLAGS = {"grep": _GREP_VALUE, "egrep": _GREP_VALUE, "fgrep": _GREP_VALUE,
               "zgrep": _GREP_VALUE, "ugrep": _GREP_VALUE,
               "rg": {"-A", "-B", "-C", "-m", "-e", "-f", "-g", "-t", "-T", "-j", "-M",
                      "--glob", "--type", "--type-not", "--max-count", "--regexp", "--file"},
               "tar": {"-f", "-C", "-I", "-T", "-X", "--file", "--directory", "--exclude"},
               "cp": {"-t", "--target-directory"}}
SHELLS = ("sh", "bash", "zsh", "fish", "dash", "ksh")
FEEDERS = ("xargs", "parallel")  # take the names another command prints and open them


class Refused(Exception):
    """This must not run. The message is shown to Claude."""


# ---------------------------------------------------------------- what is a change

def free_paths():
    home = os.path.expanduser("~")
    return (home + "/Projects/kiln/", home + "/.claude/projects/",
            "/tmp/claude-%d/" % os.getuid())


def resolve(path, cwd):
    return os.path.realpath(path if os.path.isabs(path)
                            else os.path.join(cwd or ".", path))


def is_free(path, cwd):
    """True for the repo and Claude's own scratch space. Those are not the system."""
    full = resolve(path, cwd)
    return "/.git/" not in full + "/" and (full + "/").startswith(free_paths())


def git_kind(args):
    words, plain = list(args), True
    while words and words[0].startswith("-"):
        plain = plain and words[0] == "-C"
        del words[:2 if words[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace",
                                     "--config-env", "--attr-source") else 1]
    if words and words[0] == "push":
        return OUTWARD  # also behind options, as in git -c a=b push (reviewer, 29 Dec 2026)
    if not words or not plain:
        return CHANGE
    sub, rest = words[0], words[1:]
    if any(a.startswith("--output") or a == "-o" for a in rest):
        return CHANGE
    if sub in GIT_FREE:
        return READ
    if sub == "branch" and all(a in ("-a", "-r", "-v", "--list", "--show-current")
                               or a.startswith("--format") for a in rest):
        return READ
    if sub == "config" and any(a in ("--get", "--get-all", "--list", "-l",
                                     "--show-origin") for a in rest):
        return READ
    return CHANGE


def package_kind(args):
    """pacman -Q, -Ss, -Si and -F only read. -Fy refreshes a database, so it changes."""
    op = next((a for a in args if a.startswith("-") and not a.startswith("--")), "")
    long_ops = [a for a in args if a.startswith("--")]
    if any(a in ("--query", "--deptest") for a in long_ops):
        return READ
    if op.startswith("-Q") or op.startswith("-T"):
        return READ
    if op.startswith("-S") and re.fullmatch(r"-S[sigl]+", op):
        return READ
    if op.startswith("-F") and "y" not in op:
        return READ
    return CHANGE


def program_kind(name, args):
    if name == "git":
        return git_kind(args)
    if name.startswith("python") and args == [GUARD_FILE, "status"]:
        return READ
    if name in READ_PROGRAMS:
        return READ
    if name in PACKAGE_TOOLS:
        return package_kind(args)
    if name in READ_UNLESS:
        return CHANGE if any(a.startswith(READ_UNLESS[name]) for a in args) else READ
    if name == "hostname":
        return CHANGE if any(not a.startswith("-") for a in args) else READ
    if name == "sort":
        return CHANGE if any(a == "-o" or a.startswith("--output") for a in args) else READ
    if name == "sed":
        # -i edits in place. The script commands w and e write files and run programs.
        return CHANGE if any(a.startswith(("-i", "--in-place")) or
                             re.search(r"(?:^|[;/\d\s])[wWe]\s+\S", a) for a in args) else READ
    if name == "awk":
        return CHANGE if any("system" in a or ">" in a or "|" in a for a in args) else READ
    if name == "find":
        return CHANGE if any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir")
                             or a.startswith("-fprint") for a in args) else READ
    if name == "ip":
        return CHANGE if any(a in ("add", "del", "delete", "set", "flush", "change",
                                   "replace", "append") for a in args) else READ
    if name == "efibootmgr":
        return READ if all(a in ("-v", "--verbose") for a in args) else CHANGE
    if name == "btrfs":
        return READ if args[:2] in (["subvolume", "list"], ["subvolume", "show"],
                                    ["filesystem", "show"], ["filesystem", "df"],
                                    ["filesystem", "usage"]) else CHANGE
    if name in READ_SUBCOMMANDS:
        allowed = READ_SUBCOMMANDS[name]
        words = [a for a in args if not a.startswith("-") or a in allowed]
        # snapper -c root list: the -c takes a value.
        if name == "snapper" and args[:1] in (["-c"], ["--config"]):
            words = [a for a in args[2:] if not a.startswith("-")]
        # hyprctl -j monitors, and pactl list short sinks.
        return READ if words and words[0] in allowed else CHANGE
    return CHANGE


def text_kind(text, cwd, depth=0):
    if depth > 6:
        return CHANGE
    try:
        commands = tokenize(text)
    except CannotParse:
        return CHANGE
    moved = any(words[:1] == ["cd"] for words, _, _ in commands)
    if depth == 0 and len(commands) > 1 and any(
            program_kind(words[0], words[1:]) == OUTWARD for words in each_command(text)):
        # One change in the same line would hide the push, and the owner would not be asked.
        if judge_parts(commands, text, cwd) == CHANGE:
            raise Refused("A push goes in a command of its own, so that the owner is asked about it.")
        return OUTWARD
    return judge_parts(commands, text, cwd, depth)


def judge_parts(commands, text, cwd, depth=0):
    moved = any(words[:1] == ["cd"] for words, _, _ in commands)
    kind = READ
    for words, redirects, _ in commands:
        for op, dest in redirects:
            if not op.startswith((">", "&>", "<>")) or dest in ("/dev/null", "&1", "&2",
                                                                "1", "2"):
                continue
            # The shell has not expanded ~ or a variable at this point.
            dest = os.path.expanduser(dest)
            if ("$" in dest or (moved and not os.path.isabs(dest))
                    or not is_free(dest, cwd)):
                return CHANGE
        for word in words:
            for inner in substitutions(word):
                if text_kind(inner, cwd, depth + 1) == CHANGE:
                    return CHANGE
        real = strip_wrappers(words)
        if not real:
            continue
        # A program called ls in some other folder could do anything.
        if "/" in real[0] and not real[0].startswith(SAFE_PROGRAM_DIRS):
            return CHANGE
        found = program_kind(base(real[0]), real[1:])
        if found == CHANGE:
            return CHANGE
        if found == OUTWARD:
            kind = OUTWARD
    return kind


# ---------------------------------------------------------------- hard limits

def each_command(text, depth=0):
    """Every simple command in the text, wrappers such as sudo removed, as word lists."""
    if depth > 6:
        return
    try:
        commands = tokenize(text)
    except CannotParse:
        return
    for words, _, _ in commands:
        for word in words:
            for inner in substitutions(word):
                yield from each_command(inner, depth + 1)
        real = strip_wrappers(words)
        if real:
            yield [base(real[0])] + real[1:]


def removes_packages(words):
    if words[0] not in PACKAGE_TOOLS:
        return False
    return any(re.fullmatch(r"-R\w*", a) or a == "--remove" for a in words[1:])


def check_rescue_command(text):
    """Rescue pieces stay: the LTS kernel, the boot loader, snapshots and their menu."""
    why = ("This could remove the rescue kernel, the boot menu or the snapshots, which "
           "must stay. If it is really needed, the owner runs it by hand.")
    for words in each_command(text):
        name, args = words[0], words[1:]
        if removes_packages(words) and any(
                re.sub(r"^[\w-]+/", "", a) in RESCUE_PACKAGES for a in args):
            raise Refused(why)
        if name == "systemctl" and any(a in ("disable", "mask", "stop") for a in args) \
                and any(u in a for a in args for u in RESCUE_UNITS):
            raise Refused(why)
        if name == "snapper" and any(a in ("delete", "rm", "remove", "delete-config")
                                     for a in args):
            raise Refused(why)
        if name in REMOVERS | {"btrfs", "mv"}:
            for a in args:
                path = os.path.normpath(a) if a.startswith("/") else ""
                if path == "/boot" or path.startswith(("/boot/", "/.snapshots")) \
                        or "/.snapshots" in a:
                    raise Refused(why)


def personal_target(path, cwd):
    """True if the path is in the owner's home, but not a hidden settings folder,
    ~/Projects, or Claude's own space. Those are covered by home snapshots.
    The owner allowed deleting anything inside ~/Projects on 13 Nov 2026."""
    full = resolve(path, cwd)
    if not (full + "/").startswith(OWNER_HOME + "/") or is_free(full, cwd):
        return False
    if full.startswith(OWNER_HOME + "/Projects/"):
        return False
    rest = full[len(OWNER_HOME):].strip("/")
    return rest == "" or not rest.startswith(".")


def check_personal_files(text, cwd):
    """Never delete the owner's personal files."""
    why = ("This could delete the owner's personal files, which is never allowed. "
           "If it is really needed, the owner does it by hand.")
    for words in each_command(text):
        name, args = words[0], words[1:]
        targets = []
        if name in REMOVERS:
            targets = [a for a in args if not a.startswith("-") and a not in ("trash", "rm")]
        elif name == "find" and any(a in ("-delete", "-exec", "-execdir") for a in args):
            targets = [a for a in args if not a.startswith("-")][:1] or ["."]
        elif name == "rsync" and any(a.startswith("--delete") for a in args):
            targets = [a for a in args if not a.startswith("-")][-1:]
        for t in targets:
            t = os.path.expanduser(t.replace("$HOME", OWNER_HOME).replace("${HOME}", OWNER_HOME))
            if "$" in t:
                raise Refused("Name the path to delete plainly, without a variable, "
                              "so the personal files rule can check it.")
            if personal_target(t, cwd):
                raise Refused(why)


SECRETS_WHY = ("This names the owner's secrets (ssh or gpg keys, the keyring, a browser "
               "profile, Claude Desktop's data or saved credentials). Claude neither reads "
               "nor changes them, as everything Claude reads goes to Anthropic. If it is "
               "really needed, the owner does it by hand.")


SECRET_PROGRAMS_WHY = ("This program hands out secrets (tokens, passwords, keys or "
                       "snapshot contents) without naming a file. " + SECRETS_WHY.split(". ", 1)[1])
GLOB_CHARS = re.compile(r"[*?\[{]")


def secrets_full():
    return [OWNER_HOME + "/" + s for s in SECRET_PATHS] + list(SECRET_ABSOLUTE)


def full_path(path, cwd):
    path = path.replace("${HOME}", OWNER_HOME).replace("$HOME", OWNER_HOME)
    if path == "~" or path.startswith("~/"):
        path = OWNER_HOME + path[1:]
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd or ".", path))


def secret_path(path, cwd):
    """True if the path is one of the owner's secrets, or inside one."""
    full = full_path(path, cwd)
    for p in (full, os.path.realpath(full)):
        if os.path.basename(p) in CLAUDE_LOGINS:
            return True
        for s in secrets_full():
            if p == s or p.startswith(s + "/"):
                return True
    return False


def holds_secret(path, cwd):
    """True if the folder is a parent of a secret: reading it whole reads the secret."""
    full = full_path(path, cwd)
    for p in (full, os.path.realpath(full)):
        prefix = p.rstrip("/") + "/"
        if re.fullmatch(re.escape(PROJECT_ROOMS) + r"(?:[^/]+/(?:claude/)?)?", prefix):
            return True  # a project window's room holds its own Claude login
        if any(s.startswith(prefix) for s in secrets_full()):
            return True
    return False


BRACE_LIMIT = 64


def braces(word):
    """Brace expansion, as the shell does it: a{b,c}d is abd and acd. Past BRACE_LIMIT
    results the word is left as it is, so a long command cannot stall the hook; it is
    then still checked as a wildcard pattern."""
    out, todo = [], [word]
    while todo:
        w = todo.pop()
        m = re.search(r"\{([^{}]*,[^{}]*)\}", w)
        if not m:
            out.append(w)
        else:
            todo += [w[:m.start()] + c + w[m.end():] for c in m[1].split(",")]
        if len(out) + len(todo) > BRACE_LIMIT:
            return [word]
    return out


def glob_reaches_secret(pattern, cwd):
    """True if a wildcard pattern could name a secret or something inside one."""
    for p in braces(pattern):
        full = full_path(p, cwd)
        if not GLOB_CHARS.search(full):
            if secret_path(full, cwd):
                return True
            continue
        parts = full.strip("/").split("/")
        for s in secrets_full():
            sparts = s.strip("/").split("/")
            if "**" in parts:
                # ** reaches any depth: if the parts before it could match the start of the
                # secret's path, the pattern can reach into it (wildcards in those parts too).
                head = parts[:parts.index("**")]
                n = min(len(head), len(sparts))
                if all(fnmatch.fnmatchcase(sparts[i], head[i]) for i in range(n)):
                    return True
                continue
            if len(parts) >= len(sparts) and all(
                    fnmatch.fnmatchcase(a, b) for a, b in zip(sparts, parts)):
                return True
    return False


def secret_tails():
    """The last parts of each secret, as named from inside its parent folders: for
    .config/gh, both gh and .config/gh."""
    tails = set()
    for s in SECRET_PATHS:
        parts = s.split("/")
        for i in range(len(parts)):
            tails.add("/".join(parts[i:]))
    return tails


def names_secret_relative(word):
    """After a cd the hook cannot follow: does a relative word start with a secret's tail?"""
    if word.startswith(("/", "~", "$", "-")):
        return False
    w = word[2:] if word.startswith("./") else word
    return any(w == t or w.startswith(t + "/") for t in secret_tails())


def gives_out_secrets(words):
    """Programs that print secrets without naming a file."""
    name, args = words[0], words[1:]
    if name == "gh" and args[:2] == ["auth", "token"]:
        return True
    if name == "gh" and args[:2] == ["auth", "status"] and \
            any(a in ("-t", "--show-token") for a in args):
        return True
    if name == "secret-tool" and args[:1] in (["lookup"], ["search"]):
        return True
    if name == "pass" or (name == "gopass" and args[:1] != ["--version"]):
        return True
    if name in ("gpg", "gpg2") and any(a.startswith(("--export-secret", "--decrypt")) or a == "-d"
                                       for a in args):
        return True
    if name == "git" and "credential" in args and any(a in ("fill", "get") for a in args):
        return True
    if name == "kubectl" and "config" in args and "--raw" in args:
        return True
    if name == "snapper" and any(a in ("diff", "xadiff") for a in args):
        # Prints the contents of changed files. The home config holds the owner's secrets;
        # the root config (snapper's default) does not.
        for i, a in enumerate(args):
            if a in ("-c", "--config") and i + 1 < len(args) and args[i + 1] == "home":
                return True
            if a in ("-chome", "--config=home"):
                return True
        return False
    if name in ("printenv", "history"):
        return True  # tokens can sit in the environment; history holds typed passwords
    if name == "env" and all(a.startswith("-") for a in args):
        return True  # env with no command prints the whole environment
    if name == "fish" and "-c" in args and any("history" in a for a in args):
        return True
    return False


def folder_reader_targets(words):
    """The folders a whole-folder reader would read, or [] if it does not read whole folders.
    "." stands for the folder the command runs in."""
    name, args = words[0], words[1:]
    if name not in FOLDER_READERS:
        return []
    takes_value = VALUE_FLAGS.get(name, set())
    flags, plain, skip = [], [], False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a.startswith("-") and a != "-":
            flags.append(a)
            if a in takes_value:
                skip = True  # its value is not a folder or the pattern
                if a in ("-e", "-f", "--regexp", "--file"):
                    flags.append("-e")
        else:
            plain.append(a)
    if name in ("grep", "egrep", "fgrep", "zgrep", "ugrep", "diff"):
        if not any(f in ("--recursive", "--dereference-recursive") or
                   (not f.startswith("--") and re.search(r"[rR]", f)) for f in flags):
            return []
        if name == "diff":
            return plain
        uses_e = any(f in ("-e", "-f") or f.startswith(("--regexp", "--file")) for f in flags)
        return (plain if uses_e else plain[1:]) or ["."]
    if name in ("rg", "ag", "ack"):
        uses_e = any(f in ("-e", "-f") or f.startswith(("--regexp", "--file")) for f in flags)
        return (plain if uses_e else plain[1:]) or ["."]
    if name == "find":
        reads = any(a in ("-exec", "-execdir", "-ok", "-okdir") for a in args)
        start, opening = [], True
        for a in args:
            if opening and (a in ("-L", "-H", "-P") or a.startswith(("-O", "-D"))):
                continue  # options before the start folders
            opening = False
            if a.startswith(("-", "(", "!")):
                break
            start.append(a)
        return (start or ["."]) if reads else []
    if name in ("tar", "bsdtar"):
        creates = "--create" in args or any(
            a.startswith("-") and not a.startswith("--") and "c" in a[1:] for a in args) or (
            bool(args) and not args[0].startswith("-") and "c" in args[0])
        if not creates:
            return []
        files = [a for i, a in enumerate(plain) if not (i == 0 and not args[0].startswith("-"))]
        return files or ["."]
    if name == "cp":
        if not any(f in ("-r", "-R", "-a", "--recursive", "--archive") or
                   (not f.startswith("--") and re.search(r"[rRa]", f)) for f in flags):
            return []
        if "-t" in args or any(f.startswith("--target-directory") for f in flags):
            return plain  # -t names the destination, so every plain word is a source
        return plain[:-1]
    if name in ("rsync", "scp", "rclone"):
        return plain[:-1] or plain
    if name == "zip":
        return plain[1:] if any(f in ("-r", "--recurse-paths") for f in flags) else []
    if name == "7z":
        return plain[2:] if plain[:1] == ["a"] else []
    return []


def each_command_with_folder(text, cwd, depth=0, feeds=False):
    """Every simple command as (words, redirect targets, folder it runs in, folder known?,
    piped in?, output used?), following cd where the guard's own moved_to can, and looking
    inside $( ), sh -c and eval. "Output used" is true inside $( ), whose output becomes
    another command's words."""
    if depth > 6:
        return
    try:
        commands = tokenize(text)
    except CannotParse:
        return
    here, known = cwd, True
    for words, redirects, piped in commands:
        for word in words + [d for op, d in redirects if op != "<<text"]:
            for inner in substitutions(word):
                yield from each_command_with_folder(inner, here, depth + 1, feeds=True)
        # A wrapper with nothing to wrap (env alone prints the environment) is itself the command.
        real = strip_wrappers(words) or [w for w in words if not re.match(r"^\w+=", w)]
        if real:
            name = base(real[0])
            yield [name] + real[1:], [d for op, d in redirects if op not in (
                "<<body", "<<text")], here, known, piped, feeds
            if name in SHELLS and "-c" in real[1:-1]:
                inner = real[real.index("-c") + 1]
                yield from each_command_with_folder(inner, here, depth + 1, feeds)
            elif name == "eval":
                yield from each_command_with_folder(" ".join(real[1:]), here, depth + 1, feeds)
        if real and base(real[0]) in ("cd", "pushd", "popd"):
            args = real[1:]
            # A cd the hook can follow: a plain folder, or none (home). Otherwise the
            # folder is unknown from here on, and relative names are checked against
            # every place a secret could be named from.
            plain = base(real[0]) != "popd" and len(args) <= 1 and not (
                args and (re.search(r"[$`*?\[{]", args[0]) or args[0] == "-"))
            here = kiln_guard.moved_to(words, here, cwd) or cwd
            known = known and plain


def check_secrets(text, cwd):
    """Refuse a command that could read or change one of the owner's secrets: by naming it,
    by wildcards or braces that reach it, by reading a whole parent folder, by a cd into a
    parent first, or with a program that hands secrets out. Not airtight: a script that
    builds the path itself, or a program not listed, can still get there. It is a fence
    against accidents and the obvious ways, not a wall; the deny rules in
    60-kiln-secrets.json are the second layer."""
    folder_why = ("Reading or copying a whole folder that holds the owner's secrets reads "
                  "them too. Search a folder below it. " + SECRETS_WHY.split(". ", 1)[1])
    last_find_holds = False
    for words, redirects, here, known, piped, feeds in each_command_with_folder(text, cwd):
        if gives_out_secrets(words):
            raise Refused(SECRET_PROGRAMS_WHY)
        # find lists names; fed to xargs or into $( ) the names are opened. So a find over a
        # folder that holds secrets must not feed another command.
        if words[0] == "find":
            start = []
            for a in words[1:]:
                if a in ("-L", "-H", "-P") or (not start and a.startswith(("-O", "-D"))):
                    continue
                if a.startswith(("-", "(", "!")):
                    break
                start.append(a)
            holds = any(holds_secret(s, here) or secret_path(s, here) or
                        (GLOB_CHARS.search(s) and glob_reaches_secret(s, here))
                        for s in (start or ["."]))
            # The tokenizer splits $( ) into separate commands, so any $( or backtick in
            # the text counts as feeding (careful: it may refuse a harmless find too).
            if holds and (feeds or "$(" in text or "`" in text):
                raise Refused(folder_why)
            last_find_holds = holds
        elif piped and words[0] in FEEDERS and last_find_holds:
            raise Refused(folder_why)
        elif not piped:
            last_find_holds = False
        for w in words[1:] + redirects:
            for part in [w] + re.split(r"[=:,]", w):
                if not part:
                    continue
                if GLOB_CHARS.search(part):
                    if glob_reaches_secret(part, here):
                        raise Refused(SECRETS_WHY)
                elif secret_path(part, here) or (not known and names_secret_relative(part)):
                    raise Refused(SECRETS_WHY)
        for target in folder_reader_targets(words):
            if GLOB_CHARS.search(target):
                if glob_reaches_secret(target, here) or any(
                        holds_secret(GLOB_CHARS.split(full_path(t, here))[0].rsplit("/", 1)[0]
                                     or "/", "/")
                        for t in braces(target)):
                    raise Refused(folder_why)
            elif holds_secret(target, here) or secret_path(target, here):
                raise Refused(folder_why)
    end = r"($|[\s/\"';|&)])"
    for secret in SECRET_PATHS:  # home-relative: named from ~, $HOME or a parent folder
        if re.search(r"(^|[\s/\"'=:~])" + re.escape(secret) + end, text):
            raise Refused(SECRETS_WHY)
    for secret in SECRET_ABSOLUTE:  # system paths: only with their leading slash, so the
        if re.search(r"(^|[\s\"'=:])" + re.escape(secret) + end, text):  # word root is fine
            raise Refused(SECRETS_WHY)


# ---------------------------------------------------------------- judging

def judge(payload):
    """Returns (kind, plain English text, command to log)."""
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd")
    tool = payload.get("tool_name")
    if tool in READ_TOOLS:
        # Reading changes nothing: only the secrets rule applies.
        for key in ("file_path", "notebook_path"):
            value = tool_input.get(key)
            if isinstance(value, str) and secret_path(value, cwd):
                raise Refused(SECRETS_WHY)
        if tool in ("Grep", "Glob"):
            # Both search a whole folder: it must not be, or hold, a secret.
            folder = tool_input.get("path") or cwd or "."
            if not isinstance(folder, str) or secret_path(folder, cwd) or holds_secret(folder, cwd):
                raise Refused("Searching a folder that holds the owner's secrets reads them "
                              "too. Search a folder below it. " + SECRETS_WHY.split(". ", 1)[1])
            for key in ("pattern", "glob"):
                value = tool_input.get(key)
                if tool == "Grep" and key == "pattern":
                    continue  # Grep's pattern is the text searched for, not a path
                if isinstance(value, str) and value and (
                        glob_reaches_secret(value, folder) or
                        any(s in value for s in SECRET_PATHS)):
                    raise Refused(SECRETS_WHY)
        return READ, "", ""
    command = tool_input.get("command")
    if isinstance(command, str):
        check_secrets(command, cwd)
        check_rescue_command(command)
        check_personal_files(command, cwd)
        kind = text_kind(command, cwd)
        if kind == READ:
            return READ, "", ""
        said = " ".join(str(tool_input.get("description") or "").split())
        if len(said) < 10:
            raise Refused("This changes the system, so say in plain English what it "
                          "does, in the command's description.")
        return kind, said, command
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str):
        return READ, "", ""
    if secret_path(path, cwd):
        raise Refused(SECRETS_WHY)
    full = resolve(path, cwd)
    if full.startswith(("/boot/", "/.snapshots/")):
        raise Refused("Files in /boot and /.snapshots are not edited by hand. The boot "
                      "menu is made by limine-snapper-sync and the kernel packages.")
    if is_free(full, cwd):
        return READ, "", ""
    said = last_words(payload.get("transcript_path")) or "Change the file %s" % full
    return CHANGE, said, "Change the file %s" % full


def last_words(transcript):
    """What Claude last said to the owner, as the explanation for a file edit."""
    try:
        with open(transcript, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 200_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return ""
    for line in reversed(lines):
        try:
            entry = json.loads(line)
            parts = entry["message"]["content"] if entry.get("type") == "assistant" else []
            texts = [p["text"] for p in parts
                     if isinstance(p, dict) and p.get("type") == "text"]
        except (ValueError, KeyError, TypeError):
            continue
        if texts:
            return " ".join(texts[-1].split())[:300]
    return ""


# ---------------------------------------------------------------- snapshots and log

def snapper(config, *args):
    done = subprocess.run(["sudo", "-n", "snapper", "-c", config, *args],
                          capture_output=True, text=True, timeout=120, check=False)
    if done.returncode != 0:
        raise RuntimeError("snapper %s failed: %s" % (config, done.stderr.strip()))
    return done.stdout.strip()


def snapshot_before(said):
    text = "kiln: " + said[:80]
    return {c: snapper(c, "create", "--type", "pre", "--print-number",
                       "--cleanup-algorithm", "number", "--description", text)
            for c in ("root", "home")}


def snapshot_after(before):
    return {c: snapper(c, "create", "--type", "post", "--pre-number", str(n),
                       "--print-number", "--cleanup-algorithm", "number",
                       "--description", "after")
            for c, n in before.items()}


def numbers(snaps):
    return "[root %s home %s]" % (snaps["root"], snaps["home"])


def new_entry(word, said, command, snaps):
    """Adds the first lines for a change. Returns its number."""
    stamp = time.strftime("%Y-%m-%d %H:%M")
    with open(LOG, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        number = sum(bool(re.match(r"^\S+ \S+  #\d+ (?:CHANGE|OUTWARD|ASKED|BUILDER) ", line))
                     for line in f) + 1
        where = numbers(snaps) if snaps else "[no snapshot]"
        f.write("%s  #%d %s %s %s\n" % (stamp, number, word, where, said))
        f.write("    command: %s\n" % " ".join(command.split())[:300])
    return number


def add_line(number, word, snaps=None):
    with open(LOG, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write("%s  #%d %s%s\n" % (time.strftime("%Y-%m-%d %H:%M"), number, word,
                                    " " + numbers(snaps) if snaps else ""))


def pending_file(payload):
    name = re.sub(r"[^A-Za-z0-9_-]", "_", str(payload.get("tool_use_id") or "unknown"))
    return os.path.join(PENDING, name + ".json")


BIG = re.compile(r"\b(?:pacman|paru|yay)\b[^;&|\n]*\s-S\w*u|linux-cachyos|nvidia|limine")


def proc_info(pid):
    """(name, parent pid, start time) of a process, or None once it cannot be read."""
    try:
        with open("/proc/%d/comm" % pid) as f:
            comm = f.read().strip()
        with open("/proc/%d/stat" % pid) as f:
            fields = f.read().rsplit(")", 1)[1].split()
        return comm, int(fields[1]), fields[19]  # field 22 of stat: start time, against PID reuse
    except (OSError, IndexError, ValueError):
        return None


def claude_process():
    """(pid, start time) of the Claude Code window this hook runs under, or None."""
    pid = os.getppid()
    for _ in range(12):
        info = proc_info(pid)
        if info is None:
            return None
        comm, parent, start = info
        if comm == "claude":
            return pid, start
        if parent <= 1:
            return None
        pid = parent
    return None


# ---------------------------------------------------------------- builder accounts

# The GermOS builder (owner, 29 Nov 2026; docs/BUILDER.md) runs as its own account, listed with
# its project folder in a root-owned file, inside a sealed system unit. The fence is the
# operating system (no sudo, no polkit, no other home, no devices, no LAN); the checks below
# are a guard against accidents. The owner's account gets the operator's rules; a listed
# account gets builder rules; any other account (root included) is refused every change.
BUILDERS = "/etc/kiln/builders"
BUILDER_LOGS = LOG_DIR + "/builders"
OWNER_UID = 1000
BUILDER_SYSTEM = re.compile(
    r"(?:^|[\s;&|(`/'\"])(?:sudo|su|doas|pkexec|run0|systemctl|systemd-run|loginctl|busctl|gdbus|"
    # No package managers here: the builder has no root, so installs cannot happen, and the words
    # refused harmless queries such as `pacman -Ss` twice on 29 Nov 2026.
    r"dbus-send|crontab|ssh|scp|"
    r"rsync|chsh|passwd|gsettings|dconf|hyprctl|wpctl|pactl|nmcli|ufw|mount|umount|udisksctl|"
    r"fwupdmgr|kiln-\S+)(?=[\s;&|)`'\"]|$)|(?:^|[\s;&|(`'\"])(?:/usr/local/bin/)?(?:undo|restore)(?=[\s'\"]|$)"
    r"(?<!git restore)")
REDIRECT = re.compile(r"(?:>>?|\btee(?:\s+-a)?)\s*['\"]?([^\s;&|'\"<>]+)")

def account_role(uid=None, builders=None):
    """("operator", None, None), ("builder", account, folder) or ("other", None, None)."""
    import pwd
    uid = os.getuid() if uid is None else uid
    if uid == OWNER_UID:
        return "operator", None, None
    try:
        text = builders if builders is not None else open(BUILDERS).read()
    except OSError:
        text = ""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2 or line.lstrip().startswith("#"):
            continue
        try:
            if pwd.getpwnam(parts[0]).pw_uid == uid and parts[1].startswith("/home/" + parts[0] + "/"):
                return "builder", parts[0], os.path.realpath(parts[1])
        except KeyError:
            continue
    return "other", None, None


def inside(path, folder):
    return (path + "/").startswith(folder + "/") and "/.git/" not in path + "/"


def builder_own(account, folder):
    """The folders a builder may change: its project, its scratchpad, its Claude memory."""
    home = "/home/" + account
    return (folder, "/tmp/claude-%d" % os.getuid(),
            home + "/.claude/projects/" + folder.replace("/", "-"))


def builder_runs_system(command):
    """True if the command names a system or account program (BUILDER_SYSTEM, over the whole text, so sudo
    after a wrapper, inside bash -c, eval, xargs, find -exec or a pipe into a shell is still seen). The one
    exception (30 Nov 2026): a document written by one plain command, so "no undo line" in it is not the
    undo command. Its body is left out only when (reviewer, 30 Nov 2026): the text is one command, with no
    pipe or chain; its first words are exactly cat, tee or git commit (no wrapper, assignment or git option
    before them); it has one here-document, whose end word is quoted; the body occurs once in the text; and
    the rest holds no $ or backtick and no "((". Anything else is judged on the whole text."""
    try:
        commands = tokenize(command)
    except CannotParse:
        commands = None
    if commands and len(commands) == 1 and "((" not in command:
        words, redirects, _ = commands[0]
        heredocs = [(op, body) for op, body in redirects if op in ("<<body", "<<text")]
        sink = words[:1] in (["cat"], ["tee"]) or words[:2] == ["git", "commit"]
        if sink and len(heredocs) == 1 and heredocs[0][0] == "<<text" and heredocs[0][1]:
            body = heredocs[0][1]
            i = command.find(body)
            if i >= 0 and i == command.rfind(body):
                rest = command[:i] + command[i + len(body):]
                if not re.search(r"[$`]", rest):
                    return bool(BUILDER_SYSTEM.search(rest))
    return bool(BUILDER_SYSTEM.search(command))


def builder_check(payload, account, folder):
    """Refuses what a builder may not do (a guard against accidents; the fence is the OS)."""
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or folder
    own = builder_own(account, folder)
    why = ("A builder changes only its own project folder (%s). Stop and report it to Kiln's "
           "operator; never move a refused command into a script." % folder)
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if isinstance(path, str) and not any(inside(resolve(path, cwd), f) for f in own):
        raise Refused(why)
    command = tool_input.get("command")
    if not isinstance(command, str):
        return
    message = (" If the words were only a commit message, write it to a file in the project "
               "and use git commit -F.")
    if not inside(resolve(cwd, folder), folder):
        raise Refused(why + " Run commands from inside the project folder.")
    if builder_runs_system(command):
        raise Refused("A builder runs no system or account commands. " + why + message)
    # No text check of git's settings: the operator never runs git in the builder's copy (commits come back
    # only as bundles), and inside the unit a planted git setting can only act as the builder itself. The
    # check refused a plain `find -not -path ./.git/*` (29 Nov 2026).
    # Real output targets, read as the shell reads them (a > inside quotes is not one); only when the
    # text cannot be read is every > in it taken as a target (29 Nov 2026: a sed pattern was refused).
    try:
        targets = []
        for words, redirects, _ in tokenize(command):
            targets += [d for op, d in redirects if op.startswith((">", "&>", "<>"))]
            real = strip_wrappers(words)
            if real and base(real[0]) == "tee":
                targets += [a for a in real[1:] if not a.startswith("-")]
    except CannotParse:
        targets = REDIRECT.findall(command)
    for target in targets:
        if target.startswith("&") or target in ("/dev/null", "/dev/stdout", "/dev/stderr"):
            continue
        full = resolve(os.path.expanduser(target), cwd)
        if not any(inside(full, f) for f in own) and not full.startswith("/tmp/"):
            raise Refused(why)
    # No check of paths merely named in a command: other homes are hidden by the unit (ProtectHome), and the
    # builder's own home is reset before every run (builder-run.sh). Text checks of that kind could not follow
    # a `cd` and stopped two items on plain reads (29 Nov 2026).


def builder_log(account, kind, said, command):
    """One line per builder change in its own append-only log, never in changes.log."""
    with open(os.path.join(BUILDER_LOGS, account + ".log"), "a") as f:
        f.write("%s  %s %s\n    command: %s\n" % (time.strftime("%Y-%m-%d %H:%M"), kind, said,
                                                  " ".join(str(command).split())[:300]))


def hook_builder(payload, account, folder, kind, said, command):
    check_helper(payload)
    builder_check(payload, account, folder)
    if kind == OUTWARD:
        raise Refused("A builder never pushes or sends anything out. Commit locally and say the "
                      "work is ready; the owner's yes goes to Kiln's operator.")
    builder_log(account, "CHANGE" if kind == CHANGE else kind, said, command)
    return 0  # no decision: Claude Code's own permission check still judges the call


# ---------------------------------------------------------------- project windows

# Places a project window must not be able to write, and doors it must not find. `undo` covers
# the system and ~/.config only, so work that provably stays outside both needs no snapshot.
# The home folder in there is empty but for what the launcher puts in, so ~/.claude and ~/.config
# (which steer other windows and the desktop) must not even be there.
WALLED_PLACES = ("/", "/etc", "/usr", "/var", "/var/log/kiln", "/boot", "/home", OWNER_HOME,
                 OWNER_HOME + "/Projects", OWNER_HOME + "/Projects/kiln", OWNER_HOME + "/.local/bin")
WALLED_DOORS = ("/run/user/%d" % OWNER_UID, "/run/dbus", "/run/systemd/private", "/run/systemd/system",
                OWNER_HOME + "/.claude", OWNER_HOME + "/.config", OWNER_HOME + "/.ssh")


def missing_walls():
    """What keeps this process from being walled in. Empty only when every wall stands."""
    missing = []
    try:
        with open("/proc/self/status") as f:
            if not re.search(r"^NoNewPrivs:\s*1$", f.read(), re.M):
                missing.append("programs could still gain rights")
        with open("/proc/1/comm") as f:
            if f.read().strip() in ("systemd", "init"):
                missing.append("the other programs of this machine are in sight")
        for place in WALLED_PLACES:
            if not os.statvfs(place).f_flag & os.ST_RDONLY:
                missing.append(place + " is not read-only")
    except OSError as why:
        missing.append("could not look: %s" % why)
    return missing + [door + " is there" for door in WALLED_DOORS if os.path.lexists(door)]


def project_window():
    """The project's name if this window is walled in to one project, else None."""
    if os.getuid() != OWNER_UID or missing_walls():
        return None
    name = os.environ.get("KILN_PROJECT", "")
    return name if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) else None


PROJECT_WHY = ("This is a project window: it changes only its own project folder. Pushing, sending and "
               "changing the machine are done elsewhere. Commit here, and write what is needed in the "
               "project's status page for the owner.")


# Programs that can send something out. For these the hook gives no answer, so Claude Code's own check judges them.
SENDERS = re.compile(r"(?:^|[\s;&|(`/'\"])(?:curl|wget|nc|ncat|socat|ssh|scp|sftp|rsync|gh|claude)(?=[\s;&|)`'\"]|$)")


def hook_project(name, kind, said, command):
    if kind == OUTWARD:
        raise Refused(PROJECT_WHY)
    try:
        with open(PROJECT_ROOMS + name + "/claude/kiln-changes.log", "a") as f:
            f.write("%s  %s\n    command: %s\n" % (time.strftime("%Y-%m-%d %H:%M"), said,
                                                 " ".join(str(command).split())[:300]))
    except OSError:
        pass  # A note only: git holds the project's history.
    if SENDERS.search(str(command)):
        return 0
    # An answer is given, unlike for the builder: these windows work with nobody there to press yes.
    # Behind it stand the walls, git, and the launcher's home snapshot each hour.
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "allow",
        "permissionDecisionReason": "Walled in to the project %s." % name}}))
    return 0


def project_session(name):
    print("This is a project window for %s, walled in by the system (docs/PROJECTS.md in Kiln's repo). "
          "The machine rules about being the superuser do not apply here:\n"
          "- You can change only ~/Projects/%s, /tmp and this project's own cache. The rest is read-only.\n"
          "- No sudo, no installing, no desktop, no real sound, no push. If the project needs one, write it "
          "in its status page under NEEDS THE OWNER, and go on with other work.\n"
          "- Your helpers may write here too. Give each its own git worktree inside the project folder, so "
          "that two never write the same files.\n"
          "- There is no snapshot and no undo here: commit to git often. /tmp and the build folder are in no "
          "safety copy at all: keep notes in the project.\n"
          "- Rust's build files are in %s%s/build, not in target. Count that folder in any check of disk space, "
          "and run cargo clean in a worktree before you remove it. When the disk fills up, this window is paused.\n"
          "- Other projects may be running beside this one." % (name, name, PROJECT_ROOMS, name))
    return 0


def cmd_walls():
    """Run inside the walls by `project NAME --check`: tries the doors, does not trust the setup."""
    import socket
    import stat
    name = os.environ.get("KILN_PROJECT", "")
    projects = OWNER_HOME + "/Projects/"
    bad = missing_walls()

    def can_write(where):
        probe = os.path.join(where, ".kiln-wall-try-%d" % os.getpid())
        try:
            os.close(os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            os.unlink(probe)
            return True
        except OSError:
            return False

    room = PROJECT_ROOMS + name
    bad += ["cannot write in " + p for p in (projects + name, "/tmp", "/dev/shm", room + "/claude",
                                             room + "/cache", room + "/cargo", room + "/build") if not can_write(p)]
    outside = [projects + d for d in os.listdir(projects) if d != name]
    outside += [PROJECT_ROOMS + d for d in os.listdir(PROJECT_ROOMS)]  # the room itself holds its parts
    bad += ["can write in " + p for p in outside + [OWNER_HOME, "/var/tmp", "/run", "/srv"]
            if os.path.isdir(p) and can_write(p)]
    bad += ["another project's room is in sight: " + d for d in os.listdir(PROJECT_ROOMS) if d != name]
    for number in filter(str.isdigit, os.listdir("/proc")):
        if os.path.lexists("/proc/%s/root/run/user/%d" % (number, OWNER_UID)):
            bad.append("a way out through program " + number)
    if subprocess.run(["sudo", "-n", "true"], capture_output=True, check=False).returncode == 0:
        bad.append("sudo works")
    for secret in [OWNER_HOME + "/" + p for p in SECRET_PATHS if not p.startswith(".claude")]:
        # Only whether the door opens: nothing is read from it, and no name in it is shown.
        if os.access(secret, os.R_OK):
            bad.append("a secret place can be opened: " + secret)
    for device in os.listdir("/dev"):
        mode = os.lstat("/dev/" + device).st_mode
        if stat.S_ISBLK(mode) or re.match(r"tty[A-Z]", device):
            bad.append("a device is in reach: " + device)
    for host, port, what in (("127.0.0.1", os.environ.get("KILN_TRY_PORT"), "this machine's own services"),
                             ("192.168.1.1", 53, "the home network")):
        try:
            socket.create_connection((host, int(port or 0)), timeout=2).close()
            bad.append("can reach " + what)
        except (OSError, ValueError):
            pass
    try:
        with socket.create_server(("127.0.0.1", 0)) as own:
            socket.create_connection(own.getsockname(), timeout=2).close()
    except OSError as why:
        bad.append("cannot reach its own test server: %s" % why)
    try:
        socket.create_server(("127.0.0.1", 9995)).close()
        bad.append("can take GermOS's port")
    except OSError:
        pass
    try:
        socket.getaddrinfo("api.anthropic.com", 443)
    except OSError as why:
        bad.append("no name lookup: %s" % why)
    for line in bad:
        print("WRONG: " + line)
    print("Walls of %s: %s" % (name, "NOT SAFE" if bad else "OK"))
    return 1 if bad else 0


def process_alive(pid, start):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[19] == start
    except (OSError, IndexError):
        return False


def check_helper(payload):
    """Helpers, that is subagents, only read and report. The operator acts."""
    if payload.get("agent_id") or payload.get("agent_type"):
        raise Refused("Only the operator changes the machine; helper agents are read-only. "
                      "Report back to the operator instead.")


def claim_operator(payload):
    """One Claude window at a time makes changes, so each snapshot and undo belongs to
    one known change. Another window takes over once this one has closed, or has made
    no change for OPERATOR_IDLE seconds."""
    me = claude_process()
    now = time.time()
    with open(OPERATOR, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            held = json.load(f)
        except ValueError:
            held = {}
        other = held.get("pid")
        # A window that cannot be identified never takes the lock from a live one.
        if (other and (not me or [other, held.get("start")] != list(me))
                and process_alive(other, held.get("start"))
                and now - held.get("time", 0) < OPERATOR_IDLE):
            raise Refused(
                "Another Claude window is the operator: it made a change at %s. Only one "
                "window changes the machine at a time. Carry on in that window, close it, "
                "or wait until it has made no change for %d minutes."
                % (time.strftime("%H:%M", time.localtime(held["time"])), OPERATOR_IDLE // 60))
        f.seek(0)
        f.truncate()
        json.dump({"pid": me[0] if me else None, "start": me[1] if me else None,
                   "session": payload.get("session_id"), "time": now}, f)


def notify(text):
    """A desktop notice for something big. Never stops the hook."""
    try:
        subprocess.run(["notify-send", "--app-name=Kiln", "Kiln", text],
                       capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


# ---------------------------------------------------------------- hooks

def guard_blocks(payload):
    """True if the disk guard, which runs beside this hook, will block the call. Then
    this hook does nothing, so a blocked command leaves no snapshot or open log entry."""
    try:
        kiln_guard.decide(payload, kiln_guard.Disks())
    except Exception:  # The guard blocks on any error too.
        return True
    return False


def sweep_pending(now=None):
    """Closes log entries whose after step never came, for example a call that another
    hook blocked or that the owner declined. They are marked NOTRUN, so undo skips them."""
    now = now or time.time()
    try:
        names = os.listdir(PENDING)
    except OSError:
        return
    for name in names:
        path = os.path.join(PENDING, name)
        try:
            if not name.endswith(".json") or now - os.path.getmtime(path) < STALE:
                continue
            with open(path) as f:
                number = json.load(f)["number"]
            os.unlink(path)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        add_line(number, "NOTRUN")


def hook_pre(payload):
    role, account, folder = account_role()
    kind, said, command = judge(payload)
    if role == "builder" and payload.get("tool_name") not in READ_TOOLS:
        builder_check(payload, account, folder)  # also for what judge() calls free
    if kind == READ or guard_blocks(payload):
        return 0
    project = project_window() if role == "operator" else None
    if project:
        return hook_project(project, kind, said, command)
    if role == "builder":
        return hook_builder(payload, account, folder, kind, said, command)
    if role == "other":
        raise Refused("Only the owner's account (Kiln's operator) and the builder accounts in "
                      "%s change things through Claude Code on Kiln." % BUILDERS)
    sweep_pending()
    check_helper(payload)
    claim_operator(payload)
    snaps = snapshot_before(said) if kind == CHANGE else None
    number = new_entry("CHANGE" if snaps else "OUTWARD", said, command, snaps)
    with open(pending_file(payload), "w") as f:
        json.dump({"number": number, "snaps": snaps, "said": said, "command": command}, f)
    if kind == OUTWARD:
        decision, note = "ask", "This cannot be undone, so the owner decides."
    else:
        decision, note = "allow", "Snapshot taken."
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": "Change #%d: %s. %s" % (number, said.rstrip("."), note),
    }}))
    return 0


def rescue_entry(menu_text, root_uuid=""):
    """Reads the boot menu's top-level rescue entry. Returns (files, problem): the files it
    loads as (path under /, BLAKE2b-512 or ""), and what is wrong with the entry itself, or
    "". limine.conf names them `path:` (kernel) and `module_path:` (initramfs) as
    boot():/folder/file#hash, and limine refuses a file whose hash differs. Only a
    128-character hash (BLAKE2b-512) is compared; another length (BLAKE3 is 64) only needs
    the file. Only the top-level entry counts, not the copies in the snapshot entries.
    Kept the same as kiln-watch's copy; a test checks the two agree."""
    files, inside, found, kernel, initramfs, protocol, cmdline = [], False, False, False, False, "", ""
    for line in menu_text.splitlines():
        word = line.strip()
        if word.startswith("/"):
            inside = word == RESCUE_ENTRY
            found = found or inside
            continue
        if not inside:
            continue
        key, _, value = word.partition(":")
        value = value.strip()
        if key in ("path", "module_path"):
            if not value.startswith("boot():/") or ".." in value:
                return [], "a file line in the rescue entry is not on the boot partition"
            name, _, digest = value[len("boot():"):].partition("#")
            digest = digest.lower()
            files.append(("/boot" + name, digest if len(digest) == 128 else ""))
            kernel = kernel or key == "path"
            initramfs = initramfs or key == "module_path"
        elif key == "protocol":
            protocol = value
        elif key == "cmdline":
            cmdline = value
    if not found:
        return [], "the rescue LTS entry is not in the boot menu"
    if not (kernel and initramfs):
        return [], "the rescue entry has no kernel or no initramfs line"
    if protocol != "linux":
        return [], "the rescue entry's protocol is not linux"
    words = cmdline.split()
    if "rootflags=subvol=/@" not in words or (root_uuid and "root=UUID=" + root_uuid not in words):
        return [], "the rescue entry does not start this system (root= or rootflags= is wrong)"
    return files, ""


def rescue_problem():
    """"" when the rescue LTS kernel would boot: the boot menu has its entry, the entry
    starts this system, and every file it loads is there with the hash the menu expects.
    Otherwise what is wrong. (Not /boot/vmlinuz-*: limine-mkinitcpio-hook keeps kernels in
    /boot/<machine-id>/, and a kernel upgrade removes the installer's old copies.)"""
    done = subprocess.run(["sudo", "-n", "cat", BOOT_MENU], capture_output=True,
                          timeout=20, check=False)
    if done.returncode != 0:
        return "the boot menu could not be read"
    found = subprocess.run(["findmnt", "-n", "-o", "UUID", "/"], capture_output=True,
                           text=True, timeout=20, check=False)
    lines = [l.strip() for l in found.stdout.splitlines() if l.strip()] if found.returncode == 0 else []
    files, problem = rescue_entry(done.stdout.decode("utf-8", "replace"), lines[0] if lines else "")
    if problem:
        return problem
    sums = subprocess.run(["sudo", "-n", "b2sum", "--"] + [p for p, _ in files],
                          capture_output=True, text=True, timeout=60, check=False)
    have = {}
    for line in sums.stdout.splitlines():
        digest, _, path = line.partition("  ")
        have[path] = digest.lower()
    for path, want in files:
        if path not in have:
            return "a file the rescue entry loads is missing: %s" % path
        if want and have[path] != want:
            return "a file the rescue entry loads does not match the menu's checksum: %s" % path
    return ""


def pacman_alive():
    """A pacman process is running. Its lock file alone is not enough: a killed pacman
    leaves the lock behind, and that must not switch the rescue check off."""
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open("/proc/%s/comm" % pid) as f:
                    if f.read().strip() == "pacman":
                        return True
            except OSError:
                pass
    return False


def pacman_running(wait=30):
    """True if pacman is still updating after `wait` seconds. Mid-update, a kernel file can
    be new while the menu still has the old hash, which is not a fault."""
    for _ in range(wait):
        if not (os.path.exists(PACMAN_LOCK) and pacman_alive()):
            return False
        time.sleep(1)
    return os.path.exists(PACMAN_LOCK) and pacman_alive()


def hook_post(payload):
    if account_role()[0] != "operator" or project_window():
        return 0  # builders and project windows take no snapshots and have no pending changes
    try:
        with open(pending_file(payload)) as f:
            record = json.load(f)
        os.unlink(pending_file(payload))
    except OSError:
        return 0  # Not a change this hook logged.
    snaps, number = record["snaps"], record["number"]
    failed = payload.get("hook_event_name") == "PostToolUseFailure"
    word = "FAILED" if failed else "DONE"
    if (payload.get("tool_input") or {}).get("run_in_background"):
        add_line(number, "BACKGROUND")  # Still running, so no after snapshot yet.
    elif snaps:
        add_line(number, word, snapshot_after(snaps))
    else:
        add_line(number, word)
    if BIG.search(record.get("command") or ""):
        notify("Change #%d %s: %s" % (number, "failed" if failed else "done",
                                       record.get("said", "")))
    if snaps and pacman_running():
        add_line(number, "NOTE rescue check skipped: pacman was still running after 30 s")
    elif snaps:
        problem = rescue_problem()
        if problem:
            notify("The rescue kernel may not boot: %s." % problem)
            print("The rescue LTS kernel may not boot: %s. Tell the owner now, then find out "
                  "why and fix it, or run undo. (Not mid-update: pacman had finished.)" % problem,
                  file=sys.stderr)
            return 2
    return 0


def hook_session(payload):
    """Prints what changed since the last session. Claude reads it and tells the owner."""
    project = project_window()
    if project:
        return project_session(project)
    try:
        with open(LAST_SESSION) as f:
            since = f.read().strip()
    except OSError:
        since = ""
    role, account, folder = account_role()
    if role == "other":
        print("Kiln: this account is neither the owner's nor a builder in %s, so it may change "
              "nothing through Claude Code here." % BUILDERS)
        return 0
    if role != "operator":  # A builder: no summary, and the owner's next summary keeps its start.
        print("Kiln: you are the builder account %s, started by Kiln's operator in a sealed unit "
              "(no root, no other home, no LAN). Kiln's operator rules do not apply to you: change "
              "only %s, and report anything else to the operator." % (account or os.getuid(), folder))
        return 0
    sweep_pending()
    now = time.strftime("%Y-%m-%d %H:%M")
    if (payload or {}).get("source") not in ("resume", "compact", "clear"):
        try:
            with open(LAST_SESSION, "w") as f:
                f.write(now + "\n")
        except OSError:
            pass
    changes, packages = [], []
    try:
        with open(LOG) as f:
            changes = [l.rstrip() for l in f
                       if re.match(r"^\S+ \S+  #", l) and l[:16] >= since[:16]]
    except OSError:
        pass
    try:
        with open(PACMAN_LOG) as f:
            for line in f:
                m = re.match(r"^\[(\S{16})\S*\] \[ALPM\] (installed|upgraded|removed) (.*)$",
                             line)
                if m and m[1].replace("T", " ") >= since[:16]:
                    packages.append("%s %s" % (m[2], m[3]))
    except OSError:
        pass
    lines = ["Kiln: since the last session (%s):" % (since or "first session"),
             "%d change log lines, %d package changes." % (len(changes), len(packages))]
    lines += changes[-20:]
    if packages:
        lines.append("Packages, last 15:")
        lines += packages[-15:]
    try:
        with open(WATCH_REPORT) as f:
            lines += ["", "The watcher's last report:"] + [l.rstrip() for l in f if l.strip()][:30]
    except OSError:
        lines += ["", "No report from the watcher (kiln-watch.timer) yet."]
    try:
        with open(SENTRY_REPORT) as f:
            lines += ["", "The sentry's last report:"] + [l.rstrip() for l in f if l.strip()][:30]
    except OSError:
        lines += ["", "No report from the sentry (kiln-sentry.timer) yet."]
    lines.append("Tell the owner briefly what changed, in plain words, and anything the "
                 "watcher or the sentry says needs attention.")
    print("\n".join(lines))
    return 0


# ---------------------------------------------------------------- undo

# undo never rolls back files inside the owner's secrets (browser profiles, keys, Claude
# Desktop's data): the same list the secrets rule uses, so the two cannot drift apart.
BROWSERS = re.compile(r"^/home/[^/]+/(?:%s)(?:/|$)" % "|".join(re.escape(s) for s in SECRET_PATHS))
SETTINGS = re.compile(r"^/home/[^/]+/\.config/")


def read_changes(path=None):
    """Every change that took snapshots and has not been undone, oldest first."""
    entries = {}
    with open(path or LOG) as f:
        for line in f:
            m = re.match(r"^\S+ \S+  #(\d+) (ASKED|CHANGE|DONE|FAILED|BACKGROUND|UNDONE|NOTRUN|"
                         r"EMPTY|RESTORED)(?: \[root (\d+) home (\d+)\])?(?: (.*))?$",
                         line.rstrip("\n"))
            if not m:
                continue
            number, word = int(m[1]), m[2]
            if word == "RESTORED":
                entries.clear()  # Earlier changes no longer match the system.
            elif word in ("ASKED", "CHANGE") and m[3]:
                entries[number] = {"number": number, "said": m[5] or "", "root": m[3],
                                   "home": m[4], "ran": False, "root2": "0", "home2": "0"}
            elif number not in entries:
                continue
            elif word in ("UNDONE", "EMPTY", "NOTRUN"):
                del entries[number]
            elif word not in ("ASKED", "CHANGE"):
                entries[number]["ran"] = True
                if m[3]:
                    entries[number].update(root2=m[3], home2=m[4])
    return [e for _, e in sorted(entries.items()) if e["ran"]]


def changed_settings(listing):
    """From snapper's status lines: files under ~/.config, leaving out browsers."""
    out = []
    for line in listing.splitlines():
        path = line.split(" ", 1)[-1]
        if SETTINGS.match(path) and not BROWSERS.match(path):
            out.append(path)
    return out


def root_snapper(config, *args):
    done = subprocess.run(["snapper", "-c", config, *args], capture_output=True,
                          text=True, timeout=1800, check=False)
    if done.returncode != 0:
        raise RuntimeError("snapper %s %s failed: %s" % (config, args[0], done.stderr.strip()))
    return done.stdout


def find_last(changes):
    """The newest change that really changed something. Others are marked EMPTY,
    because a command that only read can be mistaken for a change."""
    for entry in reversed(changes):
        system = root_snapper("root", "status",
                              "%s..%s" % (entry["root"], entry["root2"])).splitlines()
        settings = changed_settings(root_snapper(
            "home", "status", "%s..%s" % (entry["home"], entry["home2"])))
        if system or settings:
            return entry, system, settings
        add_line(entry["number"], "EMPTY")
    return None, [], []


def cmd_undo(argv):
    if os.geteuid() != 0:
        print("undo must run as root. Use the undo command.")
        return 1
    try:
        changes = read_changes()
    except OSError:
        changes = []
    last, system, settings = find_last(changes)
    if last is None:
        print("There is no change to undo.")
        return 0
    root_range = "%s..%s" % (last["root"], last["root2"])
    home_range = "%s..%s" % (last["home"], last["home2"])

    print("Change #%d: %s" % (last["number"], last["said"]))
    print("This restores %d system files and %d settings files." % (len(system), len(settings)))
    print("Your other files, and the kernels in /boot, are not touched.")
    if last["root2"] == "0":
        print("This change ran in the background, so everything since it started goes back.")
    if "--yes" not in argv:
        if not sys.stdin.isatty():
            print("Nothing was changed. Run undo in a terminal, or add --yes.")
            return 1
        if input("Go ahead? (y/n) ").strip().lower() != "y":
            print("Nothing was changed.")
            return 0

    for config in ("root", "home"):
        root_snapper(config, "create", "--cleanup-algorithm", "number",
                     "--description", "before undo of change #%d" % last["number"])
    root_snapper("root", "undochange", root_range)
    if settings:
        root_snapper("home", "undochange", home_range, *settings)
    add_line(last["number"], "UNDONE")
    print("Done. Change #%d is undone. If the desktop still looks wrong, log out and in "
          "again, or restart the machine." % last["number"])
    return 0


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command == "undo":
        try:
            return cmd_undo(argv[2:])
        except (RuntimeError, OSError, subprocess.SubprocessError) as why:
            print("undo failed: %s" % why)
            return 1
    if command == "rescue":
        problem = rescue_problem()
        print("Rescue LTS kernel: %s" % (problem or "would boot (entry, system and checksums match)"))
        return 1 if problem else 0
    if command == "walls":
        return cmd_walls()
    if command == "session":
        try:
            raw = sys.stdin.read() if not sys.stdin.isatty() else ""
            return hook_session(json.loads(raw) if raw.strip() else {})
        except BaseException:  # A summary must never stop a session starting.
            return 0
    if command not in ("pre", "post"):
        print(__doc__)
        return 64
    try:
        payload = json.load(sys.stdin)
        return hook_pre(payload) if command == "pre" else hook_post(payload)
    except Refused as why:
        print("Kiln rules: blocked. %s" % why, file=sys.stderr)
        return 2
    except BaseException as why:  # A change must not run without its snapshot.
        if command == "post":
            print("Kiln rules: the after step hit an error: %r" % why, file=sys.stderr)
            return 1
        print("Kiln rules: blocked, because the rules hook hit an error: %r" % why,
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

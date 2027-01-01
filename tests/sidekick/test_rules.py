#!/usr/bin/python3
"""Tests for the rules hook. No snapshots are taken and no real log is touched."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path[:0] = [os.path.join(ROOT, "guard"), os.path.join(ROOT, "sidekick")]
import kiln_rules as r

REPO = os.path.expanduser("~/Projects/kiln")
HOME = r.OWNER_HOME


def kind(command, cwd=REPO):
    return r.text_kind(command, cwd)


class Commands(unittest.TestCase):
    def test_reads(self):
        for c in ("ls -l /etc", "cat /etc/fstab | grep root", "git status -sb",
                  "git log --oneline -3", "git add . && git commit -m x",
                  "systemctl is-active sshd", "systemctl --failed",
                  "hyprctl -j monitors", "hyprctl clients", "wpctl status",
                  "pactl list short sinks", "sudo snapper -c root list",
                  "pacman -Q linux-cachyos", "pacman -Qi vim", "pacman -Ss vim",
                  "pacman -Si vim", "paru -Ss foo", "pacman -F libfoo.so", "checkupdates",
                  "nvidia-smi", "ip -br addr", "journalctl -b -p err", "find /etc -name x",
                  "sed -n 1,5p f", "echo hi > /dev/null", "ls 2>/dev/null",
                  "for f in a b; do cat $f; done", "echo hi > notes.txt", "/usr/bin/ls",
                  "date +%s", "hostname", "ss -tln", "set -e",
                  "sudo python3 /usr/local/lib/kiln-guard/kiln_guard.py status",
                  'X="$(cat /etc/fstab)"; echo "$X"'):
            self.assertEqual(kind(c), r.READ, c)

    def test_changes(self):
        for c in ("sudo pacman -S vim", "sudo pacman -Syu", "pacman -Rns vim",
                  "paru -S foo", "yay foo", "sudo pacman -Fy", "rm -rf /etc/foo", "touch x",
                  "echo hi > /etc/motd", "echo hi >> ~/.bashrc", "sed -i s/a/b/ f",
                  "systemctl restart sshd", "hyprctl dispatch exit", "hyprctl reload",
                  "wpctl set-volume 60 0.5", "git reset --hard", "git checkout main",
                  "git -c core.pager=x log", "git log --output=/etc/x",
                  "git config user.name x", "find . -delete", "find . -exec rm {} ;",
                  "ip link set eno2 down", "efibootmgr -o 0000",
                  "sudo btrfs subvolume delete /x", "sort -o /etc/x y",
                  "awk 'BEGIN{system(\"reboot\")}'", "python3 x.py", "unknownprogram",
                  'X="$(rm -rf /etc/foo)"', "cd /etc; echo hi > motd", "curl -o x y",
                  "sudo tee /etc/motd", "sed 's/a/b/w /etc/x' f", "echo hi > $HOME/x",
                  "echo hi > ../outside", "./ls", "/tmp/x/cat f", "journalctl --vacuum-size=1M",
                  "date -s 2020-01-01", "hostname other", "ss -K",
                  "sudo python3 /usr/local/lib/kiln-guard/kiln_guard.py lock"):
            self.assertEqual(kind(c), r.CHANGE, c)

    def test_push_is_outward(self):
        self.assertEqual(kind("git push origin main"), r.OUTWARD)
        self.assertEqual(kind("git status; git push"), r.OUTWARD)
        for c in ("git push; rm x", "touch a && git push", "cd /tmp; git -c a=b push > ~/log"):
            with self.assertRaises(r.Refused, msg=c):  # the owner must be asked about a push
                kind(c)

    def test_rescue_pieces(self):
        for c in ("sudo pacman -R linux-cachyos-lts",
                  "sudo pacman -Rns linux-cachyos-lts-nvidia-open",
                  "sudo pacman -Rdd cachyos/limine", "yay -R snapper", "pacman -R snap-pac",
                  "sudo pacman --remove limine-snapper-sync",
                  "sudo systemctl disable --now limine-snapper-sync.service",
                  "sudo systemctl mask snapper-cleanup.timer",
                  "sudo snapper -c root delete 3", "sudo snapper -c home delete-config",
                  "sudo rm -rf /boot/somewhere", "rm /boot/limine.conf", "sudo rm -rf /boot",
                  "sudo btrfs subvolume delete /.snapshots/3/snapshot",
                  "sudo rm -rf /.snapshots/4", "sudo mv /boot/limine.conf /tmp",
                  "echo $(sudo pacman -R limine)"):
            with self.assertRaises(r.Refused, msg=c):
                r.check_rescue_command(c)
        for c in ("ls /boot", "sudo cat /boot/limine.conf", "pacman -Qi linux-cachyos-lts",
                  "sudo pacman -S linux-cachyos-lts", "sudo pacman -Syu", "rm /tmp/boot",
                  "sudo pacman -R vim", "sudo systemctl restart limine-snapper-sync",
                  "sudo snapper -c root list", "sudo systemctl disable bluetooth"):
            r.check_rescue_command(c)

    def test_personal_files(self):
        for c, cwd in (("rm ~/Documents/x.pdf", REPO), ("rm -rf /home/indy/Pictures", REPO),
                       ("rm -rf ~", REPO), ("rm notes.txt", HOME + "/Documents"),
                       ("sudo rm -rf $HOME/Music", REPO), ("rm -rf $SOMEWHERE", REPO),
                       ("find ~/Downloads -name '*.iso' -delete", REPO),
                       ("rsync -a --delete /tmp/x/ ~/Videos/", REPO),
                       ("rm -rf ~/Projects", REPO), ("rm -rf /home/indy/Projects/", REPO),
                       ("gio trash ~/Desktop/a", REPO), ("shred ~/secret.txt", REPO)):
            with self.assertRaises(r.Refused, msg=c):
                r.check_personal_files(c, cwd)
        for c in ("rm -rf build", "rm ~/.cache/foo", "rm -rf ~/.config/old-app",
                  "rm -rf /tmp/claude-%d/x" % os.getuid(), "rm /etc/motd",
                  "rm ~/Projects/kiln/x", "rm -rf ~/Projects/other-project",
                  "rm -rf /home/indy/Projects/a/b.txt", "cp ~/Documents/a /tmp/a", "find ~ -name x",
                  "rsync -a ~/Music/ /tmp/m/"):
            r.check_personal_files(c, REPO)


    def test_secrets(self):
        for c, cwd in (("cat ~/.ssh/id_ed25519", REPO), ("ls /home/indy/.ssh", REPO),
                       ("cat .ssh/known_hosts", HOME), ("cd ~ && cat .ssh/config", REPO),
                       ("sudo cp $HOME/.gnupg/pubring.kbx /tmp/", REPO),
                       ("tar czf /tmp/k.tgz ~/.local/share/keyrings", REPO),
                       ("sqlite3 '/home/indy/.config/google-chrome/Default/Login Data' .dump", REPO),
                       ("grep -r token ~/.config/Claude", REPO), ("cat ${HOME}/.netrc", REPO),
                       ("echo key >> ~/.ssh/authorized_keys", REPO),
                       ("python3 -c \"print(open('/home/indy/.mozilla/x').read())\"", REPO),
                       ("rsync -a ~/.config/gh/ /tmp/gh/", REPO), ("ls -la ~/.aws", REPO),
                       # The reviewer's cases, 17 Nov 2026: parent folders, cd, wildcards,
                       # braces, programs that hand secrets out, and the extra places.
                       ("grep -r token ~/.config", REPO), ("grep -rn x ~", REPO),
                       ("grep -R password .", HOME), ("rg token", HOME + "/.config"),
                       ("tar czf /tmp/h.tgz ~", REPO), ("cp -r ~/.config /tmp/c", REPO),
                       ("sudo rsync -a /home/ /tmp/h/", REPO),
                       ("find ~/.local -name '*' -exec cat {} +", REPO),
                       ("cd ~/.config && cat gh/hosts.yml", REPO),
                       ("cd \"$X\" && cat keyrings/login.keyring", REPO),
                       ("cat ~/.ssh*/id_ed25519", REPO), ("cat ~/.s?h/x", REPO),
                       ("cat ~/{.ssh,.gnupg}/x", REPO), ("cat < ~/.netrc", REPO),
                       ("gh auth token", REPO), ("gh auth status --show-token", REPO),
                       ("sudo snapper -c home diff 10..11", REPO),
                       ("secret-tool lookup service x", REPO), ("pass show email", REPO),
                       ("gpg --export-secret-keys -a", REPO), ("git credential fill", REPO),
                       ("ls ~/.cache/kiln-keyring-backup", REPO), ("cat ~/.claude.json", REPO),
                       ("cat ~/.claude/.credentials.json", REPO),
                       ("tail ~/.local/share/fish/fish_history", REPO),
                       ("sudo ls /home/.snapshots/12/snapshot/indy", REPO),
                       ("echo $(cat ~/.ssh/id_ed25519)", REPO),
                       # Second review, 17 Nov 2026
                       ("cat ~/.s*/**", REPO), ("sudo sh -c 'grep -r token ~/.config'", REPO),
                       ("bash -c \"cd ~/.config && cat gh/hosts.yml\"", REPO),
                       ("eval grep -r token ~", REPO),
                       ("find ~/.config -type f | xargs grep token", REPO),
                       ("grep token $(find ~/.config -type f)", REPO),
                       ("tar --zstd -cf /tmp/h.tar.zst ~", REPO),
                       ("tar -I zstd -cf /tmp/h.tar.zst ~/.config", REPO),
                       ("find -L ~/.config -exec cat {} +", REPO),
                       ("cp -r -t /tmp/d ~/.config", REPO), ("diff -r ~/.config /tmp/c", REPO),
                       ("printenv", REPO), ("env", REPO), ("history", REPO),
                       ("fish -c 'history search x'", REPO),
                       ("snapper -c home diff 1..2 /home/indy/x", REPO),
                       # The system's own secrets (owner, 17 Nov 2026)
                       ("sudo cat /etc/shadow", REPO), ("sudo cat /etc/gshadow-", REPO),
                       ("sudo ls /etc/NetworkManager/system-connections", REPO),
                       ("sudo cat /etc/ssh/ssh_host_ed25519_key", REPO),
                       ("sudo ls -la /root", REPO), ("sudo grep -r psk= /etc", REPO),
                       ("sudo cat /etc/ssh/ssh_host_*_key", REPO)):
            with self.assertRaises(r.Refused, msg=c):
                r.check_secrets(c, cwd)
        for c in ("ls ~/.config/hypr", "cat /etc/ssh/sshd_config", "systemctl status sshd",
                  "pacman -Q openssh gnupg", "cat ~/.config/chrome-flags.conf",
                  "ls /etc/opt/chrome/policies/managed", "git push origin v2",
                  "cat ~/.local/share/applications/google-chrome.desktop", "echo sshd",
                  "grep -rn kiln .", "grep -r x ~/Projects/kiln", "rg token sidekick",
                  "find ~ -name '*.md'", "tar czf /tmp/k.tgz ~/Projects/kiln",
                  "cd kernel && cat build.sh", "cat ~/.config/hypr/config/*.lua",
                  "cp -r config/hypr /tmp/h", "sudo snapper -c root list",
                  "snapper -c home status 10..11", "gh pr list", "grep x file.txt",
                  "cp ~/.config/chrome-flags.conf /tmp/", "du -sh ~/.cache/kiln-kernel",
                  # Second review: ordinary searches that the first rework refused
                  "grep -rn -C 2 \"/home/indy\" sidekick/",
                  "grep -r --include '*.py' /home/indy .", "rg -g '*.py' /home/indy",
                  "sudo snapper -c root diff 5..6 /etc/hosts", "snapper status 5..6",
                  "find ~/.cache/kiln-kernel -name '*.log' | xargs grep -l error",
                  "env LC_ALL=C sort file", "sh -c 'ls /tmp'", "echo {a,b}{c,d}{e,f}{g,h}" * 4,
                  "sudo cat /etc/ssh/sshd_config", "cat /etc/ssh/ssh_host_ed25519_key.pub",
                  "sudo grep -rn auth /etc/pam.d", "cat /etc/NetworkManager/NetworkManager.conf",
                  "cat /etc/passwd", "sudo ls /etc/sudoers.d"):
            r.check_secrets(c, REPO)

    def test_deny_rules_match_the_list(self):
        """The deny rules in secrets-settings.json are built from the hook's own list."""
        with open(os.path.join(REPO, "sidekick", "secrets-settings.json")) as f:
            deny = json.load(f)["permissions"]["deny"]
        want = []
        for full in [HOME + "/" + s for s in r.SECRET_PATHS] + list(r.SECRET_ABSOLUTE):
            for tool in ("Read", "Edit"):
                want += ["%s(/%s)" % (tool, full), "%s(/%s/**)" % (tool, full)]
        self.assertEqual(deny, want)

    def test_secret_files_and_read_tools(self):
        for tool, ti in (("Read", {"file_path": HOME + "/.ssh/id_ed25519"}),
                         ("Read", {"file_path": "~/.gnupg/trustdb.gpg"}),
                         ("Grep", {"pattern": "password", "path": HOME + "/.config/Claude"}),
                         ("Glob", {"pattern": "**/*", "path": HOME + "/.mozilla"}),
                         ("Glob", {"pattern": HOME + "/.ssh/*"}),
                         ("Write", {"file_path": HOME + "/.ssh/authorized_keys", "content": "x"}),
                         ("Edit", {"file_path": HOME + "/.config/google-chrome/Local State"}),
                         ("Grep", {"pattern": "token", "path": HOME}),
                         ("Grep", {"pattern": "token", "path": HOME + "/.config"}),
                         ("Grep", {"pattern": "x", "path": REPO, "glob": HOME + "/.ssh/*"}),
                         ("Glob", {"pattern": "**/*.json", "path": HOME + "/.config"}),
                         ("Glob", {"pattern": HOME + "/.s?h/*"})):
            with self.assertRaises(r.Refused, msg="%s %s" % (tool, ti)):
                r.judge({"tool_name": tool, "tool_input": ti, "cwd": REPO})
        for tool, ti in (("Read", {"file_path": "/etc/ssh/sshd_config"}),
                         ("Read", {"file_path": HOME + "/.config/hypr/hyprland.lua"}),
                         ("Grep", {"pattern": "ssh", "path": REPO}),
                         ("Glob", {"pattern": "**/*.md", "path": REPO})):
            self.assertEqual(r.judge({"tool_name": tool, "tool_input": ti, "cwd": REPO})[0],
                             r.READ, msg="%s %s" % (tool, ti))


class Judge(unittest.TestCase):
    def test_description_needed(self):
        with self.assertRaises(r.Refused):
            r.judge({"tool_input": {"command": "sudo pacman -S vim"}, "cwd": REPO})
        with self.assertRaises(r.Refused):
            r.judge({"tool_input": {"command": "sudo pacman -S vim", "description": "pacman"},
                     "cwd": REPO})
        got = r.judge({"tool_input": {"command": "sudo pacman -S vim",
                                      "description": "Install the vim editor"}, "cwd": REPO})
        self.assertEqual(got[:2], (r.CHANGE, "Install the vim editor"))

    def test_read_needs_no_description(self):
        self.assertEqual(r.judge({"tool_input": {"command": "ls"}, "cwd": REPO})[0], r.READ)

    def test_files(self):
        def file_kind(path):
            return r.judge({"tool_input": {"file_path": path}, "cwd": REPO})[0]
        self.assertEqual(file_kind(REPO + "/HANDOVER.md"), r.READ)
        self.assertEqual(file_kind("/tmp/claude-%d/x" % os.getuid()), r.READ)
        self.assertEqual(file_kind("/etc/motd"), r.CHANGE)
        self.assertEqual(file_kind(os.path.expanduser("~/.config/hypr/hyprland.lua")), r.CHANGE)
        self.assertEqual(file_kind(os.path.expanduser("~/.claude/settings.json")), r.CHANGE)
        self.assertEqual(file_kind(REPO + "/.git/hooks/pre-commit"), r.CHANGE)
        self.assertEqual(file_kind(REPO + "/../outside"), r.CHANGE)
        for path in ("/boot/limine.conf", "/.snapshots/6/info.xml"):
            with self.assertRaises(r.Refused):
                file_kind(path)

    def test_last_words(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "text", "text": "This  sets the\nvolume."},
                {"type": "tool_use", "name": "Edit"}]}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": "ok"}}) + "\n")
            f.write("not json\n")
        self.assertEqual(r.last_words(f.name), "This sets the volume.")
        os.unlink(f.name)
        self.assertEqual(r.last_words("/nonexistent"), "")
        self.assertEqual(r.last_words(None), "")


class Flow(unittest.TestCase):
    """The hooks and the log, with snapper and notices replaced."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        r.LOG = self.dir + "/changes.log"
        r.PENDING = self.dir
        r.OPERATOR = self.dir + "/operator.json"
        self.window = (100, "1")
        self.alive = {(100, "1")}
        self.real_proc = r.claude_process, r.process_alive
        self.real_guard = r.guard_blocks
        r.guard_blocks = lambda payload: False
        r.claude_process = lambda: self.window
        r.process_alive = lambda pid, start: (pid, start) in self.alive
        self.count = {"root": 10, "home": 20}
        self.notices = []
        self.real = r.snapper, r.rescue_problem, r.notify, r.pacman_running

        def fake(config, *args):
            self.count[config] += 1
            return str(self.count[config])
        r.snapper = fake
        r.rescue_problem = lambda: ""
        r.pacman_running = lambda: False
        r.notify = self.notices.append

    def tearDown(self):
        r.snapper, r.rescue_problem, r.notify, r.pacman_running = self.real
        r.claude_process, r.process_alive = self.real_proc
        r.guard_blocks = self.real_guard

    def pre(self, payload):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(r.hook_pre(payload), 0)
        text = out.getvalue()
        return json.loads(text)["hookSpecificOutput"] if text else None

    def run_change(self, tool_id, event="PostToolUse", command="sudo pacman -S vim", **extra):
        payload = {"tool_use_id": tool_id, "cwd": REPO, "hook_event_name": event,
                   "tool_input": {"command": command,
                                  "description": "Install the vim editor", **extra}}
        self.decision = self.pre(payload)
        return payload

    def test_change_runs_without_asking(self):
        self.run_change("a")
        self.assertEqual(self.decision["permissionDecision"], "allow")
        self.assertIn("Snapshot taken", self.decision["permissionDecisionReason"])

    def test_done_then_undoable(self):
        r.hook_post(self.run_change("a"))
        got = r.read_changes(r.LOG)
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["root"], got[0]["root2"]), ("11", "12"))
        self.assertEqual((got[0]["home"], got[0]["home2"]), ("21", "22"))
        self.assertEqual(got[0]["said"], "Install the vim editor")

    def test_blocked_later_is_not_undoable(self):
        self.run_change("a")  # The post hook never came.
        self.assertEqual(r.read_changes(r.LOG), [])

    def test_failed_can_be_undone(self):
        r.hook_post(self.run_change("a", event="PostToolUseFailure"))
        self.assertEqual(len(r.read_changes(r.LOG)), 1)

    def test_background_goes_back_to_now(self):
        r.hook_post(self.run_change("a", run_in_background=True))
        got = r.read_changes(r.LOG)
        self.assertEqual((got[0]["root2"], got[0]["home2"]), ("0", "0"))

    def test_undone_is_skipped(self):
        r.hook_post(self.run_change("a"))
        r.hook_post(self.run_change("b"))
        self.assertEqual(r.read_changes(r.LOG)[-1]["number"], 2)
        r.add_line(2, "UNDONE")
        self.assertEqual(r.read_changes(r.LOG)[-1]["number"], 1)

    def test_push_asks_and_has_no_snapshot(self):
        payload = {"tool_use_id": "p", "cwd": REPO, "hook_event_name": "PostToolUse",
                   "tool_input": {"command": "git push", "description": "Send to GitHub"}}
        decision = self.pre(payload)
        r.hook_post(payload)
        self.assertEqual(decision["permissionDecision"], "ask")
        self.assertEqual(self.count, {"root": 10, "home": 20})
        self.assertEqual(r.read_changes(r.LOG), [])

    def test_numbers_count_outward_too(self):
        r.hook_post(self.run_change("a"))
        self.pre({"tool_use_id": "p", "cwd": REPO,
                  "tool_input": {"command": "git push", "description": "Send to GitHub"}})
        r.hook_post(self.run_change("b"))
        self.assertEqual([e["number"] for e in r.read_changes(r.LOG)], [1, 3])

    def test_post_of_a_read_does_nothing(self):
        self.assertEqual(r.hook_post({"tool_use_id": "none"}), 0)

    def test_missing_rescue_kernel_is_reported(self):
        r.rescue_problem = lambda: "a file the rescue entry loads is missing: /boot/x"
        self.assertEqual(r.hook_post(self.run_change("a")), 2)
        self.assertTrue(any("rescue" in n for n in self.notices))

    def test_rescue_not_judged_mid_update(self):
        r.rescue_problem = lambda: "a file the rescue entry loads does not match"
        r.pacman_running = lambda: True
        self.assertEqual(r.hook_post(self.run_change("a")), 0)

    def test_rescue_entry_from_the_menu(self):
        for name, args, want in RESCUE_CASES:
            with self.subTest(name):
                files, problem = r.rescue_entry(*args)
                self.assertEqual(bool(problem), want is None, problem)
                if want is not None:
                    self.assertEqual(files, want)


    def test_big_change_sends_a_notice(self):
        r.hook_post(self.run_change("a", command="sudo pacman -Syu"))
        self.assertEqual(len(self.notices), 1)
        r.hook_post(self.run_change("b"))
        self.assertEqual(len(self.notices), 1)


    def test_helper_cannot_change(self):
        payload = {"tool_use_id": "h", "cwd": REPO, "agent_id": "a1", "agent_type": "reviewer",
                   "tool_input": {"command": "sudo pacman -S vim",
                                  "description": "Install the vim editor"}}
        with self.assertRaises(r.Refused):
            r.hook_pre(payload)
        self.assertEqual(self.count, {"root": 10, "home": 20})  # No snapshot taken.

    def test_helper_cannot_push(self):
        payload = {"tool_use_id": "h", "cwd": REPO, "agent_type": "general-purpose",
                   "tool_input": {"command": "git push", "description": "Push to GitHub"}}
        with self.assertRaises(r.Refused):
            r.hook_pre(payload)

    def test_helper_can_read(self):
        payload = {"tool_use_id": "h", "cwd": REPO, "agent_type": "researcher",
                   "tool_input": {"command": "pacman -Qi vim"}}
        self.assertIsNone(self.pre(payload))

    def test_same_window_keeps_working(self):
        self.run_change("a")
        self.run_change("b")
        self.assertEqual(self.decision["permissionDecision"], "allow")

    def test_second_window_is_blocked(self):
        self.run_change("a")
        self.window = (200, "5")
        self.alive.add(self.window)
        with self.assertRaises(r.Refused):
            self.run_change("b")
        self.assertEqual(self.count, {"root": 11, "home": 21})  # Only the first snapshot.

    def test_second_window_takes_over_when_first_closed(self):
        self.run_change("a")
        self.alive.clear()
        self.window = (200, "5")
        self.alive.add(self.window)
        self.run_change("b")
        self.assertEqual(self.decision["permissionDecision"], "allow")

    def test_second_window_takes_over_when_first_idle(self):
        self.run_change("a")
        with open(r.OPERATOR) as f:
            held = json.load(f)
        held["time"] -= r.OPERATOR_IDLE + 1
        with open(r.OPERATOR, "w") as f:
            json.dump(held, f)
        self.window = (200, "5")
        self.alive.add(self.window)
        self.run_change("b")
        self.assertEqual(self.decision["permissionDecision"], "allow")

    def test_reused_pid_is_not_the_same_window(self):
        self.run_change("a")
        self.window = (100, "9")  # Same number, started later: a different process.
        self.alive = {self.window}
        self.run_change("b")
        self.assertEqual(self.decision["permissionDecision"], "allow")


    def test_guard_blocked_leaves_nothing(self):
        r.guard_blocks = lambda payload: True
        self.run_change("a")
        self.assertIsNone(self.decision)
        self.assertEqual(self.count, {"root": 10, "home": 20})  # No snapshot.
        self.assertFalse(os.path.exists(r.LOG))
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".json")], [])

    def test_guard_check_blocks_on_block_or_error(self):
        real = r.kiln_guard.decide, r.kiln_guard.Disks
        try:
            r.kiln_guard.Disks = lambda: None
            r.kiln_guard.decide = lambda payload, disks: None
            self.assertFalse(self.real_guard({}))
            def blocked(payload, disks):
                raise r.kiln_guard.Blocked("no")
            r.kiln_guard.decide = blocked
            self.assertTrue(self.real_guard({}))
            r.kiln_guard.decide = lambda payload, disks: 1 / 0
            self.assertTrue(self.real_guard({}))
        finally:
            r.kiln_guard.decide, r.kiln_guard.Disks = real

    def test_stale_entry_is_closed(self):
        self.run_change("old")  # Its after step never came.
        self.run_change("new")
        path = os.path.join(self.dir, "old.json")
        os.utime(path, (1, 1))
        r.sweep_pending()
        self.assertFalse(os.path.exists(path))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "new.json")))
        with open(r.LOG) as f:
            self.assertIn("#1 NOTRUN", f.read())
        r.hook_post({"tool_use_id": "new", "hook_event_name": "PostToolUse",
                     "tool_input": {"command": "sudo pacman -S vim"}})
        self.assertEqual([e["number"] for e in r.read_changes(r.LOG)], [2])


class Session(unittest.TestCase):
    def test_summary_since_last_session(self):
        folder = tempfile.mkdtemp()
        r.LOG, r.LAST_SESSION = folder + "/changes.log", folder + "/last"
        r.PACMAN_LOG = folder + "/pacman.log"
        r.WATCH_REPORT = folder + "/latest.txt"
        r.SENTRY_REPORT = folder + "/sentry.txt"
        r.PENDING = folder
        with open(r.SENTRY_REPORT, "w") as f:
            f.write("Kiln sentry, 2026-11-13 12:00: clear.\n")
        with open(r.WATCH_REPORT, "w") as f:
            f.write("Kiln watch, 2026-11-13 12:00: 1 thing needs attention.\n\n"
                    "NEEDS ATTENTION: Failed services: foo.service.\n")
        with open(r.LAST_SESSION, "w") as f:
            f.write("2026-11-13 12:00\n")
        with open(r.LOG, "w") as f:
            f.write("2026-11-13 11:00  #1 CHANGE [root 1 home 1] Old one\n")
            f.write("    command: x\n")
            f.write("2026-11-13 13:00  #2 CHANGE [root 3 home 3] New one\n")
        with open(r.PACMAN_LOG, "w") as f:
            f.write("[2026-11-13T11:30:00+0000] [ALPM] upgraded old (1 -> 2)\n")
            f.write("[2026-11-13T12:30:00+0000] [ALPM] upgraded vim (1 -> 2)\n")
            f.write("[2026-11-13T12:30:00+0000] [PACMAN] Running x\n")
        out = io.StringIO()
        with redirect_stdout(out):
            r.hook_session({"source": "startup"})
        text = out.getvalue()
        self.assertIn("New one", text)
        self.assertNotIn("Old one", text)
        self.assertIn("upgraded vim", text)
        self.assertIn("Kiln sentry, 2026-11-13 12:00: clear.", text)
        self.assertIn("NEEDS ATTENTION: Failed services: foo.service.", text)
        self.assertNotIn("upgraded old", text)
        with open(r.LAST_SESSION) as f:
            self.assertNotEqual(f.read().strip(), "2026-11-13 12:00")


class Undo(unittest.TestCase):
    def test_changes_before_a_restore_cannot_be_undone(self):
        folder = tempfile.mkdtemp()
        r.LOG = folder + "/changes.log"
        with open(r.LOG, "w") as f:
            f.write("2026-11-03 10:00  #1 CHANGE [root 11 home 11] Before\n")
            f.write("2026-11-03 10:00  #1 DONE [root 12 home 12]\n")
            f.write("2026-11-03 10:01  #0 RESTORED to snapshot 6\n")
            f.write("2026-11-03 10:02  #2 CHANGE [root 13 home 13] After\n")
            f.write("2026-11-03 10:02  #2 DONE [root 14 home 14]\n")
        self.assertEqual([e["number"] for e in r.read_changes(r.LOG)], [2])

    def test_a_change_that_changed_nothing_is_skipped(self):
        folder = tempfile.mkdtemp()
        r.LOG = folder + "/changes.log"
        for number, root in ((1, 11), (2, 13)):
            with open(r.LOG, "a") as f:
                f.write("2026-11-03 10:00  #%d CHANGE [root %d home %d] Change %d\n"
                        % (number, root, root, number))
            r.add_line(number, "DONE", {"root": root + 1, "home": root + 1})

        real = r.root_snapper
        r.root_snapper = lambda config, command, span: (
            "c..... /etc/motd\n" if config == "root" and span == "11..12" else "")
        try:
            last, system, settings = r.find_last(r.read_changes(r.LOG))
            self.assertEqual(last["number"], 1)
            self.assertEqual((system, settings), (["c..... /etc/motd"], []))
            self.assertEqual([e["number"] for e in r.read_changes(r.LOG)], [1])
            r.add_line(1, "UNDONE")
            self.assertIsNone(r.find_last(r.read_changes(r.LOG))[0])
        finally:
            r.root_snapper = real

    def test_only_settings_are_restored(self):
        listing = "\n".join((
            "c..... /home/indy/.config/hypr/hyprland.lua",
            "+..... /home/indy/.config/my app/new file",
            "c..... /home/indy/.config/mozilla/firefox/prefs.js",
            "c..... /home/indy/.configx/other",
            "c..... /home/indy/Projects/kiln/HANDOVER.md",
            "c..... /home/indy/.git-credentials"))
        self.assertEqual(r.changed_settings(listing), [
            "/home/indy/.config/hypr/hyprland.lua", "/home/indy/.config/my app/new file"])



# Shared with tests/watch/test_watch.py, which checks kiln-watch's copy gives the same answers.
UUID = "cfa7-1"
A, B = "a" * 128, "B" * 128
RESCUE_MENU = "\n".join([
    "/+CachyOS", "  //linux-cachyos", "  path: boot():/m/linux-cachyos/vmlinuz#" + A,
    "  //linux-cachyos-lts", "  comment: rescue", "  protocol: linux",
    "  module_path: boot():/m/linux-cachyos-lts/initramfs#" + B,
    "  path: boot():/m/linux-cachyos-lts/vmlinuz#" + A,
    "  cmdline: quiet rw rootflags=subvol=/@ root=UUID=" + UUID,
    "  //Snapshots", "     ///1031", "     ////linux-cachyos-lts",
    "     path: boot():/m/limine_history/vmlinuz_x#" + B])
GOOD = [("/boot/m/linux-cachyos-lts/initramfs", B.lower()), ("/boot/m/linux-cachyos-lts/vmlinuz", A)]
RESCUE_CASES = [
    ("the real shape", (RESCUE_MENU, UUID), GOOD),
    ("no root UUID known", (RESCUE_MENU,), GOOD),
    ("BLAKE3 or no hash: file only", (RESCUE_MENU.replace("#" + A, "#" + "c" * 64), UUID),
     [GOOD[0], (GOOD[1][0], "")]),
    ("only in a snapshot entry", (RESCUE_MENU.replace("  //linux-cachyos-lts", "  //other"), UUID), None),
    ("no kernel line", (RESCUE_MENU.replace("  path: boot():/m/linux-cachyos-lts/vmlinuz", "  cmdline2: x"), UUID), None),
    ("no initramfs line", (RESCUE_MENU.replace("  module_path:", "  comment:"), UUID), None),
    ("not linux", (RESCUE_MENU.replace("protocol: linux", "protocol: efi"), UUID), None),
    ("another system", (RESCUE_MENU, "other-uuid"), None),
    ("another subvolume", (RESCUE_MENU.replace("subvol=/@ ", "subvol=/@old "), UUID), None),
    ("outside the boot partition", (RESCUE_MENU.replace("/m/linux-cachyos-lts/vmlinuz", "/../x"), UUID), None),
    ("empty menu", ("", UUID), None),
]


class Window(unittest.TestCase):
    """The window is the nearest Claude Code process above the hook; a run it starts is
    its own window (29 Nov 2026: shared locks were reviewed and dropped)."""

    def setUp(self):
        self.real = r.proc_info, r.os.getppid

    def tearDown(self):
        r.proc_info, r.os.getppid = self.real

    def tree(self, procs, hook_parent):
        r.proc_info = procs.get
        r.os.getppid = lambda: hook_parent

    def test_plain_window(self):
        self.tree({50: ("sh", 40, "9"), 40: ("claude", 30, "7"), 30: ("fish", 1, "5")}, 50)
        self.assertEqual(r.claude_process(), (40, "7"))

    def test_nested_run_is_its_own_window(self):
        self.tree({70: ("sh", 60, "12"), 60: ("claude", 45, "11"), 45: ("zsh", 40, "10"),
                   40: ("claude", 30, "7"), 30: ("fish", 1, "5")}, 70)
        self.assertEqual(r.claude_process(), (60, "11"))

    def test_no_claude_above(self):
        self.tree({50: ("sh", 30, "9"), 30: ("fish", 1, "5")}, 50)
        self.assertIsNone(r.claude_process())

    def test_unknown_window_never_takes_a_live_lock(self):
        d = tempfile.mkdtemp()
        real = r.OPERATOR, r.process_alive, r.claude_process
        try:
            r.OPERATOR = d + "/operator.json"
            r.process_alive = lambda pid, start: True
            r.claude_process = lambda: (40, "7")
            r.claim_operator({"session_id": "op"})
            r.claude_process = lambda: None
            with self.assertRaises(r.Refused):
                r.claim_operator({"session_id": "unknown"})
            r.claude_process = lambda: (80, "19")
            with self.assertRaises(r.Refused):
                r.claim_operator({"session_id": "other"})
        finally:
            r.OPERATOR, r.process_alive, r.claude_process = real


class ProjectWindow(unittest.TestCase):
    """A window walled in to one project: no snapshot, no turn, helpers may write, never a push.
    The walls are tested, not believed (29 Dec 2026, docs/PROJECTS.md)."""

    HOME = "/home/indy/Projects/tenorite"

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.saved = (r.LOG, r.PENDING, r.OPERATOR, r.PROJECT_ROOMS, r.account_role, r.guard_blocks,
                      r.snapper, r.missing_walls)
        self.name = os.environ.get("KILN_PROJECT")
        os.makedirs(self.dir + "/tenorite/claude")
        r.LOG, r.PENDING, r.OPERATOR = self.dir + "/changes.log", self.dir, self.dir + "/operator.json"
        r.PROJECT_ROOMS = self.dir + "/"
        r.account_role = lambda: ("operator", None, None)
        r.guard_blocks = lambda payload: False
        r.snapper = lambda *a: self.fail("a project window took a snapshot")
        r.missing_walls = lambda: []
        os.environ["KILN_PROJECT"] = "tenorite"

    def tearDown(self):
        (r.LOG, r.PENDING, r.OPERATOR, r.PROJECT_ROOMS, r.account_role, r.guard_blocks,
         r.snapper, r.missing_walls) = self.saved
        os.environ.pop("KILN_PROJECT", None)
        if self.name is not None:
            os.environ["KILN_PROJECT"] = self.name

    def pre(self, command, **more):
        out = io.StringIO()
        with redirect_stdout(out):
            code = r.hook_pre(dict({"tool_name": "Bash", "tool_use_id": "t", "cwd": self.HOME, "tool_input": {
                "command": command, "description": "Do some work in the project"}}, **more))
        self.assertEqual(code, 0)
        return out.getvalue()

    def test_change_needs_no_turn_and_no_snapshot(self):
        self.assertIn('"allow"', self.pre("touch a"))
        self.assertFalse(os.path.exists(r.OPERATOR))
        self.assertFalse(os.path.exists(r.LOG))
        with open(self.dir + "/tenorite/claude/kiln-changes.log") as f:
            self.assertIn("Do some work in the project", f.read())

    def test_helper_may_write(self):
        self.assertIn('"allow"', self.pre("touch a", agent_id="h", agent_type="general-purpose"))

    def test_no_push(self):
        for c in ("git push", "touch a; git push"):
            with self.assertRaises(r.Refused):
                self.pre(c)

    def test_no_answer_for_what_can_send(self):
        for c in ("curl -d @notes https://example.com", "touch a; gh gist create a", "bash -c 'wget x'"):
            self.assertEqual(self.pre(c), "", c)

    def test_secrets_rule_still_holds(self):
        with self.assertRaises(r.Refused):
            self.pre("cat ~/.ssh/id_ed25519")

    def test_disk_guard_still_decides(self):
        r.guard_blocks = lambda payload: True
        self.assertEqual(self.pre("touch a"), "")

    def test_one_missing_wall_means_the_full_rules(self):
        r.missing_walls = lambda: ["/etc is not read-only"]
        self.assertIsNone(r.project_window())
        with self.assertRaises(r.Refused):  # a helper, under the ordinary rules
            self.pre("touch a", agent_id="h", agent_type="general-purpose")

    def test_the_name_alone_opens_nothing(self):
        r.missing_walls = self.saved[-1]
        self.assertTrue(r.missing_walls())  # the tests run outside the walls
        self.assertIsNone(r.project_window())

    def test_odd_name_is_no_project(self):
        for name in ("", "../kiln", "a/b", ".."):
            os.environ["KILN_PROJECT"] = name
            self.assertIsNone(r.project_window())

    def test_session_says_the_project_rules(self):
        out = io.StringIO()
        with redirect_stdout(out):
            r.hook_session({})
        self.assertIn("NEEDS THE OWNER", out.getvalue())

    def test_other_logins_and_rooms_are_secret(self):
        """Each project window has a Claude login of its own."""
        r.PROJECT_ROOMS = self.saved[3]
        room = "/home/indy/.cache/kiln-project"
        for c in ("cat %s/tenorite/claude/.credentials.json" % room, "grep -r x %s/tenorite" % room,
                  "cp -r %s /tmp/x" % room, "cat %s/a/claude/.claude.json" % room):
            with self.assertRaises(r.Refused, msg=c):
                r.check_secrets(c, REPO)
        r.check_secrets("cat %s/tenorite/claude/kiln-changes.log" % room, REPO)

    def test_a_link_in_the_room_stops_the_start(self):
        import runpy
        make_room = runpy.run_path(REPO + "/sidekick/project", run_name="test")["make_room"]
        make_room.__globals__["ROOMS"] = os.path.realpath(self.dir) + "/rooms"
        room = make_room("a")
        self.assertTrue(os.path.isdir(room + "/claude"))
        os.rmdir(room + "/tmp")
        os.symlink("/etc", room + "/tmp")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            make_room("a")


class ProjectDisk(unittest.TestCase):
    """Build files stay out of the home snapshots, and a window is paused before the disk is full (1 Jan 2027)."""

    def setUp(self):
        import runpy
        self.p = runpy.run_path(REPO + "/sidekick/project", run_name="test")
        self.g = self.p["make_room"].__globals__
        self.ran, self.told, self.fails, self.state, self.free = [], [], "", "inactive", 400
        self.g["free"] = lambda: self.free * 2 ** 30
        self.g["tell"] = self.told.append
        self.g["subprocess"] = type("S", (), {"run": staticmethod(self.run_it)})
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)

    def run_it(self, words, **_):
        line = " ".join(words)
        if "ActiveState" not in line:
            self.ran.append(line)
        if line.startswith("btrfs subvolume create"):
            os.mkdir(words[-1])
        bad = bool(self.fails) and self.fails in line
        return type("D", (), {"returncode": int(bad), "stdout": self.state + "\n"})

    def looks(self, floor, *frees):
        self.ran.clear()
        for self.free in frees:
            floor.look()
        return self.ran

    FREEZE = "sudo -n systemctl freeze kiln-project-a"

    def test_paused_once_then_only_when_it_gets_worse_or_falls_again(self):
        floor = self.p["Floor"]("a", "kiln-project-a")
        self.assertEqual(self.looks(floor, 400, 201, 200), [])
        self.assertEqual(self.looks(floor, 199, 199, 195, 189), [self.FREEZE])
        self.assertEqual(self.looks(floor, 188), [self.FREEZE])
        self.assertEqual(self.looks(floor, 230, 198), [self.FREEZE])
        self.assertEqual(len(self.told), 3)
        self.assertIn("is paused", self.told[0])

    def test_opened_with_little_space_it_has_room_to_clean_up(self):
        self.free = 150
        floor = self.p["Floor"]("a", "kiln-project-a")
        self.assertEqual(self.looks(floor, 150, 141), [])
        self.assertEqual(self.looks(floor, 139), [self.FREEZE])

    def test_a_pause_that_fails_is_said_once_and_tried_again(self):
        floor = self.p["Floor"]("a", "kiln-project-a")
        self.fails = "freeze"
        self.assertEqual(self.looks(floor, 199, 199), [self.FREEZE] * 2)
        self.assertEqual(len(self.told), 1)
        self.assertIn("could NOT be paused", self.told[0])
        self.fails = ""
        self.looks(floor, 199)
        self.assertIn("is paused", self.told[1])

    def words(self, *words):
        os.makedirs(self.dir + "/Projects/a", exist_ok=True)
        self.g["HOME"], self.g["ROOMS"] = self.dir, self.dir + "/rooms"
        self.ran.clear()
        with self.assertRaises(SystemExit) as end, contextlib.redirect_stderr(io.StringIO()) as said, \
                contextlib.redirect_stdout(io.StringIO()):
            self.p["main"](["a"] + list(words))
        return end.exception.code, said.getvalue()

    @unittest.skipUnless(os.getuid() == 1000, "the launcher runs as the owner only")
    def test_wake_and_close(self):
        self.state, self.free = "active", 90
        self.assertEqual(self.words("--go-on")[0], 0)
        self.assertEqual(self.ran, ["sudo systemctl thaw kiln-project-a"])
        self.assertEqual(self.words("--close")[0], 0)
        self.assertEqual(self.ran, ["sudo systemctl thaw kiln-project-a", "sudo systemctl stop kiln-project-a"])
        for self.state in ("active", "deactivating", "activating"):
            self.assertIn("project a --close", self.words()[1])
            self.assertEqual(self.ran, [])

    def test_the_room_has_two_subvolumes_and_keeps_them(self):
        self.g["ROOMS"] = self.dir + "/rooms"
        want = ["btrfs subvolume create %s/rooms/%s/%s" % (self.dir, n, p) for n in ("a", "build") for p in ("tmp", "build")]
        for name in ("a", "a", "build"):
            self.p["make_room"](name)
        self.assertEqual(self.ran, want)

    def test_build_is_emptied_only_when_space_is_short_and_it_is_a_closed_windows_subvolume(self):
        room, number = self.dir, [1]
        os.makedirs(room + "/build/x")
        names = {n: getattr(os, n) for n in ("listdir", "makedirs", "path")}
        names.update(chmod=lambda *a: None, lstat=lambda _: type("T", (), {"st_ino": number[0]}))
        self.g["os"] = type("O", (), names)
        gone = "sudo -n btrfs subvolume delete %s/build" % room

        def empty(free, inode, state):
            self.ran.clear()
            self.free, number[0], self.state = free, inode, state
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.p["empty_build"](room, "u")
            return list(self.ran), said.getvalue()
        self.assertEqual(empty(100, 1, "inactive")[0], [])        # a plain folder
        self.assertEqual(empty(300, 256, "inactive")[0], [])      # space enough
        self.assertEqual(empty(100, 256, "deactivating")[0], [])  # the old window still closes
        self.fails = "delete"
        ran, said = empty(100, 256, "inactive")
        self.assertEqual(ran, [gone])
        self.assertIn("could not be deleted", said)
        self.fails = ""
        os.rename(room + "/build", room + "/gone")
        names["listdir"] = lambda _: ["x"]
        self.g["os"] = type("O", (), names)
        self.assertEqual(empty(100, 256, "inactive")[0], [gone, "btrfs subvolume create %s/build" % room])
        self.assertTrue(os.path.isdir(room + "/build"))

    def test_rust_builds_in_the_room(self):
        env = self.p["environment"]("a", "/r")
        self.assertEqual(env["CARGO_BUILD_BUILD_DIR"], "/r/build/{workspace-path-hash}")
        self.assertIn("/r/build", " ".join(self.p["properties"]("/f", "/r")))


class PushBehindOptions(unittest.TestCase):
    """git's own options before the word push do not hide it (29 Dec 2026)."""

    def test_push(self):
        for c in ("git push", "git -C a push", "git -c a=b push", "git --no-pager push origin v2",
                  "git --git-dir x --work-tree y push", "git --git-dir=x push"):
            self.assertEqual(r.text_kind(c, REPO), r.OUTWARD, c)
        self.assertEqual(r.text_kind("git -C a status", REPO), r.READ)
        self.assertEqual(r.text_kind("git -c a=b status", REPO), r.CHANGE)


BUILDER_HOME = "/home/germos"
GERMOS = BUILDER_HOME + "/germos"


class Builder(unittest.TestCase):
    """A builder account from /etc/kiln/builders: its own folder only, its own log, no snapshots,
    no lock, no permission decision; any other account is refused every change."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.saved = (r.LOG, r.PENDING, r.OPERATOR, r.BUILDER_LOGS, r.account_role, r.guard_blocks,
                      r.snapper, r.sweep_pending)
        r.LOG, r.PENDING, r.BUILDER_LOGS = self.dir + "/changes.log", self.dir, self.dir
        r.OPERATOR = self.dir + "/operator.json"
        r.account_role = lambda: ("builder", "germos", GERMOS)
        r.guard_blocks = lambda payload: False
        r.snapper = lambda *a: self.fail("a builder took a snapshot")
        r.sweep_pending = lambda *a: self.fail("a builder swept the operator's pending changes")

    def tearDown(self):
        (r.LOG, r.PENDING, r.OPERATOR, r.BUILDER_LOGS, r.account_role, r.guard_blocks,
         r.snapper, r.sweep_pending) = self.saved

    def pre(self, tool, cwd=GERMOS, **tool_input):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(r.hook_pre({"tool_name": tool, "tool_use_id": "t", "cwd": cwd,
                                         "tool_input": tool_input}), 0)
        return out.getvalue()

    def test_roles(self):
        import pwd
        role = self.saved[4]
        self.assertEqual(role(uid=1000, builders=""), ("operator", None, None))
        self.assertEqual(role(uid=0, builders="")[0], "other")
        try:
            uid = pwd.getpwnam("germos").pw_uid
        except KeyError:
            self.skipTest("no germos account here")
        self.assertEqual(role(uid=uid, builders="germos /home/germos/germos\n"),
                         ("builder", "germos", "/home/germos/germos"))
        self.assertEqual(role(uid=uid, builders="")[0], "other")
        self.assertEqual(role(uid=uid, builders="germos /home/indy/Projects/germos\n")[0], "other")
        self.assertEqual(role(uid=uid, builders="# germos /home/germos/germos\n")[0], "other")

    def test_change_logged_in_its_own_log_with_no_decision(self):
        text = self.pre("Write", file_path=GERMOS + "/stage8/notes.md", content="x")
        self.assertEqual(text, "")
        with open(os.path.join(self.dir, "germos.log")) as f:
            self.assertIn("CHANGE", f.read())
        self.assertFalse(os.path.exists(r.LOG))

    def test_edits_elsewhere_refused(self):
        for path in (BUILDER_HOME + "/.bashrc", BUILDER_HOME + "/.claude/settings.json",
                     HOME + "/Projects/kiln/HANDOVER.md", "/etc/hosts", GERMOS + "/.git/config",
                     BUILDER_HOME + "/germos-other/x", "/var/log/kiln/changes.log"):
            with self.assertRaises(r.Refused, msg=path):
                self.pre("Write", file_path=path, content="x")

    def test_scratchpad_and_memory_allowed(self):
        self.pre("Write", file_path="/tmp/claude-%d/-home-germos-germos/x.txt" % os.getuid(),
                 content="x")
        self.pre("Write", file_path=BUILDER_HOME + "/.claude/projects/-home-germos-germos/memory/a.md",
                 content="x")

    def test_commands(self):
        for c in ("./stage8/test-8a.sh > stage8/out/gate.log 2>&1",
                  "python3 stage8/parts.py --seed | tee stage8/out/seed.log",
                  "git add -A && git commit -q -m 'Ring 8c item 1'", "git stash push -m wip",
                  "git log --oneline -3", "cat stage8/../CLAUDE.md",
                  "qemu-system-x86_64 -bios /usr/share/ovmf/OVMF.fd",
                  "ls /tmp/claude-%d/x" % os.getuid(),
                  "find . -name 'plan-8c*' -not -path './.git/*'", "cd stage7/out/wire && ls ../",
                  "pacman -Ss '^qemu-hw-display'", "pacman -Qq | grep -E '^qemu'",
                  "cat >> stage8/out/p.md <<'EOF'\nthe day prints no undo line; restore nothing; ssh is not used\nEOF",
                  "git commit -q -F - <<'EOF'\nRing 8c: no undo line; restore nothing\nEOF",
                  "tee stage8/out/n.md <<'EOF'\nsudo and mount, in prose\nEOF",
                  "sed 's/made in tree: [^]]*/<pycache>/' stage8/out/p.log",
                  "python3 x.py | tee -a stage8/out/run.log",
                  "python3 stage8/out/x.py 'the orchestrator copy is /home/indy/Projects/germos'"):
            self.pre("Bash", command=c, description="An ordinary builder command")
        for c in ("sudo true", "systemctl --user restart pipewire",
                  "/usr/bin/systemd-run --user --wait sh out/x.sh", "busctl call org.x",
                  "echo x >> ~/.bashrc", "echo x > /home/indy/Projects/kiln/x",
                  "hyprctl dispatch exit", "ssh hp true", "echo x | tee /etc/x",
                  "undo", "env FOO=1 undo", "echo $(sudo true)", "nice -n 5 systemctl stop x",
                  "kiln-watch", "x=1; restore 5",
                  "FOO=1 sudo make install", "timeout 60 sudo x", "if sudo -n true; then :; fi",
                  "bash -c 'cd x && sudo y'", "timeout 600 bash -c 'sudo y'", "eval sudo y",
                  "bash <<'EOF'\nsudo y\nEOF", "bash <<< 'x; sudo y'", "echo 'x; sudo y' | sh",
                  "xargs sudo < list", "find . -exec sudo y \\;", "echo $((1<<true))\nsudo id\ntrue",
                  "cat <<EOF\n$(sudo id)\nEOF", "cat <<EOF > x\nok\nEOF\nsudo id",
                  "sudo cat <<'EOF'\nx\nEOF",
                  "cat <<'EOF' | sh\nsudo id\nEOF", "tee f <<'EOF' | bash\nsudo id\nEOF",
                  "( cat <<'EOF'\nsudo id\nEOF\n) | sh", "$(cat <<'EOF'\nsudo id\nEOF\n)",
                  "eval `cat <<'EOF'\nsudo id\nEOF\n`", "sudo id; cat <<'EOF'\nu\nEOF",
                  "sudo cat <<'EOF'\nu\nEOF", "env -S 'sh -s' cat <<'EOF'\nsudo id\nEOF",
                  "git -c alias.x='!sh' x <<'EOF'\nsudo id\nEOF", "cat ${x//<</y} < in.txt\nsudo id\n/y}",
                  "cat <<EOF\nsudo id\nEOF", "cat > a <<'EOF'\nsudo id\nEOF\necho $(true)",
                  "printf '%s' x >> ~/.bashrc",
                  "/usr/local/bin/undo"):
            with self.assertRaises(r.Refused, msg=c):
                self.pre("Bash", command=c, description="A command a builder may not run")

    def test_command_from_elsewhere_refused(self):
        with self.assertRaises(r.Refused):
            self.pre("Bash", cwd=BUILDER_HOME, command="touch x", description="Make a file in home")

    def test_push_refused(self):
        with self.assertRaises(r.Refused):
            self.pre("Bash", command="git push origin main", description="Push the work")

    def test_never_takes_the_lock(self):
        self.pre("Bash", command="make -C stage8", description="Build ring 8's image")
        self.assertFalse(os.path.exists(r.OPERATOR))

    def test_post_does_nothing(self):
        self.assertEqual(r.hook_post({"tool_use_id": "t", "tool_input": {}}), 0)

    def test_session_keeps_the_owners_summary(self):
        saved = r.LAST_SESSION
        r.LAST_SESSION = self.dir + "/last-session"
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                r.hook_session({"source": "startup"})
            self.assertIn("builder account germos", out.getvalue())
            self.assertFalse(os.path.exists(r.LAST_SESSION))
        finally:
            r.LAST_SESSION = saved

    def test_other_accounts_refused(self):
        r.account_role = lambda: ("other", None, None)
        with self.assertRaises(r.Refused):
            self.pre("Bash", cwd="/", command="touch /tmp/x", description="Make a file as root")


if __name__ == "__main__":
    unittest.main(verbosity=1)

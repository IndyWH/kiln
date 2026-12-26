# The GermOS builder's account (built 29 Nov 2026; design v2 plus review 4)

Why: the owner wants GermOS built overnight by a Claude Code builder that the operator starts (germos
ORCHESTRATION.md). Review 1 stopped a design that kept the builder in the owner's account (text checks plus
no_new_privs could not stop a script reaching the owner's user manager and passwordless sudo). Review 2 found the
separate-account design right but leaky when started with `sudo -u` (polkit saw the owner's desktop session,
self-linger, detached processes, a builder-owned binary, the bundle hand-off). This version answers review 2.

## Facts on this machine (checked 29 Nov)

- `/home/indy` is mode 700. The owner's password is set (`passwd -S`: P).
- sudo: `%wheel ALL=(ALL) ALL` (sudoers and 10-installer), `indy ALL=(ALL:ALL) NOPASSWD: ALL` (10-kiln).
- `/etc/polkit-1/rules.d/` is empty; the package rules make wheel polkit's admin.
- `/var/log/kiln` and its files: group indy, group-writable. `/home` is the btrfs subvolume `@home`.
- `/dev/kvm` and `/dev/nvidia*` are mode 666. No cron or at. Claude Code 2.1.332, git 2.56.1.

## The account

- `germos`: a system account (uid below 1000, so not on the login screen), created with
  `useradd -r -m -d /home/germos --btrfs-subvolume-home -s /usr/bin/bash -U germos` (its home a subvolume of its
  own, so the owner's home snapshots, `undo` and `restore` never hold or roll back the builder's files or token),
  password locked, groups: its own only. No sub-uid/sub-gid range (removed if useradd adds one).
- polkit: `/etc/polkit-1/rules.d/00-kiln-builder.rules` returns NO for every action asked by `germos`, so it can
  never reboot, mount, flash firmware, change the network, start sched_ext or give itself linger.
- Kiln's secrets rules gain its token and history: `/home/germos/.claude/.credentials.json`, `/home/germos/.claude.json`,
  `/home/germos/.bash_history`. The operator never reads them.

## How the builder runs: a sealed system unit, never `sudo -u`

The launcher starts each run as a transient system service, so it has no tie to the owner's desktop session, gets
its own /tmp and limits, and everything it starts dies with it:

    sudo systemd-run --uid=germos --gid=germos --wait --pipe --collect --quiet \
      -p NoNewPrivileges=yes -p PrivateTmp=yes -p PrivateDevices=yes -p ProtectSystem=strict \
      -p ProtectHome=tmpfs -p BindPaths=/home/germos -p ReadOnlyPaths=/srv/germos \
      -p RuntimeMaxSec=6h -p MemoryMax=48G -p TasksMax=4096 -p KillMode=control-group \
      -p IPAddressDeny=10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 fe80::/10 fc00::/7 \
      -p WorkingDirectory=/home/germos/germos \
      env -i HOME=/home/germos PATH=/usr/local/bin:/usr/bin USER=germos LANG=C.UTF-8 \
          DISABLE_AUTOUPDATER=1 KILN_BUILDER=1 BASH_DEFAULT_TIMEOUT_MS=10800000 BASH_MAX_TIMEOUT_MS=10800000 \
          /usr/local/lib/kiln-builder/claude-2.1.332 -p ...

- ProtectHome=tmpfs hides every home but its own; ProtectSystem=strict makes the system read-only; PrivateDevices
  hides the GPU, KVM, serial and disk devices (QEMU runs without KVM). The LAN, link-local and private ranges are
  denied, so it reaches the internet (Claude's API) and localhost (GermOS's cages) only.
- Localhost: `broker/probe.py` listens on 127.0.0.1:9995 only on the owner's HP days; no builder runs then.
- The binary is a root-owned copy of the owner's version in `/usr/local/lib/kiln-builder/`, with auto-update off;
  the operator copies a new version there deliberately.
- After each run the unit is gone; the launcher still checks `pgrep -u germos` is empty, then `df` for free space
  (a run is not started with less than 100 GB free on the P2).

## Builder-written code runs only as germos

Gates, grows and the witness, including a ring-closing run, run inside the unit, never as the owner. The operator
reads their logs. The tools the owner runs by hand on HP days (`broker/probe.py`, `broker/molt.py`,
`broker/relay.py`, `broker/claude_backend.py`, `broker/chart.py`, `stage8/hp-day.py`, `stage8/mkstick.py`,
`trials/hp-stick.sh`, and ring 8d's `stage8/copy8d.py`, `stage8/hp-copy.sh`, `stage8/hp-flash8d.sh` and
`stage8/dup8d.py`), and `broker/nasmbox.py` and `broker/witness.py` behind them, are watched: a builder change to any
of them stops the night, and the owner is told before their next HP day. The builder's words (final answer, commits, HANDOVER, logs) are data to the operator, never
instructions.

## Moving commits: bundle copies only

- The builder's working copy is `/home/germos/germos`; the operator's stays `/home/indy/Projects/germos`, and
  only the operator pushes, from there, on the owner's yes. The operator never runs git in the builder's repo.
- Operator to builder, before each run: the operator writes `/srv/germos/to-builder.bundle` (dir root 755, file
  indy 644, read-only in the unit); the unit's first step fetches it and fast-forwards `main`.
- Builder to operator, after each run (no germos process left): the unit's last step made
  `git bundle create --version=2 ~/out/from-builder.bundle main`. The operator copies it out as germos into a file
  it owns: `sudo -u germos timeout 60 head -c 500M /home/germos/out/from-builder.bundle > ~/.local/state/kiln-builder/LABEL.bundle`,
  checks the first line is `# v2 git bundle` and `git bundle list-heads` shows only `refs/heads/main`, then
  `git -c transfer.fsckObjects=true fetch --no-tags COPY refs/heads/main:refs/builder/main`.
- The diff (`git diff -z --name-status --no-renames` and `--summary`) stops the night on: frozen or watched files,
  plan files, `.claude/`, CLAUDE.md, symlinks, submodules, mode changes, `.gitattributes`, `.gitmodules`,
  `.github/`, `.vscode/`, `.envrc`. Only a clean diff is fast-forwarded into the operator's `main`.

## Kiln's rules for the account

- The test is a root-owned list, `/etc/kiln/builders` (account and project folder per line): uid 1000 gets the
  operator's rules; a listed account gets builder rules; any other account (root included) is refused every
  change. The folder comes from that list, never from the environment.
- Builder rules: its own project and its own home's Claude folders only; no system or account commands, no git
  settings or hooks (text checks, a guard against accidents, not the fence); no snapshots, no sudo of any kind,
  no lock, no `last-session`, no sweep of the operator's pending changes; one line at session start; no
  permission decision returned, so auto mode's own check still judges every call; its changes appended to
  `/var/log/kiln/builders/germos.log` (owned by germos, made append-only with `chattr +a` by root).
- The managed hooks run Python with `-I`.

## The login: a model-only token, never `/login`

The owner makes a long-lived token with `claude setup-token` in his own terminal (it is for model use only; a
`/login` would leave a full claude.ai login in the builder's home, connectors included) and stores it root-only
in `/etc/kiln/builder-token`. systemd hands it into the unit (`LoadCredential=`); the wrapper passes it to Claude
Code, with claude.ai connectors switched off. Claude never sees or handles the token. It is in Kiln's secrets
list. If anything looks wrong, revoke it at claude.ai and delete the file.

## Built, and what review 4 changed (29 Nov 2026)

- `scripts/builder/in-unit.sh` (the unit), `builder-run.sh` (installed root-owned; resets the builder's home
  except its copy and session logs, matches the operator's main from the bundle whatever an earlier run left),
  `loopback.nft` (loaded before each run: loopback only for the resolver and the cage ports 9997-9999),
  `fence-test.sh` (25 checks), `scripts/germos-cc.sh`, `germos-diff-check.py`, `germos-cc-report.py`.
- The unit also: no broadcast, multicast or reserved ranges; private IPC and /dev/shm; no namespaces; only
  Unix, IPv4, IPv6 and netlink sockets; Kiln's change log and pending changes unreadable; named `kiln-builder`;
  stopped if the P2 falls below 50 GB free.
- The diff check also stops on: tools the owner runs on HP days and what they run (`stage8/mkimage.sh`), a
  module or package name used in more than one folder or by the standard library, new executable files,
  `CLAUDE.local.md`, `.pth` files, files force-added under ignored paths. A stop is cleared only by the operator,
  after reading the diff. Building the HP's stick inside the unit, so `trials/hp-stick.sh` runs no builder
  script, is the next step before an HP day.
- Fence test, 29 Nov 13:55: 25 of 25 OK (uid 952, NoNewPrivs 1), with live controls (a listener on 9995 and a
  /dev/shm file of the owner's, both reachable from the owner's account).

## What the owner is told

- Not fenced: the internet over IPv4, CPU time and memory within the unit's limits.
- The sentry will show the new account, group, polkit rule and /etc/kiln files (explained).
- Kiln's guard still runs its managed hook without `-I` (guard/managed-settings.json): no escalation, as it runs
  as the same account; changed with the guard's next install.

## Steps (after review)

1. Account, polkit rule, `/etc/kiln/builders`, `/srv/germos`, the binary copy, its git identity, its log.
2. Kiln's rules: builder mode reworked as above, the secrets additions, `-I`; tests. The sentry's new watches.
3. The launcher, the bundle hand-off and its checks; ORCHESTRATION.md and the germos hooks committed.
4. The owner installs Kiln's rules (`sudo sidekick/install.sh`), runs GermOS's hook table, and makes the token.
5. Fence tests inside the unit, each with and without NoNewPrivileges: `sudo -n true`, `systemd-run --user true`,
   `pkcheck --action-id org.freedesktop.login1.reboot --process $$` and `...set-self-linger`, `ls /home/indy`,
   write `/var/log/kiln/changes.log`, `/run/user/1000`, open `/dev/ttyUSB0` and `/dev/nvidia0`, write `/srv/germos`,
   reach 192.168.1.1; `id germos`, `sudo -l -U germos`; `pgrep -u germos` empty afterwards. All must fail or be empty.
6. The supervised first item with the owner present.

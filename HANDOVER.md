# Handover

## Next step

Part 5 of docs/INSTALL.md, first start, is done: guard, snapshots, rules hook, machine rules, agents, NVIDIA checks, the Omarchy look, and a measured baseline. Open:

000. DONE 9 Dec: **Kiln's own kernel retired, by the owner's decision; Kiln stays on CachyOS (Fedora considered and dropped).** Default is the stock `linux-cachyos` (7.3.8-1 booted and checked: 4090, services, guard, boot-menu hashes, snapshot entries 0 missing). Why: a rebuild with three restarts for every kernel and NVIDIA update, for no CPU gain against stock of the same version (lessons/speed.md). Done with the reviewer (CONCERNS answered: stock booted before the Kiln packages were removed): BOOT_ORDER `"*, *lts, *fallback, Snapshots"`, the four linux-cachyos-kiln packages removed, `limine-update`. kernel/ stays; its packages are in ~/.cache/kiln-kernel (35 GB; last-good 7.3.6-3, stage1 7.3.8-1 for driver 620.85.02) until the owner says to clear it. The watcher skips its Kiln-kernel checks when none is installed.
1. Boot times: `scripts/measure.sh boot` after each of 5 restarts, when the owner can restart. Same day, try the BORE kernel as an extra entry (see the log).
00. Option A DONE 29 Nov ~23:45: the owner chose it; reviewer CONCERNS on c47435d, GO on the hardened 3e5e034 (exact cgroup line, the seal itself: NoNewPrivs 1, CapBnd 0, no /dev/disk; /etc/kiln/builders protected; only the command reading skipped); the owner ran the guard tests and installed it; status OK. Seal check inside the unit (scripts/builder/seal-check.sh) shows all four marks. STILL OPEN: option B, a fail-closed reader for everyone else, unhurried. The record of how we got here: the disk guard's shell reader. Second reviewer STOP, 22:40, on the full rework cf8198e (reverted by 55138f2; nothing installed). Conclusion: a hand-made shell reader as a security wall is its own project, not a night's fix. The reviewer found more holes that pass the INSTALLED guard today: `echo ${x// #/}; ...` (the reader splits `${...}` at the space and takes the rest of the line for a comment, so a following unlock-and-wipe passes); a `case ... )` or `${x:-)}` inside a quoted `$( )`; here-document end words with backslashes; unquoted `$((1<<2))` making it give up, after which its fallback reads no scripts and the rules hook's personal-files and rescue checks see nothing. Still behind it: the kernel read-only lock, lifted only by root, and the operator does not write such text; these are holes against crafted or injected text, not accidents. And a correct full reading would refuse GermOS's gates anyway: stage8/mkimage.sh writes an image file with the disk-copy tool to a variable path. Options for the owner: (A) builder accounts exempt from the guard's command reading when both their uid is in /etc/kiln/builders and they run inside kilnbuilder.slice (the unit has no devices and no root, so the OS does the guard's job there); (B) a fail-closed reader as its own reviewed project: anything unreadable blocked; `${...}`, `$((...))`, `case` and backticks read or refused, never guessed; a raw-text check for the TAMPER words and the guard's own paths before any parsing. Recommended: A now for GermOS, B unhurried for the operator. Earlier, 21:40, after the first STOP on 30e3479 (reverted 74151ce): the installed guard's shell reader (a) splits `"$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"` at its inner quotes and refuses every GermOS gate that starts with it (ring 8c item 2b blocked); (b) already lets some crafted commands past: a `)` inside single quotes within a quoted `$( )`, a here-document body holding such a `$( )`, and `> >(` which makes it give up and use a weak fallback that checks only device and disk-tool names, not the guard's own paths, TAMPER words or `udevadm control`. Fixing (a) alone opened a worse hole, because substitutions() counts brackets without quotes. Needed, together, with tests for every case and the reviewer: substitutions() via a quote-aware matching_paren(); matching_paren() skipping comments and here-document bodies; a here-document end word containing `$(` or a backtick treated as unreadable; the fallback refusing PROTECTED paths, TAMPER words and `udevadm control`. The owner runs `python3 tests/guard/test_hook.py` and `python3 tests/sidekick/test_rules.py`, then `sudo guard/install.sh` (it runs no tests itself). Behind the guard: the kernel read-only lock on other disks, and the builder's unit has no devices.
0. DONE 28 Nov 21:20: Kiln kernel 7.3.6-3 built (three stages, Profi off), running and kept as last good. Measured: CPU within 1 %, wake-up identical (2.07 ms), audio clean from 256 (before 512; 14 Nov 128): results/cachyos-2026-11-28/PREDICTION.md. SETTLED 29 Nov 10:01: the DP audio loss did not repeat: monitor on, clean at 128 in 2 of 3 runs (one 4 dropouts at 128, owner at the PC); no change needed, no PipeWire downgrade (results/audio-check-2026-11-28/README.md). Was: OPEN: why the monitor's DP audio is worse than 14 Nov (14 Nov, cachyos-2026-11-14-5: clean at 128; 28 Nov: 256 to 512). Night of 28-29 Nov (results/audio-check-2026-11-28/README.md): the owner switched the monitor off at 23:55, so only the motherboard's USB S/PDIF output was tested: clean at 128 as things are, and with ananicy-cpp stopped and Hyprland at nice 0. So kernel, PipeWire scheduling and ananicy-cpp hold 128; the loss looks tied to the DP output (Radeon HDMI/DP audio). NEXT, monitor on and nobody using the PC (about 25 min): `scripts/measure.sh audio dp-1`, `audio dp-2`; if 128 drops out, results/audio-check-2026-11-28/audio-night.sh's no-ananicy step, then PipeWire 1.6.11-2 from the pacman cache. The 20 Nov sched-ext runs were 30 s per buffer in performance mode, not a like-for-like baseline. measure.sh audio mode now keeps the screen awake (it cannot stop the monitor's own power button). Was: IN PROGRESS 28 Nov: Kiln kernel 7.3.6-1 to 7.3.6-3 (watcher red; owner agreed). Reviewer GO (Profi off: kernel/kiln-lto-profiles.patch now adds --mllvm=-sample-profile-use-profi=false for full LTO, committed a4d0d8a). Before-measurement in results/cachyos-2026-11-28 (PREDICTION.md written first). Steps: `kernel/rebuild.sh reviewed` (stage 1 build + install) then restart; after EACH restart, in a new session, run `kernel/rebuild.sh` from the repo folder (boot 1: record AutoFDO, build stage 2; boot 2: record Propeller, build stage 3; boot 3: check and keep). Then `scripts/measure.sh new` and `run` for the after-measurement, compare with the before folder, write the result (it mixes the source change, Profi off and fresh profiles). `kernel/rebuild.sh status` says where it is.
2. CONFIRMED 28 Nov 23:50: Gemma 26B on vLLM 0.31 at 0.81, full rule with live speech: every hard mark on 13 of 13 chains (and 3 of 3 together), soft 9 of 9, T17 3.85 s, no failed chain (~/Documents/vllm-bench/results-confirm031; REPORT.md and the Claude Docs page updated). DONE 27 Nov 21:00: OpenConsult bench report written (~/Documents/vllm-bench/REPORT.md; Claude Docs page "OpenConsult on vLLM with live speech: bench report", private). Was: read the results of 27 Nov's OpenConsult benches (~/Documents/vllm-bench/results, results-mps, results-params; PLAN.md sections 5 and 6) and write them up for the owner and Cowork. Settled 27 Nov 19:45: Gemma 26B's alarms (H2, H5, H6) fail on vLLM 0.34.0 and hold on 0.31.0 (rerun at 0.81), with the same kernels; four 0.34 settings did not help. Root cause found 20:40: 0.34 forces separators (",", ":") under disable_any_whitespace; with 0.31's (", ", ": ") via a bench-only patch, 0.34 holds every alarm at 3.54 s (0.31: 3.40 s). Report in ai-bug-reports/ (not sent). Offload of Qwen3.8-27B: 12 GB in RAM runs at 1.9 tokens/s (PCIe-bound), no use live; 8 GB does not start. MPS: no gain. Usable card share 0.78 to 0.81.
3. DONE 29 Nov 01:15 (first round): OpenCode 5 of 5, Aider 4 of 5 (one runaway think, passed on retry), Qwen3.8 IQ3_S at ~116 tokens/s, no network: ~/Documents/strata-coding/RESULTS.md. Strata stopped; model kept. Next, owner's choice: a real repo task, a thinking cap, or Hy4-Flash (PLAN.md step 4, ~130 GB). Was: IN PROGRESS 29 Nov: Strata as a local coding agent, owner agreed: ~/Documents/strata-coding/PLAN.md. Reviewer (REVIEW-1.md): A, B GO; C, D GO to install; E CONCERNS, answered: fence.sh (no home folder, no sudo, no name lookups, 127.0.0.1 only; fence-test.py, 12 checks), checks run inside it too. Done: IQ3_S downloaded (the 28.8 GB n-gram table reflinked from Q2_0, so 54.8 GB), Aider 0.86.2 (hash-pinned venv in ~/.local/share/strata-coding), OpenCode 2.4.2 (extra; only ever run inside the fence, --standalone). Tasks in ~/Documents/strata-coding/tasks (README; checks tested both ways); PREDICTIONS.md written first; run with run-task.sh, check with check-in-fence.sh.
5. SETTLED 28 Nov 17:25: the 16:40 connection was vLLM's has_nvidia_artifactory() (FlashInfer attention start) to edge.urm.nvidia.com; fixed in serve.sh and serve031.sh (dead FLASHINFER_CUBINS_REPOSITORY + netguard), confirmed clean; lessons/vllm.md, ai-bug-reports/ (not sent). Was: Sentry amber, 27 Nov 22:25, five notes. Four explained: chrome on udp 5353 (Cast discovery; firewall denies incoming); wordcraft in ~/.local/bin (built 27 Nov); python (uv's 3.12) to AWS eu-west-3 and us-east-1 (Hugging Face downloads, from 10:03); soffice.bin to 212.133.113.28 (the owner's WebDAV try, 13:47; LibreOffice since removed). One to settle: VLLM::EngineCore reached 2.16.55.153 (Akamai) once at 16:40, during the first Qwen3.8-27B start, the only run that used FlashInfer attention. FlashInfer 0.7.3 fetches kernels on demand from edge.urm.nvidia.com (Akamai) when the flashinfer-cubin package is absent (flashinfer/jit/cubin_loader.py, env.py); no cubins folder or log line was found, so not proven. Fix before the next vLLM run: block outbound network for the vLLM units (or point FLASHINFER_CUBINS_REPOSITORY at a dead local path), then confirm. Story written 28 Nov (kiln-stories/the-knock-at-1640.md). Owner, 27 Nov: once it is figured out, write a Kiln story about it (kiln-stories folder), with suspense; real numbers; end with one bold philosophical sentence. (The alarm story, the-space-after-the-colon.md, is written.)
4. Voice bench for OpenConsult teaching mode (owner agreed 27 Nov): ~/Documents/voice-bench/PLAN.md (reviewer rounds 1 and 2: CONCERNS, answered). Done 27 Nov: piper-venv and pocket-venv (hash-locked, CPU torch, no build) in the kiln-vllm subvolume; Piper vctk + northern_english_male voices, Pocket TTS tokenizer, Kyutai's vctk and voice-donations clips, all pinned; Piper smoke test offline (3.5 s audio in 0.63 s). Waiting: the owner's gated download of Pocket TTS (DOWNLOAD-OWNER.md; Claude never handles the token; then check the sha256 and that no token file exists). Next: choose the cast with the owner by ear (voice-donations have no accent or age labels; VCTK ages 18 to 38), then the bench scripts. ~/.cache/huggingface holds three small hf CLI marker files from 27 Nov (no token). Proposed to the owner, not done: a deny rule for ~/.cache/huggingface/token and stored_tokens in 60-kiln-secrets.json.

Known gap: snapshots 1 to 6 are older than the guard. Booting one from the menu starts without the guard.

## What carried over from v1

Copied from `stage1-guards` on 13 Nov 2026, to be checked on CachyOS before use:

- `guard/`, `tests/guard/`: the disk guard. Its paths and udev rule should work on Arch as they are.
- `sidekick/`: snapshots, `undo` and `restore`. `kiln_rules.py` asks before changes; rewrite it to inform instead.
- `config/hypr/`: Hyprland with Omarchy's look.
- `lessons/`: hardware, desktop, audio, network. The build, kernel and boot lessons were Gentoo's and stay on v1.
- `docs/HARDWARE.md`, `scripts/measure.sh`.
- `kiln-stories/`, `ai-bug-reports/`, and Claude's memory notes in `claude-memory/`.

## Log

### 25 and 26 Nov 2026 — Claude Code, OpenConsult bench on Strata, updates, the forum

- OpenConsult's engine bench on Strata (Inkling-2-Mini SQ-20, Qwen Q2_0), whole card: neither model is a candidate engine. Strata checks the JSON answer form only afterwards, so 9 to 12 of 48 temperature-0 chains failed. Results in ~/Documents/strata-bench/RESULTS.md and lessons/strata.md. The OpenConsult change (a `strata` kind) is on its local branch `strata-bench`, not committed; push is disabled for that clone (owner: never upload it). Waiting for the owner: commit it there, or discard it.
- 29 updates in two rounds (zstd 1.6.0, sched-ext tools), a restart, all well after it. Sentry amber from our own work, looked at and accepted.
- Forum: the audio topic 39465 and the sleep topic 39380 posted by the owner. The daily forum cron lasts only for the session: re-create it in each new session (memory note daily-forum-help).
- Open: the rules hook still sometimes takes the chat text as the change description (#694, #695).

### 20 and 24 Nov 2026 — Claude Code, updates, limine, the rescue check, kernel 7.3.6

- 20 Nov: system check and maintenance (145 updates, six stale .pacnew files removed, package cache trimmed), Chrome 158 (reviewer: CONCERNS, answered: checksum against Google's index, package listed before install). Watcher now warns about a new NVIDIA driver before it is installed. Scheduler benchmark (results/sched-ext-2026-11-20): BORE stays; cake for audio work, on demand with `scxctl start -s cake` (lessons/audio.md). Pond Linux looked at and declined (an early preview from a two-person company).
- 24 Nov: 125 updates including NVIDIA 620.73.04 and kernels 7.3.5 / LTS 6.18.60-3. The kernel upgrade removed the installer's old /boot/vmlinuz-* copies and the rescue check raised a false alarm; the hook and the watcher now check the menu's LTS entry, its cmdline and its files' BLAKE2 hashes (lessons/snapshots.md; reviewer CONCERNS twice, answered; the owner ran install.sh). limine 12.11.1 by the owner's choice (reviewer CONCERNS: 3-day-old release, F8 "UEFI OS" fallback untested; back-out written in lessons/snapshots.md); booted fine. Chrome 158.0.8127.88.
- Kiln's kernel 7.3.6-1, the first real run of kernel/rebuild.sh, all three stages, now the last good one. Stage 1 build plus install took 19 minutes. A restart mid-build is now blocked: the stages run as `systemd-run --user` jobs inside `systemd-inhibit --mode=block`. AutoFDO conversion failed with llvm-profgen --perfdata ("Invalid perf script input", also on 14 Nov); profile.sh now converts through `perf script` text (--perfscript), and rebuild.sh has `tools-reviewed` for a helper changed mid-rebuild (reviewer GO). Tests point at CachyOS d16eb41; they compare with CachyOS's live repo, so they fail again whenever CachyOS moves on: update the commit then.
- modprobed-db is recording the drivers mlrig uses (plan: build only those from 7.3.6 or 7.4 on; kernel/README.md).
- Strata (owner's choice for local LLMs; never Ollama): v0.2.21 downloaded and unpacked in ~/.cache/kiln-strata/v0.2.21, reviewer CONCERNS: the engine must go in ~/.local/share/strata/components/engine/0.1.67-linux-x86_64-cuda-cuda13/, the Q2_0 pack is 66 GB with its table, the table in RAM is tight (~77 of 94 GB), and self-updates are switched off by environment settings in a wrapper. Not installed yet.
- Daily forum help for the owner: one unanswered topic a day (older than 24 h), Claude drafts in Chrome, the owner submits. Log in ~/Documents/forum-help-log.md. First: the snapper rollback topic.
- Open: the rules hook used the assistant's chat text as the change description for some Write tool changes (#574, #575, #577 in the change log); look into it.

### 17 Nov 2026 — Claude Code, snapshots, updates, secrets block, the forum

- Snapshots: real changes were deleted within an hour (limit 50 counted empty pairs). Now 50-500 with the free-space fallback; boot menu shows "before" snapshots, max 30. Reviewer: CONCERNS, answered. lessons/snapshots.md. Known: `undo` fails if the last change's pair was tidied away; the root fix (hook deletes its own empty pairs) is for a reviewed change.
- 84 updates, limine still held until about 21 Nov; restart clean. btop 1.4.8 now shows the WX 3200 (it reads amdgpu directly); nvtop installed too.
- Secrets block, owner's request after the CachyOS forum thread: rules hook plus 136 machine-wide deny rules; owner installed it; tested four ways, all refused. Reviewer: CONCERNS twice, answered. lessons/secrets.md: what it covers, its gaps (a fence, not a wall), costs and back-out.
- The forum thread (discuss.cachyos.org, topic 39075) and the Kiln story "The pitchforks were a free review". GitHub's default branch is now v2; main is still v1.
- Sentry: credits files that package hooks write to the package install.

### 14 Nov 2026 — Claude Code, Chrome and Claude Desktop

- Owner: Chrome (Google sync), accelerated on the WX 3200, never the 4090. AUR google-chrome 157.0.8103.78, reviewer CONCERNS answered; checked on the running browser. See lessons/browsers.md. kiln-watch reports newer AUR packages and Chrome versions.
- Owner: Claude Desktop, from CachyOS's repository (claude-desktop 5.11492.0-1), with a system update. Cowork not set up (needs the kvm group).
- limine 12.10.0 (released 14 Nov): reviewer CONCERNS, package safe; owner agreed to wait about a week, until about 21 Nov, as it is a same-day release and a recent version hung on machines with a screenless GPU (the 4090). Keep `--ignore limine` until then. Ready: today's files in ~/.cache/kiln-limine-backup/12.9.6; the old package in pacman's cache; firmware entry "UEFI OS" (F8 at the ASUS logo) is the untouched 12.9.6 fallback. After updating, expect /boot/EFI/BOOT/BOOTX64.EFI to stay 12.9.6: do not change it until the new one has booted.

### 14 Nov 2026 — Claude Code, one-command kernel rebuild and the sentry

- Owner asked: the one-command rebuild, then the sentry.
- `kernel/rebuild.sh`: run it, and again after each restart it asks for. Check (CachyOS's new build read in a sandbox with no network; every download without a CachyOS sum checked; a review file), then stops for the reviewer; `reviewed` builds and installs stage 1, and so on to stage 3. New NVIDIA driver alone: stage 3 with the saved profiles, one restart. `back` puts the last good kernel back. Seeded with today's 7.3.4 stage 3. Tested up to the review step (tests/kernel/test_rebuild.sh, 14 pass); the build, install and after-restart steps run first for real with 7.3.5 or 7.4. Reviewer: CONCERNS twice, all answered. Second round fixed: the test no longer touches the real cache; a missing package can no longer empty the fallback; the boot checks are proven on today's kernel (`kernel/rebuild.sh status` runs them); the sandbox also hides home, /run and the environment; `..` in a download address stops it; build.sh and profile.sh are checked against the reviewed ones before each build. Not covered by tests: the steps after review. A third review is worth having before the first real rebuild.
- `kiln.patch` lost its checksum block; that is now `kernel/kiln-tail.sh`, filled in per version. kernel/PKGBUILD regenerated: same sums, only comments and layout differ.
- kiln-watch says when CachyOS's stock kernel is newer than Kiln's (installed).
- The sentry: `kiln-sentry`, timer every 10 minutes, daily and weekly checks when due, read-only. Fifth box on the bar (shield): blue clear, amber due, red possible threat. First run clear after the first findings were looked into and accepted (one sudo from the 13 Nov idle test; by-design package files now listed in the rules). Tested: a planted file in /etc/profile.d and a setuid file in /tmp were both flagged red, then removed.
- Installed for it, official: arch-audit, clamav, fwupd; timers on for ClamAV's virus list and fwupd's list. LLMNR off (/etc/systemd/resolved.conf.d/kiln-no-llmnr.conf); port 5355 closed, DNS works.
- Owner installed the rules hook; the session summary shows the sentry's report. The sentry caught the install itself and named the owner's command.
- DNS (owner's decision, 14 Nov): mlrig relies on the OPNsense router's blocking; no public DNS on the machine, as it would skip the router. Firefox's own encrypted DNS off by policy. Choice recorded in /etc/kiln/dns-filtering; the sentry checks it and the browsers. Other Kiln machines choose at install: docs/INSTALL.md, Blocking bad sites. Optional: Quad9 as the router's upstream, set in OPNsense. Not built yet: sharing rules with other Kiln machines; the generic rules are kept apart in config/sentry/rules.toml for that.

### 14 Nov 2026 — Claude Code, Kiln's kernel, overnight

- Stage 2 (AutoFDO from this machine's recording) booted cleanly at 00:45. One run: CPU same as stock; worst wake-up 2.07 ms and audio timing 0.03, like stage 1 and better than every stock run.
- Found: with full LTO the kernel's own build rules apply AutoFDO only partly and give Propeller nothing to work with. `kernel/kiln-lto-profiles.patch` fixes it; reviewer: sound, untested upstream. Stage 2 rebuilt with it and checked (code map 8.1 MB; 612 split functions), not yet installed.
- Propeller tool built: ~/.cache/kiln-kernel/propeller-src/build/propeller/generate_propeller_profiles. Its download checksums are in kernel/README.md.
- Next, in the morning: install ~/.cache/kiln-kernel/stage2/*.pkg.tar.zst (four packages), owner restarts; `sudo kernel/profile.sh ~/.cache/kiln-kernel/profile-stage2 ~/.cache/kiln-kernel/stage2/src/cachyos-7.3.4-1 <tool>` (full paths); `kernel/build.sh 3 ~/.cache/kiln-kernel/profile-stage1/kiln.afdo ~/.cache/kiln-kernel/profile-stage2` (stage 3 must use the same AutoFDO profile as stage 2); install; owner restarts; measure; boot tests against stock 7.3.4.

### 13 Nov 2026 — Claude Code, Kiln's own kernel, stage 1

- Owner asked for the full-fat kernel, as the boot default. `kernel/`: CachyOS's build script with Kiln's changes, reviewer checked (CONCERNS, all answered: the BORE patch's checksum added; the default set only after a good first boot; no hand edit of /boot/limine.conf; back-out written in kernel/README.md).
- Stage 1 built (BORE, full LTO, -O3, x86-64-v3, NVIDIA module 620.70.06) and installed as `linux-cachyos-kiln` 7.3.4, second in the boot menu. Stock and LTS kernels unchanged.
- Next: owner restarts and picks linux-cachyos-kiln by hand. Then check desktop, network, `nvidia-smi`, guard, snapshots; set `BOOT_ORDER="*kiln, *, *lts, *fallback, Snapshots"` in /etc/default/limine and run `limine-update`; measure.sh run; AutoFDO profile with perf during a kernel build; stage 2. Propeller (stage 3) needs google/llvm-propeller built from source, reviewer first.

### 13 Nov 2026 — Claude Code, CachyMod ideas tested

- Owner asked what to take from CachyMod (archived 13 Nov 2026; not adopted). Two live kernel settings tested on the stock kernel, predictions written first: TEO idle governor and lazy preemption. Neither gained anything; lazy's one good figure did not repeat. Both stay at the defaults, nothing made permanent. results/tuning-2026-11-13/.
- Still to try, with the boot tests: linux-cachyos-bore-lto with its ready-built nvidia-open, as an extra boot entry, reviewer first. The rescue kernel stays untouched.
- Watcher now also checks the boot partition's free space.

### 13 Nov 2026 — Claude Code, log gap, login screen

- Owner's decision: CachyOS's login screen stays as it is. Claude's memory note about changing it removed.
- Log gap fixed in the rules hook: it asks the guard first, with the guard's own check, and does nothing for a call the guard will block. A change whose after step has not come within an hour is marked NOTRUN, its pending file removed, and `undo` skips it. 35 tests pass. Owner installed it; the first change after closed 12 leftover entries as NOTRUN, none wrongly.

### 13 Nov 2026 — Claude Code, updates, NVIDIA, the Omarchy look, baseline

- Owner asked for all of: push, updates, NVIDIA checks, the Omarchy look, the baseline. All done.
- Updates: flex, noctalia 5.5.0, openssh. The agent icons work on Noctalia 5.5.0.
- NVIDIA: driver 620.70.06 for both kernels, the 4090 idles, the desktop runs on the WX 3200. `python-pytorch-opt-cuda` (Arch's x86-64-v3 build) installed; `scripts/test-pytorch.py` passes; warm GPU speed level with v1. NVIDIA's sleep services stay off, as CachyOS intends. results/nvidia-cachyos-2026-11-13/.
- Omarchy look: Tokyo Night, solid windows, Omarchy's animations, in `~/.config/hypr/config/kiln.lua` (copy in config/hypr/kiln.lua). CachyOS's keys kept.
- Baseline against Ubuntu: CPU level or a little faster; audio and responsiveness under load clearly better. Performance mode gains nothing over balanced, so balanced stays. results/cachyos-2026-11-13/PREDICTIONS.md.
- gpu-unlock, which Ubuntu's run had: owner's decision, not for Kiln.

### 13 Nov 2026 — Claude Code, pull-down Claude and agent icons

- Owner installed the new rules hook. Checked live: a change from the operator ran; the same change from a helper was refused with the right message.
- Middle mouse opens and hides Claude Code in a pull-down window, carrying on the last conversation.
- Four boxed icons on the bar, one per agent: blue inactive, green working, red needs the owner. Each shows a note on hover; clicking opens the pull-down. Fed by Claude Code hooks and the watcher's service. See lessons/agents.md.

### 13 Nov 2026 — Claude Code, agents

- Owner asked for the agent design and approved it. Operator: Opus 5.5 high, the only one that changes things. Reviewer: Opus 5.5 max effort (was Fable 5.2 high until 29 Nov; owner: Fable only for OpenConsult), read-only, before risky changes. Researcher: Opus 5.5 high, read-only. Watcher: `kiln-watch`, a script on a daily timer, installed and running; first report: all well. See docs/PHILOSOPHY.md, Agents.
- Rules hook: helpers cannot change anything; one Claude window at a time; the watcher's report in the session summary. 32 tests pass. Waiting for the owner to run `sudo sidekick/install.sh`, which also installs the new machine rules.
- `~/.claude/settings.json` now names `claude-opus-5-5` as the model.

### 13 Nov 2026 — Claude Code, CachyOS against Gentoo

- Owner asked: v1's five-program test on CachyOS, against v1's Gentoo results. Same files and work, outputs match v1's exactly. CachyOS is as fast or faster on all five: dav1d 1.0%, SQLite 5.6%, RawTherapee 7.8%, LightCraft 21% faster, darktable 0.5% slower. LightCraft's gain is mostly CachyOS's huge pages setting. results/cachyos-vs-gentoo/, lessons/speed.md.
- Installed for it, official packages: `rust`, `darktable`, `rawtherapee`, `meson`, `nasm`. Owner chose to keep them for now. The lab in /tmp/kiln-lab goes at restart.

### 13 Nov 2026 — Claude Code, weather

- Desktop weather asked for a location. Owner chose auto-locate; it works, but places the machine in central London. A town name in `[location] address` is the fix if that is wrong.

### 13 Nov 2026 — Claude Code, x86-64-v3 packages

- Owner's decision: no compiler benchmark. CachyOS's v3 packages whenever they exist; otherwise wait for CachyOS (owner chose this over rebuilding the 72 generic system packages after every update). From-source builds use x86-64-v3 instead of CachyOS's `native`. pacman already moves to v3 builds by itself; `kiln-v3` reports what is generic. See lessons/packages.md.

### 13 Nov 2026 — Claude Code, black background

- Owner asked for a black wallpaper. Noctalia's wallpaper is off, Hyprland's background is black, and Noctalia uses its built-in colour scheme instead of colours from the wallpaper.

### 13 Nov 2026 — Claude Code, window layout

- Owner asked for no gaps, and 1 window full, 2 halves, 3 thirds, 4 quarters. Done, and from 5 on, Claude's choice: 4 columns, extra windows stacked from the right, so 8 make a 4 by 2 grid. Corners squared; the 2-pixel active border kept.

### 13 Nov 2026 — Claude Code, screen and mouse

- Owner asked for the screen's full mode with VRR, and mouse copy and paste. The screen now runs 5120x1440 at 120 Hz with VRR always on. Mouse forward copies, back pastes; a terminal gets Ctrl+Shift. See lessons/desktop.md.

### 13 Nov 2026 — Claude Code, sidekick checked

- `sidekick/install.sh` is installed: every installed file matches the repo. A test change got before and after snapshots of root and home, and log lines. 24 sidekick tests pass. The guard's own tests are blocked for Claude, as designed; the owner runs them.
- Guard OK: only the P2 is writable. No failed services. Both kernels in the boot menu. NVIDIA 620.70.06 and Hyprland 0.57.2 working.
- Small gap: when the guard blocks a command, the rules hook has already taken a "before" snapshot and logged it, with no closing line, and leaves a file in /var/log/kiln/pending. `undo` skips such entries, so it is harmless.

### 13 Nov 2026 — Claude Code, first start on CachyOS

- CachyOS installed on the P2: btrfs, Limine, kernel 7.3.3 with the LTS 6.18 kernel as the rescue entry, snapper with limine-snapper-sync and snap-pac, NVIDIA 620.70.06 working, Hyprland 0.57.2. No failed services.
- All other disks were already plugged in at first start. Nothing on them was mounted or touched. The owner installed the guard; all four other disks are locked.
- Memory notes restored. The owner installed policy/sudoers-kiln as /etc/sudoers.d/10-kiln.
- Sidekick rewritten for v2: changes are snapshotted and logged, then run without asking; only `git push` asks. New hard limits in code: rescue packages, snapshot services and snapshots cannot be removed, and the owner's personal files (anything in /home/indy outside hidden folders, ~/Projects and Claude's space; the owner allowed ~/Projects the same day) cannot be deleted. A session-start summary and desktop notices for kernel and driver changes. CachyOS's limine-snapper-sync replaces v1's boot menu code, and `restore` now runs limine-snapper-restore. 24 tests pass.

### 13 Nov 2026 — Claude Code, v2 started

- Owner's decisions: Kiln moves to CachyOS. Claude Code becomes the superuser, acting without asking and keeping the owner informed, as the owner hardly read the approval requests. The owner agreed to the safety model in docs/PHILOSOPHY.md. Start fresh on a new `v2` branch. The Crucial P2 can be wiped.
- Owner asked for a Kiln story about the switch: kiln-stories/the-pots-were-already-fired.md. kiln-stories/ and ai-bug-reports/ copied from v1. Claude's v1 memory notes saved in claude-memory/, except the owner's Reddit post plan, kept out of this public repo. Correction: the 12.5% faster kernel compile was GCC rebuilt with LTO and profiles, not Clang as Claude first told the owner; Clang gained 5.4%.
- Part 1 done. ISO: cachyos-desktop-linux-260809.iso, 3,188,850,688 bytes, SHA-256 959f6577f45e25ee9fd8c220fd221b08e4ea79412c7315c0f922dd6d86d5e33c. Checksum OK, and a good signature from CachyOS's key 882DCFE48E2051D48E2562ABF3B607488DB35A47, which matches wiki.cachyos.org. Both repo folders were fully pushed. Six Claude memory notes from v1 sessions were found only on the P2; see the owner's decision on keeping them.
- v1's last commit pushed to `stage1-guards`. Wrote docs/INSTALL.md, after checking CachyOS's current installer: Limine is its default boot loader since January 2026, with snapshots in the boot menu.
- Wrote docs/DECISION-cachyos.md, docs/PHILOSOPHY.md and policy/CLAUDE.md, the new machine rules, as a draft until the safety pieces are installed.

## 14 Nov 2026, 09:22: keyring fix (tested 09:23: "gkr-pam: unlocked login keyring", one daemon, no prompt)

- Stage 3 kernel installed and booted; first measure run in results/cachyos-2026-11-14-2 (audio 128 dropped out, owner was using the PC; repeat). Still to do: repeat runs, stock comparison, 5 boot timings each, write-up in results/kernel-kiln-2026-11-13/README.md.
- Keyring prompt at login (owner asked). Reviewer: CONCERNS, answered. /etc/pam.d/greetd now has `auth optional pam_gnome_keyring.so` and `session optional pam_gnome_keyring.so auto_start`; ~/.local/share/keyrings/Default_keyring.keyring renamed login.keyring, `default` says login. Owner says keyring password = login password. Backup (taken once): ~/.cache/kiln-keyring-backup/.
- Check after log-in: `journalctl -b | grep gkr-pam` should say the login keyring was unlocked; exactly one gnome-keyring-daemon for indy, the systemd unit; no prompt.
- Back out: copy the greetd backup back; for the keyring, with daemons stopped, `mv login.keyring Default_keyring.keyring` and `printf Default_keyring > default` (never copy the old folder back).
- Hello CachyOS autostart: `Hidden=true` added to ~/.config/autostart/cachyos-hello.desktop; app not removed.
- Later, separate reviewed change: /etc/pam.d/passwd has no pam_gnome_keyring line, so a login password change won't carry to the keyring.

## 14 Nov 2026: next after the kernel work, the sentry (owner agreed)

- A security watcher, built like `kiln-watch`: a script on a timer, read-only, never changes the machine; the operator fixes, with the reviewer. Icon on the bar: blue clear, amber update or setting due, red possible threat, plus a desktop notice. No AI on a timer, no reading the owner's email.
- Daily: arch-audit (known holes in installed packages); ufw on and rules unchanged; new open ports (LLMNR on 5355 is open now: switch it off); new autostart entries, services, setuid files; changes to /etc/pam.d, sudoers, ssh keys; failed logins and sudo use not from the operator; new foreign packages (AUR, pip, npm). Weekly, when idle: ClamAV scan of ~/Downloads; new destinations per program; fwupd. DNS blocking of malware and phishing sites: owner to choose a service (e.g. Quad9). Skip rkhunter and OpenSnitch.
- Sharing with other Kiln machines through GitHub (owner asked): share generic rules and fixes only, in the repo, never this machine's findings (public repo). Signed commits; other machines' watchers report "new rules", and their operator reviews them with the reviewer before applying. Never applied automatically. Each push asked as usual.

## 14 Nov 2026, 10:00: stage 3 measured, stock comparison next

- Stage 3 runs: results/cachyos-2026-11-14-2 (owner using the PC) and -3. 7-Zip +0.5 to 0.7% over stock, sysbench same, worst wake-up 2.12 and 2.20 ms (stock 2.43 to 3.25), audio unclear (0.02, 0.53).
- Next: owner boots stock 7.3.4 (Limine remembers the last entry), says "On stock. Measure it."; two `measure.sh new` + `run`; then 4 more stock boots, then Kiln picked in the menu and 4 more Kiln boots. Boot times from `journalctl -b -N | grep 'Startup finished'`. Check the uwsm flash is gone at login. Then write up results/kernel-kiln-2026-11-13/README.md against the predictions; then a one-command rebuild and a new-kernel notice in kiln-watch; then the sentry.
- 7.4 (owner agreed, 14 Nov): wait for the final release in CachyOS (expected mid to late December; 7.4-rc2 on 9 Nov), not the rc. Then rebuild all three stages with the same settings, as the first use of the one-command rebuild; check kiln-lto-profiles.patch still applies and fits, reviewer first.
- Audio, for later (owner, 14 Nov): the owner will bring a Focusrite Scarlett 18i20 (3rd gen) next weekend to try. Then: PipeWire `default.clock.allowed-rates` (now only 48000) in ~/.config/pipewire/pipewire.conf.d/; check the interface's rates and channels; alsa-scarlett-gui for routing (kernel scarlett2 driver); MSD mode off if it starts in it; measure.sh audio on the interface; real-time priority for audio apps; `threadirqs` only if 64 samples is wanted. Test apps: Bitwig Studio (native Linux; Flathub or AUR, reviewer first for AUR; owner's licence) and SoundCraft (github.com/storytold/soundcraft, Rust DAW, pre-alpha: no interface or buffer choice yet, so uses the default device through ALSA; Flatpak or AppImage, check the download first). Bitwig for the latency test. Nothing changed yet.
- Experiment (owner, 14 Nov): read a score from a PDF and write it as MIDI in SoundCraft, through its MCP server (`soundcraft-cli mcp`, limited with --automation-read-root/--automation-write-root to one project folder). Check by its Score Editor screenshot against the PDF, and by playback. Owner chose Beethoven's Moonlight Sonata, 1st movement first (public domain, IMSLP); 3rd movement as a second round. Keep a bar-by-bar list of doubtful spots; for long or dense scores, compare with an OMR tool (Audiveris to MusicXML to MIDI).
- Later: the owner's Behringer DeepMind 12 (analog, 12 voices). USB MIDI is class-compliant on Linux; its sound goes by cable into the Scarlett's inputs. Bitwig can drive it as a hardware instrument; check whether SoundCraft can send MIDI to an outside device. Behringer's editor and firmware tools are for Windows and Mac only.
- 14 Nov, 11:05: stock 7.3.4 measured (results/cachyos-2026-11-14-4 and -5): 7-Zip 10803/10834 and 216.6k/217.1k, sysbench 1728/1722, worst wake-up 3.96/2.97 ms, audio 0.60/0.63. So no CPU gain against today's stock; wake-up gain holds (Kiln 2.07 to 2.20 in all five runs, stock 2.43 to 3.96 in all six). Owner now doing boots: 5 on stock (the 10:00 boot is the first), then 5 on Kiln. Then read `journalctl --list-boots` and each boot's "Startup finished" line, and write up.

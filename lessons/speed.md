# Speed

Measuring speed on CachyOS, and what made a difference.

- CachyOS's kernel sets transparent huge pages to `always` (defrag `defer+madvise`). v1's Gentoo kernels used `madvise`. On LightCraft's photo render this alone was about 19%: 0.70 s against 0.86 s. Switch it for a test with `echo madvise | sudo tee /sys/kernel/mm/transparent_hugepage/enabled`; it resets at restart. 13 Nov 2026, `results/cachyos-vs-gentoo/`.
- CachyOS against v1's Gentoo, five programs, 13 Nov 2026: as fast or faster on all five, from 0.5% slower (darktable, noise) to 21% faster (LightCraft).
- Check outputs before timing. dav1d's frame checksums and LightCraft's picture must match v1's: `5dc6df32af29d714a1f37f61729a4a6e` and `980a227c7f528843`. LightCraft's GPU picture differs (`6de59cd0acb28e9c`), which shows v1 ran on the CPU.
- `LIGHTCRAFT_GPU=0` keeps LightCraft on the CPU. With the GPU on, a single render is slower, 0.91 s against 0.70 s, as starting the GPU costs more than it saves.
- SQLite's `speedtest1.c` needs `-DSQLITE_ENABLE_RTREE` itself, or it stops at once, even when the library has R-Tree.
- The disk guard checks every program a script runs before it starts. Build in one script and time in another, and make links such as `current` before the timing script is named in any command, even `bash -n`.
- raw.pixls.us answers `getfile.php/2414` with a short error text; the full address in LightCraft's `xtask/src/raw_samples.rs` works. Always check the checksum.
- Baseline, 13 Nov 2026, `results/cachyos-2026-11-13/PREDICTIONS.md`: CachyOS matches Ubuntu's CPU figures (0.3% to 2.5% faster), and under full load gives clean audio at 128 samples against 256, and a worst wake-up delay of 3.1 ms against 11.0 ms.
- Power mode performance gains nothing over balanced on this machine: all CPU figures within 0.5%. Leave it on balanced.
- `pgrep -f` matches the shell that runs it, if that shell's command line holds the same words. A wait loop `while pgrep -f "[m]easure.sh run"` written into the same command waited for itself. Start the second job from a separate command, or wait on a PID.

- CachyMod's TEO idle governor and lazy preemption, tested live on 7.3.3-1-cachyos, 13 Nov 2026: no gain from either. TEO used 4% more power at idle; lazy's one good worst-case figure did not repeat. Keep menu and full. Repeat any surprising single run before acting on it. `results/tuning-2026-11-13/`.
- measure.sh's audio test plays through the monitor's DisplayPort audio. If the screen sleeps or is switched off mid-run, the audio line reads no-data and `Setup` shows no screen. Keep the screen awake for a full run.
- Kernel profiling with perf needs `kernel.kptr_restrict=0` while recording: CachyOS sets 2, which hides kernel addresses even from root, and `llvm-profgen` then says "no kernel is found in mmap events". `kernel/profile.sh` lowers it only while recording. On this hybrid CPU, `-e BR_INST_RETIRED.NEAR_TAKEN:k -b` records on both P and E cores, and llvm-profgen reads both.
- The disk guard reads `x=${1:?some message}` unquoted as separate words; a message containing the word "source" looked like a command running a file called by the next word. Quote such lines.
- The kernel's `scripts/Makefile.autofdo` and `Makefile.propeller` pass the linker its profile settings only with thin LTO. With full LTO the code is generated in the linker, so AutoFDO is only partly used (no split functions) and the Propeller code map is near empty (460 bytes, not 8 MB). Check `llvm-readelf -S vmlinux | grep bb_addr_map` before profiling for Propeller. `kernel/kiln-lto-profiles.patch` fixes it.
- `makepkg` stops with "already built" if the stage folder holds packages of the same name and version. Move them aside before a rebuild, never install from that folder without checking the files are new.
- Kiln's own kernel (14 Nov 2026, results/kernel-kiln-2026-11-13): BORE, full LTO, -O3, AutoFDO and Propeller from this machine gave no CPU gain against stock CachyOS 7.3.4 and 70 ms off a 38 s boot; the worst wake-up under full load fell from 2.43-3.96 ms (stock, 6 runs) to 2.07-2.20 ms (Kiln, 5 runs). Compare against the stock kernel of the same version: the first round's CPU lead was only against the older stock.
- Boot time here is mostly firmware (21 s) and the Limine menu wait (5 s); the kernel is under 1 s.
- sched-ext schedulers against BORE, 20 Nov 2026 (`results/sched-ext-2026-11-20/`, `scripts/sched-bench.sh`, one run each): idle NVMe identical for all; under full load BORE gave the best wake-up delay (median 54 us, 99.9% 62 us) and NVMe latency; lavd and p2dq were worst. cake was the one surprise: wake-up near BORE's, and the fewest audio dropouts (clean at 64 samples, 4 dropouts at 32, against BORE's 8-10 and 109-230). flash and cosmos cost 15-20% CPU throughput. Keep BORE; try cake again, with repeats, for low-latency audio work.
- sched-ext round 1 on stock linux-cachyos 7.3.8, 15 Dec 2026 (`results/sched-ext-2026-12-15-round1/`, plan `scripts/sched-plans/round1.txt`, 3 rounds in rotating order, BORE 9 times, performance profile, S/PDIF output, medians). Under a compile load on all 32 threads:
  - bpfland: the best tail. Wake-up 99.9% 68 us (BORE 923), NVMe 99% 101 us (BORE 1036), 32-sample audio 44 dropouts (BORE 786). Median and 7-Zip equal to BORE.
  - cake 1.4.3: the best audio, 0 at 64 samples and 6 at 32 (BORE 97 and 786); wake-up and NVMe tails like BORE's.
  - beerland, flash, p2dq, cosmos, lavd (with or without `--performance`): worse than BORE, by 10-30 times on 32-sample audio. flash stalled once (the kernel's sched-ext watchdog dropped it after 5 s; the machine fell back to BORE by itself; a 2 s worst wake-up).
  - BORE's runs barely drifted (99% 59-63 us). One BORE run had a 104 ms worst wake-up.
  - Stock BORE's 99.9% (923 us) is far worse than the 62 us of 20 Nov, which was on Kiln's own kernel.
  - Nothing changed at boot. Round 2 (`round2.txt`) tunes bpfland and cake.
- sched-ext round 2, 16 Dec 2026 (`results/sched-ext-2026-12-16-round2/`, plan `scripts/sched-plans/round2.txt`, 3 rounds, BORE 9 times, as round 1). Predicted: shorter slices help audio, `--no-preempt` hurts, P-cores only costs throughput. Medians under a compile load on all 32 threads (wake-up 99.9%, NVMe 99%, dropouts at 64 and 32 samples):
  - BORE 945 us, 1056 us, 86 and 804. bpfland as it comes: 69 us, 246 us, 0 and 46. bpfland is still the best all-round; round 1's result holds.
  - `-g 50`: 65 us, 244 us, 0 and 19 (12-50): a little better on audio, within the spread of 3 runs. `-m turbo`: same as default. `-s 800`, `-s 3200`: no better; `-s 400`: worse (731 us, 513 dropouts at 32). So the prediction on slices was wrong.
  - `--no-preempt`: far worse everywhere (1.5 ms wake-ups, 29,000 dropouts at 32). `-m 0-15` (P-cores only): 7-Zip halved, no gain.
  - cake and cake `--kernel-signals on`: still the best audio (0 and 4-6), but wake-up and NVMe tails like BORE's (582-721 us, 987 us).
  - No stall this round. 7-Zip within 2% for all but P-cores.
  - The disk changed under the test: after the first run, idle 4k reads fell from about 14,500 to 8,100 a second (67 to 121 us) and sequential from 2,450 to 1,700 MB/s, for every scheduler, BORE included; the same for the whole of round 1 stayed at 14,500. The P2 read 52-57 C afterwards. Cause not found; a fresh 2 GB file read at 10,800 a second right after. Comparisons inside round 2 stand (all runs but BORE's first were in the slower state); NVMe figures across rounds do not.
  - Recommendation: if a sched-ext is wanted day to day, bpfland as it comes (or `-g 50`) through scx_loader; cake only for audio work. Nothing changed at boot; the owner decides.
- bpfland trial, from 16 Dec 2026 (owner's word): scx_loader enabled with scx_bpfland, no flags (config/scx/; the rescue LTS kernel left out by a drop-in). measure.sh before and after (results/bpfland-trial-2026-12-16/): CPU the same, audio at 64 samples 2 dropouts against BORE's 372, worst wake-up 2.23 against 2.86 ms. Keep `auto_mode = []`: without it scx_loader adds `-m auto`. After an scx-tools update check `ps -o args= -C scx_bpfland` shows plain scx_bpfland. For sched-bench.sh runs, stop the loader first (`sudo systemctl stop scx_loader; sudo systemctl mask --runtime scx_loader`), or a D-Bus call can bring bpfland back mid-run; unmask after. Off for good: disable scx_loader and remove /etc/scx_loader/config.toml.

## Old profiles on a new kernel (8 Dec 2026)

- Kiln's kernel 7.3.8 built once with the AutoFDO and Propeller profiles from 7.3.6 (`kernel/rebuild.sh reviewed --saved-profiles`)
  gave 4 objtool "unreachable instruction" warnings on vmlinux, in __schedule among others; the fresh-profile 7.3.6 build gave none.
  It was not booted. A point release is enough drift for Propeller. For a new kernel version, use the three-stage rebuild.
  Details: results/kernel-7.3.8-2026-12-08.
- 9 Dec 2026, owner: Kiln's own kernel retired; the stock `linux-cachyos` is the default. Its only measured gain was the worst wake-up under full load (above); the cost was a three-restart rebuild for every CachyOS kernel and NVIDIA driver update. The cake scheduler (lessons/audio.md) works on stock.
- Kernel 7.4.0-3 against 7.3.8, both with bpfland, 25 Dec 2026 (`results/kernel-7.4-2026-12-24/`): no difference that matters. CPU within 0.6%, audio clean at 128 in both, worst wake-up 1.62 against 2.23 ms (one run each). Set the sound output to S/PDIF for measure.sh and back afterwards; `systemd-inhibit --what=idle:sleep` keeps Noctalia's screen on for the whole 30 minutes.
- Kernel 7.4.0-6 with cachyos-settings 1.5.0 (huge-page defrag now `madvise`) against 7.4.0-3, both with bpfland, 28 Dec 2026 (`results/kernel-7.4.0-6-2026-12-28/`): no difference that matters; CPU within 0.3%, audio clean at 128, worst wake-up 1.39 against 1.62 ms. A tmpfiles line marked `!` is applied only at boot: `systemd-tmpfiles --create --boot FILE` sets it live.

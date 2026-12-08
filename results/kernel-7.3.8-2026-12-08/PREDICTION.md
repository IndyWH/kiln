# Kiln kernel 7.3.8, one build with the 7.3.6 profiles: prediction (8 Dec 2026, before the build)

Owner's choice: one build and one restart (`kernel/rebuild.sh reviewed --saved-profiles`), not three stages.
The AutoFDO and Propeller profiles were recorded on 7.3.6-3; on 7.3.8 they fit less well.

Before: results/cachyos-2026-11-28-2 (7.3.6-3, three-stage build): sysbench 1731 / 39337, 7-Zip 10830 / 217379,
wake-up worst 2.07 ms, audio clean at 256 on that run (128 on other runs, output-dependent: lessons/audio.md).

Prediction:
- CPU within 1 % of the before numbers; at worst 2 % slower, from hot code in changed functions sent to the cold part.
- Wake-up and audio: no change beyond run-to-run noise.
- Build log: more `warning: block #` lines than 7.3.6's 4 (tens, maybe a few hundred); no objtool warning on vmlinux;
  kiln-lto-profiles.patch applies without fuzz. Otherwise: do not restart, `kernel/rebuild.sh back`.
- After the restart, before `kernel/rebuild.sh`: `journalctl -k -b` with no WARNING, BUG, Oops or unwind lines.

7.3.6-3's packages kept in ~/.cache/kiln-kernel/last-good-7.3.6-3 until measured. Its build log: rebuild/log/build-stage3-7.3.6-3.log.

## Result (8 Dec 2026, 22:45): not used

Built and installed, but the log failed the pre-set check: 4 objtool warnings on vmlinux ("unreachable instruction" in
__mmdrop, __schedule, mmap_region, btrfs_do_readpage; 7.3.6-3's fresh-profile build had 0), and 17 `warning: block #`
lines (7.3.6: 4). The patch applied without fuzz. Never booted: `kernel/rebuild.sh back` put 7.3.6-3 back.
The 7.3.8 log is in rebuild/log/build-stage3.log.

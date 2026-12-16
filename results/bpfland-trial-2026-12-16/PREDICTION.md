# bpfland trial, prediction (written 16 Dec 2026, before measuring)

Change: scx_loader enabled at boot with scx_bpfland, no flags (config/scx/config.toml). Owner's word, 16 Dec.
Measure: `scripts/measure.sh run` on BORE (before) and on bpfland (after), same day, machine otherwise idle
(no builder run), balanced power profile as used day to day.

Predicted, from sched-ext rounds 1 and 2 (performance profile, S/PDIF):
- CPU throughput (sysbench, 7-Zip): within 2% of BORE.
- Responsiveness under load (wake-up delay): median about the same; 99.9% far lower (rounds: 69 us against ~945 us).
- Audio under load: fewer dropouts at small buffers (rounds: 46 against ~800 at 32 samples; 0 against ~90 at 64).
- Idle desktop: no visible difference. Risk: a sched-ext stall drops back to BORE by itself (seen once with flash,
  never with bpfland in 18 runs).

## Result, 16 Dec 2026 (measure.sh run, balanced, screen on, machine otherwise idle)

Before: results/cachyos-2026-12-16 (BORE). After: results/cachyos-2026-12-16-2 (scx_bpfland, no flags, by scx_loader).

| | BORE | bpfland |
|---|---|---|
| Audio, smallest clean buffer under full load | 128 | 128 |
| Audio at 128: worst timing, share of the buffer | 0.61 | 0.01 |
| Audio at 64: dropouts | 372 | 2 |
| Wake-up delay under load: median, 99%, worst | 0.06, 0.06, 2.86 ms | 0.06, 0.06, 2.23 ms |
| sysbench 1 / 32 threads | 1737 / 40430 | 1737 / 40429 |
| 7-Zip 1 / 32 threads (MIPS) | 10823 / 216469 | 10828 / 218606 |

As predicted: CPU the same (7-Zip +1%); audio far steadier under load (64 samples nearly clean, 128 with almost no
timing pressure). measure.sh gives no 99.9% for wake-ups; the worst fell 2.86 to 2.23 ms. One run each.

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

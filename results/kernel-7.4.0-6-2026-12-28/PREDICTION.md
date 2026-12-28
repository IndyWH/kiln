# Kernel 7.4.0-6 and cachyos-settings 1.5.0, 28 Dec 2026

Before: results/cachyos-2026-12-24, kernel 7.4.0-3, bpfland 1.1.5, balanced, huge-page defrag `defer+madvise`.
Now: kernel 7.4.0-6 and cachyos-settings 1.5.0, whose defrag is `madvise` (set live with its own tmpfiles line, as the
next start will). Both changed together, so a difference is not one's alone.
Prediction, written before the run: no difference that matters. CPU within 1% (sysbench 1738 / 40417, 7-Zip 10767 / 218856);
audio clean at 128 samples, a few dropouts at 64; worst wake-up 1.5 to 3 ms.

Result (results/cachyos-2026-12-28, one run): as predicted. sysbench 1737 / 40328, 7-Zip 10786 / 218789, all within 0.3%;
audio clean at 128, dropouts at 64 as before; worst wake-up 1.39 ms (1.62 before). Monitor off during the run, S/PDIF output.

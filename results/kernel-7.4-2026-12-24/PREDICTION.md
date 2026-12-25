# Kernel 7.4.0-3, 24 Dec 2026

Before: results/cachyos-2026-12-16-2, kernel 7.3.8-1, bpfland 1.1.5, balanced. No fresh 7.3.9 run was made, and NVIDIA,
mesa and systemd 263 changed too, so a difference is not the kernel's alone.
Prediction, written before the run: no difference that matters. sysbench and 7-Zip within 1% (1737 / 40429 events per
second, 10828 / 218606 MIPS); audio clean at 128 samples, a few dropouts at 64; worst wake-up delay 2 to 3 ms.

Result (results/cachyos-2026-12-24, one run): as predicted. sysbench 1738 / 40417, 7-Zip 10767 / 218856, all within 0.6%;
audio clean at 128, 8 dropouts at 64 (2 before); worst wake-up 1.62 ms (2.23 before), better than predicted, one run only.

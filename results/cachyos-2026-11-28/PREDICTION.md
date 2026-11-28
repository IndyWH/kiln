# Kiln kernel 7.3.6-1 to 7.3.6-3: prediction (written 28 Nov 2026, before any measurement)

This folder: the "before" run, on linux-cachyos-kiln 7.3.6-1 (BORE, Clang full LTO, -O3, AutoFDO + Propeller,
built with Profi on in the compile step). The "after" run goes in the next folder, on 7.3.6-3.

What changes: CachyOS's 7.3.6-3 (an amdgpu HDMI VRR fix, which does not touch this DisplayPort desktop) and
Profi turned off for AutoFDO, in the compile step (upstream) and the linker (Kiln's patch). New profiles are
recorded on the new kernel, as always. So the result is the source change, the Profi change and fresh profiles
together; they cannot be told apart from one before-and-after pair.

Prediction:
- CPU tests (sysbench, 7-Zip): within 1 %, as before. They spend little time in the kernel.
- Responsiveness (worst wake-up delay under full load): within the run-to-run spread of the 13 Nov runs.
- Audio: clean at the same buffer size as before.
- Boot times: within 0.5 s.
- If anything moves, it moves slightly in the new kernel's favour (Google measured Profi as slower with
  FS-AFDO profiles), but too little to see above the noise here.

## Before-run note (28 Nov 18:15)

Audio is worse than on 14 Nov: smallest clean buffer 512 samples (256 had 6 dropouts), against 128 on 14 Nov (cachyos-2026-11-14-5, the Kiln kernel then). CPU and wake-up delay match 14 Nov. Not yet explained: the kernel (7.3.6-1 since 24 Nov), the audio device chosen, or something running. To check after the rebuild, before blaming the new kernel.

## Result (28 Nov 21:17; after-run in results/cachyos-2026-11-28-2, on 7.3.6-3 stage 3)

| | Before, 7.3.6-1 | After, 7.3.6-3 | Change | 14 Nov, Kiln 7.3.4 |
|---|---|---|---|---|
| 7-Zip, 1 thread (MIPS) | 10,717 | 10,830 | +1.1 % | 10,831 |
| 7-Zip, 32 threads | 216,455 | 217,379 | +0.4 % | 216,995 |
| sysbench, 1 thread (events/s) | 1,727 | 1,731 | +0.2 % | 1,726 |
| sysbench, 32 threads | 39,273 | 39,337 | +0.2 % | 39,213 |
| Worst wake-up delay, full load | 2.07 ms | 2.07 ms | none | 2.20 ms |
| Smallest clean audio buffer | 512 (256: 6 dropouts) | 256 (128: 4 dropouts) | one step better | 128 |

- CPU: within 1 %, as predicted, except 7-Zip on one thread at +1.1 %. That is the before-run being low, not the new
  kernel being fast: the after-run equals 14 Nov's 10,831. One run each, so treat it as noise.
- Wake-up delay: identical. Prediction held.
- Audio: the prediction ("clean at the same buffer as before") was wrong in the good direction, but neither run is
  back to 14 Nov's 128. Dropouts near the edge vary from run to run, so one step is within noise. The loss since
  14 Nov is not explained by the kernel; to look into (PipeWire, which updated since, is the first suspect).
- Profi off, the source change and fresh profiles cannot be told apart from this pair. No sign of harm.

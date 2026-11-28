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

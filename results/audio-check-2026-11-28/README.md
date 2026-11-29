# Audio check, night of 28-29 Nov 2026

Question: why is the monitor's DisplayPort audio (alsa_output.pci-0000_0a_00.1.hdmi-stereo-extra1, the
Radeon card's HDMI/DP audio) clean only from 256 or 512 samples on 28 Nov, when it was clean at 128 on 14 Nov?
Method: `scripts/measure.sh audio LABEL` (120 s of silence per buffer, compile load on all 32 threads), from
audio-night.sh in this folder. Kernel 7.3.6-3-cachyos-kiln, PipeWire 1.6.12. Nobody at the machine.

| Run | Output | 1024 | 512 | 256 | 128 | 64 |
|---|---|---|---|---|---|---|
| now-1 | DP (monitor) | clean | lost at 23:56 | | | |
| now-2 | USB S/PDIF | clean | clean | clean | clean | 59 dropouts |
| no-ananicy (Hyprland at nice 0) | USB S/PDIF | clean | clean | clean | clean | 73 dropouts |
| dp-1 (29 Nov 09:32) | DP (monitor) | clean | clean | clean | clean | 63 dropouts |
| dp-2 ("machine busy" at start) | DP (monitor) | clean | clean | clean | 4 dropouts | |
| dp-3 ("machine busy" at start) | DP (monitor) | clean | clean | clean | clean | 87 dropouts |

- The monitor was switched off at 23:55:26 (its USB hub disconnected in the kernel log), so the DP output went
  away during now-1, and PipeWire moved to the motherboard's USB S/PDIF output. The DP output was not tested.
- On the USB output, with the same kernel, PipeWire and load, 128 is clean, with or without ananicy-cpp's new
  Hyprland rule. So the processor side holds 128; the loss on 28 Nov looks tied to the DP output, not to the
  kernel, PipeWire's scheduling or ananicy-cpp. Not proven until the DP output is tested the same way.
- now-2 ran through snapper's nightly clean-up (23:59), with "machine busy" noted, and was still clean at 128.
- The 20 Nov "clean at 128" (sched-ext-2026-11-20) was 30 s per buffer in performance mode, not 120 s in
  balanced, so it is not a like-for-like baseline. 14 Nov (cachyos-2026-11-14-5, 120 s, balanced) is.
- Changed since 14 Nov near this output (pacman log): the kernel; Mesa 26.2.6 to 26.3.1 (20 and 24 Nov,
  Radeon graphics, not audio); Hyprland 0.57.2-2 (26 Nov); alsa-card-profiles with PipeWire. No firmware
  update. The NVIDIA driver update (24 Nov) does not drive this output.

Was next, with the monitor on and nobody using the PC: `scripts/measure.sh audio dp-1`, `audio dp-2`; if 128
drops out, `audio dp-no-ananicy` as in audio-night.sh, then PipeWire 1.6.11-2 from the pacman cache.

## Morning of 29 Nov (audio-morning.sh, then dp-3)

The monitor's DP output, as things are (ananicy-cpp on, same kernel and PipeWire): clean at 128 in 2 of 3 runs;
dp-2 had 4 dropouts at 128 after the owner had started using the PC ("machine busy" at its start). The 28 Nov
result (256 to 512) did not come back. Answer: no lasting loss on either output; 128 holds, close to its edge
on DP (dp-2). Nothing to change, so the no-ananicy step and the PipeWire 1.6.11-2 downgrade were not run. What
made 28 Nov worse is not known (one run, during a day of builds and benches).

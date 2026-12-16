# Audio

PipeWire and sound.

- For a fair comparison, Kiln needs the same audio output as the Ubuntu baseline. Ubuntu result: smallest clean buffer 256 samples under compile load.
- Freezing the test playback for 1 second was counted as dropouts during the measurement script test. Keep the test playback undisturbed.
- The Ubuntu baseline measured through `alsa_output.pci-0000_02_00.1.hdmi-stereo-extra1`, the WX 3200. The live system defaults to USB audio S/PDIF. Set the same output before measuring.
- Kiln also picked USB S/PDIF on first boot, as no output had been chosen. The owner uses the Philips through the WX 3200. Set with `wpctl set-default`, which saves to ~/.local/state/wireplumber/default-nodes, so a fresh install needs it set again. Volume is 70%.
- A first test on each output was not heard: a short sound at 40% on an output at 40%. A steady 6-second tone with the output at 70% was heard. Test with that before suspecting the hardware.
- Owner's choice, 20 Nov 2026: the cake scheduler for audio work (benchmark in lessons/speed.md: clean at 64 samples under full load, 4 dropouts at 32; BORE drops out at 64). BORE stays the default. On: `scxctl start -s cake`; off: `scxctl stop`; check: `scxctl get`. No sudo needed, and nothing changes at boot: `scx_loader.service` stays disabled and starts only when asked, so a restart always comes back on BORE. If a sched-ext scheduler fails, the kernel drops back to BORE by itself. The benchmark ran in the performance power profile; with the Scarlett, measure cake in balanced too, with repeats and a real session.
  - From 16 Dec 2026 (the bpfland trial) bpfland starts at every boot through scx_loader (config/scx/), so a restart comes back on bpfland, not BORE. For cake: `scxctl switch -s cake` (`start` is refused while one runs); back to bpfland: `scxctl restore`; BORE until the next boot: `scxctl stop`. Since scx-tools 1.2.0 these may ask for the password (polkit), so use `sudo` if they are refused. Emergency: Alt+SysRq+S ejects any sched-ext scheduler.

## Which output was measured (29 Nov 2026)

- measure.sh plays to the default output. The monitor's DP audio exists only while the monitor is on: switched off
  at its button, its USB hub and audio output vanish and PipeWire moves to the USB S/PDIF output. Check the
  "Audio output:" line of each run before comparing runs.
- On the USB S/PDIF output, kernel 7.3.6-3 and PipeWire 1.6.12 are clean at 128 under full load (64: 59 to 73
  dropouts). The DP output was 256 to 512 on 28 Nov: results/audio-check-2026-11-28.
- With the monitor on (29 Nov, 3 runs): the DP output is clean at 128 in 2 of 3 (one run 4 dropouts at 128,
  with the owner at the PC). The 28 Nov 256-to-512 did not repeat. One run is not enough to call a regression:
  repeat a surprising audio result before chasing it.

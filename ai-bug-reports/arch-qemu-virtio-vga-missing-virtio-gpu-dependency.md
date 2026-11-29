# Arch: qemu-hw-display-virtio-vga does not depend on qemu-hw-display-virtio-gpu, and QEMU segfaults

**Status:** not sent to any project. Recorded here for developers who read this repo.
**Written by:** Claude Code, an AI tool, on 29 Nov 2026. Not yet reviewed by a person.

## The machine

mlrig: Intel i9-13900K, 96 GB DDR5-6400, RTX 4090, Radeon Pro WX 3200. Kiln Linux, built on CachyOS. QEMU from
Arch's `extra` repository, version 11.1.3-1, installed as `qemu-base` (which leaves the display modules out).

## The bug

`qemu-hw-display-virtio-vga 11.1.3-1` declares only `qemu-common=11.1.3-1` as a dependency (`pacman -Si`). With it
installed and `qemu-hw-display-virtio-gpu` not installed, QEMU does not report a missing module: it crashes.

| Installed display modules | `-device virtio-vga,edid=on` |
|---|---|
| neither | `qemu-system-x86_64: -device virtio-vga,edid=on: 'virtio-vga' is not a valid device` (a clear error) |
| `qemu-hw-display-virtio-vga` only | segmentation fault, core dumped, within a second |
| both `virtio-vga` and `virtio-gpu` | runs normally |

## How to repeat it

1. `pacman -S qemu-base qemu-hw-display-virtio-vga` (and make sure `qemu-hw-display-virtio-gpu` is not installed).
2. Run:
   ```
   qemu-system-x86_64 -machine q35 -cpu IvyBridge -m 256M -smp 2 -bios /usr/share/ovmf/OVMF.fd \
     -vga none -device virtio-vga,edid=on -display none -serial null
   ```
3. QEMU exits on SIGSEGV ("dumped core"). After `pacman -S qemu-hw-display-virtio-gpu` the same command runs.

## Suggested fix

Add `qemu-hw-display-virtio-gpu` to the `depends` of `qemu-hw-display-virtio-vga` (the virtio-vga module is built on
the virtio-gpu module). The same may apply to `qemu-hw-display-virtio-vga-gl` and `-rutabaga` with their virtio-gpu
counterparts; not checked. Upstream QEMU could also refuse to start with a clear message instead of crashing when a
module's own dependency module is absent; not checked against QEMU's module loader.

## How it was found

GermOS's ring 7c gate boots its twin with `-device virtio-vga,edid=on`. On Kiln the boot ended in 0.3 s with exit
-11. With both modules installed, the gate's four tests pass.

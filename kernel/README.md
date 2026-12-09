# Kiln's own kernel

**Retired 9 Dec 2026 (owner).** Kiln runs CachyOS's stock `linux-cachyos`. This folder is kept in case a later measurement shows a gain worth three restarts per update; see HANDOVER.md and lessons/speed.md.

`linux-cachyos-kiln`: CachyOS's kernel, built here at the strongest settings. BORE scheduler, Clang full LTO, -O3, x86-64-v3, and profiles taken on this machine (AutoFDO, then Propeller). The stock `linux-cachyos` and the rescue `linux-cachyos-lts` stay installed and in the boot menu.

- `PKGBUILD.cachyos`: CachyOS's build script, unchanged, from github.com/CachyOS/linux-cachyos at commit 8c1b372 (13 Nov 2026). `config` is from the same commit.
- `PKGBUILD`: Kiln's copy, made by rebuild.sh from `PKGBUILD.cachyos` + `kiln.patch` (every change) + `kiln-tail.sh` (Kiln's checksums). Its own name; no exact nvidia-utils version, so driver updates never block a system update; checksums for every download.
- `kiln-lto-profiles.patch`: the kernel passes AutoFDO and Propeller settings to the linker only with thin LTO. With full LTO all code is generated in the linker, so without this patch the profiles are only partly used and Propeller has no code map to work from. Reviewer: sound, untested upstream.
- `rebuild.sh`: the one command. Each run does the next step: fetch CachyOS's latest build, make Kiln's from it, check every download, stop for the reviewer; then build, install and ask for a restart, once per stage. A new kernel takes three restarts; a new NVIDIA driver alone, one (it reuses the saved profiles). `reviewed --saved-profiles`: a new kernel in the same series (7.3.6 to 7.3.8) in one build and one restart, with the saved profiles; they fit less well (LLVM ignores blocks that no longer match), so measure after. The saved profiles stay the old ones, so the next driver-only update is a full rebuild, and fresh profiles for this kernel come only with CachyOS's next change. `rebuild.sh status`, `back` (the last good kernel), `cancel`. The last good kernel's packages are kept in ~/.cache/kiln-kernel/last-good, its profiles in profiles/current. Reviewer: see the log in HANDOVER.md. Tests: `bash tests/kernel/test_rebuild.sh`.
- `kiln-tail.sh`: Kiln's checksum lines, filled in by rebuild.sh and added to the end of the PKGBUILD. `upstream-commit`: the CachyOS commit kernel/ comes from.
- `build.sh 1|2|3`: builds as the owner in ~/.cache/kiln-kernel/stageN. Installing is separate. Move old packages out of the stage folder first, or makepkg refuses.
- `profile.sh`: records the AutoFDO and Propeller profiles while a kernel build runs.

## Only the drivers mlrig uses (planned)

Owner, 24 Nov 2026: build only the drivers this machine uses, with CachyOS's `_localmodcfg=yes`. It reads the list in ~/.local/share/modprobed-db/modprobed.db, kept by `modprobed-db` (cachyos repo; user service on, scanning hourly via `config/systemd/user/modprobed-db.timer.d/kiln.conf`). Started with 159 of 6,598. Gain: build time only; a driver never loaded costs nothing when running. Cost: a device first used after the build does not work on this kernel until the next rebuild (the stock kernel has all drivers). Plan: collect for 2 to 3 weeks (the Scarlett, USB sticks, Bluetooth, Cowork's VM drivers), then switch it on for 7.3.6 or 7.4 and compare build times with the full build of 7.3.5.

## Costs

- After an nvidia-utils update, the 4090 does not work on this kernel until it is rebuilt. The desktop's card and the stock kernels are not affected. `kiln-watch` warns when a new driver is among the waiting updates, before it is installed, so the update and `kernel/rebuild.sh` can be done in one sitting; and again after, if the module and driver differ.
- This kernel does not update with `pacman -Syu`; the stock one does. `kiln-watch` says when the stock one is newer; then `kernel/rebuild.sh`.

## Backing out

Snapshots do not cover /boot, so `undo` and `restore` do not remove a kernel. To go back one rebuild: `kernel/rebuild.sh back`, then restart. To remove Kiln's kernel:

    sudo pacman -R linux-cachyos-kiln-nvidia-open linux-cachyos-kiln-dbg linux-cachyos-kiln-headers linux-cachyos-kiln

Then, if it was changed, put `BOOT_ORDER` in /etc/default/limine back to `"*, *lts, *fallback, Snapshots"` and run `sudo limine-update`.

## The Propeller tool

`generate_propeller_profiles`, built as the owner in ~/.cache/kiln-kernel/propeller-src from github.com/google/llvm-propeller at commit e98f399 (12 Nov 2026). Reviewer: CONCERNS, answered. Its downloads have no checksums in its build; recorded here on 14 Nov 2026, and Quipper's matches the one the project keeps for Bazel:

| Download | SHA-256 |
|---|---|
| LLVM, commit 260f2eb1 | 644daff85b1d258f48e2031521189da2cc5b9658e0614e4fd1042eadc1c6d397 |
| Quipper, commit f9eb05fc | 5c747832c94d358847c3b29c5f837271e40b980f7629a95c618eba3817c77679 |
| Abseil 20260107.1 | 05597c3c532197690a31ebad50a7c9c3fb682d3c5a681b20eb03655ffb4e9483 |
| Googletest 1.17.0 | 40d4ec942217dcc84a9ebe2a68584ada7d4a33a8ee958755763278ea1c5e18ff |
| Protobuf 33.4 | bc670a4e34992c175137ddda24e76562bb928f849d712a0e3c2fb2e19249bea1 |

    cmake -G Ninja -S repo -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DLLVM_USE_STATIC_ZSTD=OFF
    ninja -C build generate_propeller_profiles

The kernel's own propeller.rst shows older options (`--format`, `--out`); this version takes `--cc_profile`, `--ld_profile` and `--propeller_options='output_module_name: true'`.

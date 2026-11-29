# Network

The network on the live and installed systems.

- Wired network comes up by itself on the Gentoo LiveGUI image.
- The wired card is an Intel I226-V, driver `igc`, at 1 Gb/s. It was `eno2` on the live system. Wi-Fi and Bluetooth are an Intel AX211, not in use.
- First boot, 3 Nov 2026: on Kiln, `systemd-networkd` ran, but the log never shows `eno2` coming up, on the same port that works on the live system. `config/etc/systemd/network/20-wired.network` is in place. Cause not found yet. The live image has no `journalctl`, so check from Kiln itself.

## Keeping one program on this machine only (28 Nov 2026, CachyOS)

- `sudo systemd-run --wait --pipe -p User=indy -p IPAddressDeny=any -p IPAddressAllow=127.0.0.1 ...` stops a
  program's own connections beyond the machine (tested: the router refused, loopback reached). It does NOT stop
  name lookups: they go through systemd-resolved's socket and 127.0.0.53, and resolved sends them out, so data
  can leave in names (reviewer, 29 Nov). Also add `-p InaccessiblePaths=/run/systemd/resolve
  -p InaccessiblePaths=/run/dbus`, and allow 127.0.0.1, not `localhost` (which includes 127.0.0.53).
- Network alone is not a fence: the program still has the whole home folder and sudo. The full fence is
  ~/Documents/strata-coding/fence.sh (ProtectHome=tmpfs plus bind mounts, no new privileges, no capabilities,
  ProtectSystem=strict, time and memory caps) with fence-test.py beside it: 12 checks, all OK on 29 Nov.
- The same properties on `systemd-run --user` do nothing: the router was still reached. The user manager
  cannot load the BPF filter, so use a system unit with `User=`.
- Use it for any program whose own "offline" settings are not enough (vLLM's FlashInfer check showed why:
  lessons/vllm.md). Settings are a promise; the fence is a guarantee.
- The disk guard reads `/dev/tcp/...` and `/proc/.../task/*` as paths it cannot check, and blocks them: test
  sockets with a small Python file, and list threads with `ps -L -o tid= -p PID`.

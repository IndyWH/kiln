# Network

The network on the live and installed systems.

- Wired network comes up by itself on the Gentoo LiveGUI image.
- The wired card is an Intel I226-V, driver `igc`, at 1 Gb/s. It was `eno2` on the live system. Wi-Fi and Bluetooth are an Intel AX211, not in use.
- First boot, 3 Nov 2026: on Kiln, `systemd-networkd` ran, but the log never shows `eno2` coming up, on the same port that works on the live system. `config/etc/systemd/network/20-wired.network` is in place. Cause not found yet. The live image has no `journalctl`, so check from Kiln itself.

## Keeping one program on this machine only (28 Nov 2026, CachyOS)

- `sudo systemd-run --wait --pipe -p User=indy -p IPAddressDeny=any -p IPAddressAllow=localhost CMD` runs CMD
  as indy and lets it reach 127.0.0.1 and ::1 only. Tested: the router refused (timed out), loopback reached.
- The same properties on `systemd-run --user` do nothing: the router was still reached. The user manager
  cannot load the BPF filter, so use a system unit with `User=`.
- Use it for any program whose own "offline" settings are not enough (vLLM's FlashInfer check showed why:
  lessons/vllm.md). Settings are a promise; the fence is a guarantee.
- The disk guard reads `/dev/tcp/...` and `/proc/.../task/*` as paths it cannot check, and blocks them: test
  sockets with a small Python file, and list threads with `ps -L -o tid= -p PID`.

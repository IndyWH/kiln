# WordCraft

Owner, 27 Nov 2026: WordCraft (github.com/storytold/wordcraft, a word processor in Rust, Apache-2.0/MIT),
built from source. v0.19.1, commit 5d658dc0 (the tag; the source is unsigned, only release binaries are).
Reviewer: CONCERNS, answered. Plan, patch and build in /home/indy/.cache/kiln-wordcraft (own subvolume).

## Build

- `cargo fetch --locked` with CARGO_HOME in the subvolume, then the build as a user unit with no network:
  `systemd-run --user -p Nice=19 -p CPUWeight=1 -p PrivateNetwork=yes ... taskset -c 16-31 cargo build
  --release --locked --offline -p wordcraft`, CARGO_TARGET_DIR in the subvolume, RUSTFLAGS and CFLAGS
  x86-64-v3, 12 jobs. 3 min 2 s on the 16 efficiency cores, 5.9 GB memory at most.
- Arch's rust 1.100 (it needs 1.95). The repo's own .cargo/config.toml holds only an xtask alias.

## The patch: kiln-no-update.patch, re-apply on every rebuild

- The desktop app checks for updates at start and craft-update can install a release by itself (on Linux
  through the package manager with a polkit prompt, or an AppImage in ~/Applications). The patch turns the
  check at start off and calls disable_self_update() always, which swaps in a refused update source.
- Help > Check for updates then says WordCraft "was started with another program's AppImage settings".
  That reason is wrong: it is the patch. Nothing is fetched.
- Language packs: off until the owner clicks Install once; after that the app may fetch the pack list by
  itself once per start while it has none, from github.com/storytold/craft-i18n, sha256-pinned.

## Install (user only)

- /home/indy/.local/bin/wordcraft (~/.local/bin is not on the desktop's PATH, so the menu entry uses the
  full path); /home/indy/.local/share/applications/ai.storyteller.wordcraft.desktop with text/html,
  text/markdown and text/x-tex removed, so Chrome and vim keep those; icons in ~/.local/share/icons/hicolor.
- Default for .docx, .doc, .odt and .rtf since 27 Nov (LibreOffice removed).
- No WebDAV and no ms-word: link handling (a web app's Word links): checked in the source.
- Back out: remove the three, `update-desktop-database ~/.local/share/applications`, ~/.config/wordcraft,
  and `sudo btrfs subvolume delete /home/indy/.cache/kiln-wordcraft`.

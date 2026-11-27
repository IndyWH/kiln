# LibreOffice

**Removed 27 Nov 2026 (owner: WordCraft instead).** `pacman -Rs` took LibreOffice and 48 support
libraries; hunspell-en_gb kept for WordCraft. zxing-cpp back to 3.2.0, so the hold below no longer applies.
Word, .odt and .rtf files now open in WordCraft. ~/.config/libreoffice left for the owner (it may hold a
saved WebDAV password).

Owner, 27 Nov 2026: LibreOffice for Word files, UK English. Installed from the official repos:
libreoffice-still 26.2.7 (the mature branch), libreoffice-still-en-gb,
hunspell-en_gb, hyphen-en, mythes-en. Default for .docx, .doc, .odt and .rtf (xdg-mime).

## Writer aborted at start: "Unspecified Application Error" (27 Nov 2026)

- Headless start worked; every display plugin (gtk3, qt6, kf6) and a fresh profile failed the same way.
- `gdb --args /usr/lib/libreoffice/program/soffice.bin ...` with `catch throw`: the last throw was in
  VclAbstractDialogFactory::Create, which loads libcuilo.so.
- `python3 -c "import ctypes; ctypes.CDLL('/usr/lib/libreoffice/program/libcuilo.so')"` said:
  undefined symbol ZXing::ToSVG(BitMatrix const&). zxing-cpp 3.2.0 (24 Nov) added a bool to that
  function without a new soname; Arch built libreoffice-still (11 Nov) and -fresh (16 to 18 Nov) against 3.1.1.
- Fix: `pacman -U /var/cache/pacman/pkg/zxing-cpp-3.1.1-1.1-x86_64_v3.pkg.tar.zst`. The only other user,
  gst-plugins-bad (built 18 Nov), was built against 3.1.1 too and loads with either.
- **Hold:** update with `pacman -Syu --ignore zxing-cpp` until libreoffice-still is rebuilt after
  24 Nov 2026 (`pacman -Si libreoffice-still | grep 'Build Date'`), then let zxing-cpp update and check
  `ctypes.CDLL` on libcuilo.so again.
- Also missing from the package's dependencies, installed by hand: libwpg, libmythes, coin-or-mp.
  They were not the cause, but liblnthlo, libwpftwriterlo and libsolverlo need them. Java (libjawt) stays out.
- A quick test for the whole program folder: `ldd` each lib*.so for "not found", and `ldd -r` (or
  ctypes) on libcuilo.so for undefined symbols.

## Word documents from a web app ("WebDocs") over WebDAV (27 Nov 2026): no supported Linux route

- Chrome hands the app's `ms-word:ofe|u|https://webdav...` link to LibreOffice (it reads such links since
  2016), but the WebDAV login box comes back even with the right password.
- The app's own help says its WebDAV editing is for Microsoft Office only and is being retired; its
  replacement is a Windows and Mac helper app.
- LibreOffice's WebDAV (libcurl) does Basic, Digest, NTLM; it refuses Microsoft's forms sign-in (MS-OFBA,
  bug 136560 open) and has no OAuth; on a repeated 401 it asks again, up to 10 times.
- The helper app is a .NET WPF program with a local web server inside: Windows only, not for Wine.
- So: these documents stay on Windows or Mac with Word. Never debug this with real work documents.

- Removing LibreOffice also removed hunspell, the spelling engine, and left hunspell-en_gb with nothing to read it: enchant (GNOME Text Editor) had no working back end. 27 Nov: hunspell reinstalled and marked explicit; ~/.config/enchant/enchant.ordering prefers hunspell for en_GB.

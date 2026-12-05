# FT Desk: handoff notes for Claude Code

Owner: Anisur Rahaman. FT Desk is his own Linux desktop distribution:
**Debian 13 "trixie" (pinned), amd64, XFCE, built with Debian live-build**,
producing a hybrid live ISO for BIOS and UEFI.

## How builds run

- The ISO is built by **GitHub Actions**: `.github/workflows/build-iso.yml`,
  started manually (workflow_dispatch) or by pushing a `v*` tag.
  It runs `sudo ./build.sh --container` (live-build inside `debian:trixie`),
  then `./test-boot.sh` (QEMU with KVM, BIOS + UEFI/OVMF), prints the SHA-256,
  boot-test markers and base64 screenshots in the "Report" step, uploads an
  artifact and attaches the ISO to a **draft** release `v0.1.0`.
- Trigger: `gh workflow run build-iso.yml -R 2022128amaan-compute/FT-Desk --ref main`
- A run takes about 15-20 minutes.
- Local build on a Debian 13 host: `sudo ./build.sh`; boot test: `./test-boot.sh`.

## Verified so far (run 47498959687, commit c29ac40)

- ISO built: `ft-desk-0.1.0-amd64.iso`, 868,220,928 bytes,
  sha256 `1dab7354e6bebd3e69644804fded7e3e30298d9d4138658f5c6d0436f7fe5894`
  (that ISO has no wallpaper fix, Wine or FramTab yet).
- Boot menu shows "FT Desk Live" / "FT Desk Live (fail-safe mode)", 5 s auto-boot.
- BIOS: XFCE desktop in 27 s; UEFI: 24 s (KVM). Network route, DNS and
  deb.debian.org reachable from the live session.
- **Bug seen:** desktop showed the stock XFCE wallpaper, not the FT Desk one.

## Changes made after that run (not yet verified by a build)

1. **Wallpaper fix** (commit cffea2b; run 47499931176 was still in progress at
   handoff, so check its Report step for `FT-DESK-WALLPAPER` and the
   `*-desktop.png` screenshots):
   - `0100-ft-desk-branding.hook.chroot` diverts xfdesktop's built-in default
     backdrop(s) and replaces them with the FT Desk image.
   - `/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-desktop.xml` sets
     `last-image` for common monitor names.
   - `ft-desk-session-setup` logs `FT-DESK-WALLPAPER monitors=[...] props=[...]`.
2. **Windows .exe support** (commit 7e4e629): `0200-ft-desk-wine.hook.chroot`
   adds the i386 architecture and installs wine, wine64, wine32:i386,
   winetricks and related packages. `.exe`/`.msi` open with Wine on double-click
   (`ft-desk-wine-run.desktop` + `/etc/xdg/mimeapps.list`). There's a
   "Windows Apps Settings (Wine)" menu entry. The session logs `FT-DESK-WINE version=...`.
3. **FramTab desktop app** (this commit, **untested**):
   `live-build/config/includes.chroot/usr/lib/framtab/framtab.py`, a Python 3 +
   GTK 3 IPTV player styled after Anisur's FramTab Android app. It has an
   Xtream Codes login (player_api.php: live and movies), M3U link or file
   loading, categories with search, playback in mpv, recording with ffmpeg to
   `~/Videos/FramTab`, "My Recordings", and a saved last login
   (`~/.config/framtab/config.json`, mode 600). The launcher is `/usr/bin/framtab`,
   the menu entry `framtab.desktop` (also copied to `/etc/skel/Desktop`), and the
   icons are in `usr/share/icons/hicolor/*/apps/framtab.png`. The logo and icon
   were cropped from Anisur's FramTab screenshot. Packages were added to the
   package list: python3-gi, gir1.2-gtk-3.0, mpv, ffmpeg, xdg-utils.

## FramTab brand palette (from the app screenshot)

| Use | Colour |
|---|---|
| Background gradient | `#05090C` → `#080F17` |
| Cards / panels | `#101519` (hover `#141A1F`, border `#161C21`) |
| Accent green (buttons, icon tiles, selection) | `#19C95A` |
| Logo green | `#00C43B` |
| Primary text | `#FFFFFF` |
| Secondary text | `#91969A` |
| Text on green | `#04120A` |

## Next steps (requested by Anisur)

1. **Test the FramTab app** before building: run it under Xvfb, then check the
   M3U parser with a sample playlist and the Xtream flow against a small mock
   `player_api.php` server. Fix any GTK or runtime errors.
2. **Make the whole desktop UI use the FramTab colours** (not done yet):
   - A GTK 3 theme `/usr/share/themes/FramTab` (dark base, e.g. importing
     Adwaita-dark, with `#19C95A` selection and accents and `#080F17`/`#101519`
     backgrounds). Set it as the default via `Net/ThemeName` in xsettings
     (edit the xfce4-settings default xsettings.xml in a chroot hook, rather
     than replacing the file).
   - A dark xfwm4 window theme, a dark panel, a dark icon theme
     (e.g. Papirus-Dark), and a dark LightDM greeter with green accents.
   - A new FT Desk wallpaper in the FramTab palette (dark navy with green),
     regenerated with `branding/make-wallpaper.sh`.
   - Optionally, GRUB/ISOLINUX menu colours to match.
3. Put a FramTab shortcut on the desktop and the panel or dock.
4. Commit, run the workflow, then check the Report step (BIOS + UEFI PASS,
   `FT-DESK-WINE`, wallpaper and theme in the screenshots) and the draft release.

## Notes

- The cloud VM this was created on can't reach deb.debian.org, so all ISO builds
  go through GitHub Actions.
- `test-boot.sh` passes a mode when the serial console shows
  `FT-DESK-DESKTOP-READY` (logged by `/usr/local/bin/ft-desk-session-setup`
  via journald forwarding to ttyS0).
- The empty private repo `2022128amaan-compute/fram` was meant for FramTab
  but holds no code yet.

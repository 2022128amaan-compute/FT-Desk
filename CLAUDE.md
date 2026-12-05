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

## FramTab tests (done, 2026-12-05: 32/32 pass)

`sh tests/framtab/run.sh [shots-dir]` on any Linux box with `xvfb python3-gi
gir1.2-gtk-3.0 imagemagick` (optionally mpv, ffmpeg). It starts
`tests/framtab/mock_xtream.py` (login `demo` / `p@ss word`) and drives the UI
headless: M3U link/file/404, Xtream bad and good login, URL quoting, live/movies,
group filter, search, record start/failure recovery, resume card, recordings,
config mode 600. Screenshots go to `test/framtab-shots/`. Under WSL the script
unsets `WAYLAND_DISPLAY` and forces `GDK_BACKEND=x11` (otherwise GTK opens on WSLg).
Bugs fixed by the tests: M3U titles containing commas were cut ("Sport Arena, Live"
became "Live"), a UTF-8 BOM broke the first line, and non-URL text lines were
taken as streams.

## FramTab desktop theme (built, waiting for a CI build to confirm)

- GTK 3: `/usr/share/themes/FramTab/gtk-3.0/gtk.css` imports a base and then
  `framtab.css` (the FramTab rules, including `:backdrop` states, XFCE panel,
  whisker menu, desktop icons, notifyd and the LightDM greeter). At build time
  `0150-ft-desk-theme.hook.chroot` runs `/usr/lib/ft-desk/framtab-gtk-recolor.py`,
  which recolours GTK's own Adwaita-dark CSS (blue becomes green, dark grey becomes navy) into
  `adwaita-framtab.css` and switches the import to it. If that fails, the theme
  falls back to the plain Adwaita-dark import. GTK 4: `gtk-4.0/gtk.css`.
- xfwm4: `themes/FramTab/xfwm4/` with antialiased XPMs from
  `branding/make-xfwm4-theme.py` (dark title bar, green 2 px top line on the
  active window, green/red hover circles). It's selected by `/etc/xdg/.../xfwm4.xml`,
  and the hook also edits `/usr/share/xfwm4/defaults`.
- The hook edits xsettings.xml in place (ThemeName=FramTab, IconThemeName=Papirus-Dark)
  and writes `/etc/gtk-{3,4}.0/settings.ini`. It points Papirus folders at the green
  set, sets the panel dark-mode, adds a **FramTab launcher to the top panel (after
  the apps menu) and the dock** (via python on `/etc/xdg/xfce4/panel/default.xml`),
  and adds LightDM greeter theme/icons and xfce4-terminal colours.
- Wallpaper: regenerated with `branding/make-wallpaper.sh` (navy + green glows).
- Boot menus: the 9000 hook appends ISOLINUX `menu color` lines and GRUB colours.
- The session script trusts `~/Desktop/*.desktop` (so XFCE doesn't ask "untrusted launcher")
  and logs `FT-DESK-THEME gtk=... base=recoloured icons=... wm=... panel_framtab=N desktop_framtab=yes`.
- Boot test: QEMU gets `-fw_cfg name=opt/ft-desk/selftest,string=1`. The session
  then opens Thunar + FramTab after the plain desktop screenshot and logs
  `FT-DESK-SELFTEST-APPS`, and test-boot.sh saves `<mode>-apps.png` (also shown in the Report).

## Next steps

1. Run the workflow and check the Report: BIOS + UEFI PASS, `FT-DESK-WINE`,
   `FT-DESK-THEME ... base=recoloured ... panel_framtab=2 desktop_framtab=yes`,
   and the screenshots (`*-desktop.png` wallpaper/panel, `*-apps.png` themed windows,
   `*-bootmenu*.png` colours). Then check the draft release.
2. If a hook fails, read `logs/` in the artifact; the hooks print `ft-desk:` lines.

## Notes

- The cloud VM this was created on can't reach deb.debian.org, so all ISO builds
  go through GitHub Actions.
- `test-boot.sh` passes a mode when the serial console shows
  `FT-DESK-DESKTOP-READY` (logged by `/usr/local/bin/ft-desk-session-setup`
  via journald forwarding to ttyS0).
- The empty private repo `2022128amaan-compute/fram` was meant for FramTab
  but holds no code yet.

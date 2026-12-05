# FT Desk 0.1.0

A Debian-based live desktop: Debian 13 "trixie" (pinned), amd64, XFCE,
built with Debian live-build. The output is a hybrid ISO that boots on
BIOS and UEFI systems.

## Rebuild the ISO

On a Debian 13 (trixie) amd64 machine or VM with root, about 15 GB free and
network access to deb.debian.org:

```sh
cd ~/ft-desk && sudo ./build.sh
```

On any other Linux host that has Docker or Podman:

```sh
cd ~/ft-desk && sudo ./build.sh --container
```

Output:

- `dist/ft-desk-0.1.0-amd64.iso`
- `dist/ft-desk-0.1.0-amd64.iso.sha256` (check with `cd dist && sha256sum -c ft-desk-0.1.0-amd64.iso.sha256`)
- `logs/build-<timestamp>.log` (`logs/build-latest.log` points to the newest log)

A failed `lb build` is retried twice, reusing the package cache
(`BUILD_RETRIES=n` changes this). To use another Debian mirror, set
`FT_MIRROR=http://<mirror>/debian/`.

## Boot test

```sh
sudo apt install qemu-system-x86 ovmf socat imagemagick
./test-boot.sh            # BIOS, then UEFI (OVMF)
```

The script uses KVM when `/dev/kvm` exists. Otherwise it uses software
emulation, which can take up to 30 minutes per mode. A mode passes when the
XFCE session logs `FT-DESK-DESKTOP-READY` to the serial console. Results,
serial logs and screenshots (`*-bootmenu.png`, `*-desktop.png`) are written
to `test/`.

## What's inside

| Path | Purpose |
|---|---|
| `live-build/auto/config` | `lb config`: trixie, amd64, iso-hybrid, syslinux (BIOS) + grub-efi (UEFI), boot parameters |
| `live-build/config/package-lists/ft-desk.list.chroot` | Packages: XFCE, LightDM, Firefox ESR, Thunar, xfce4-terminal, Mousepad, NetworkManager |
| `live-build/config/hooks/normal/0100-ft-desk-branding.hook.chroot` | Sets the default wallpaper, LightDM background, `/etc/ft-desk-release` |
| `live-build/config/hooks/normal/9000-ft-desk-bootmenu.hook.binary` | Renames boot entries to **FT Desk Live** and sets a 5-second auto-boot |
| `live-build/config/includes.chroot/` | Wallpaper, XFCE autostart script that applies the wallpaper and reports readiness and network status |
| `live-build/config/hooks/normal/0200-ft-desk-wine.hook.chroot` | Wine (64 + 32-bit) and winetricks, so Windows `.exe`/`.msi` files open with a double-click |
| `branding/` | Wallpaper and the script that generates it |
| `build.sh`, `test-boot.sh` | Build and QEMU boot test |

Live session user: `ftdesk` (automatic login, passwordless sudo). Hostname:
`ft-desk`. APT sources point to the official Debian trixie repositories
(main, updates, security).

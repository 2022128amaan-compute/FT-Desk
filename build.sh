#!/usr/bin/env bash
# FT Desk build script
#
#   sudo ./build.sh               build on a Debian 13 (trixie) host
#   sudo ./build.sh --container   build inside a debian:trixie container
#                                 (for non-Debian hosts, needs docker or podman)
#
# Output: dist/ft-desk-0.1.0-amd64.iso and dist/ft-desk-0.1.0-amd64.iso.sha256
# Logs:   logs/build-<timestamp>.log
set -euo pipefail

NAME="ft-desk"
VERSION="0.1.0"
ARCH="amd64"
SUITE="trixie"
ROOT="$(cd "$(dirname "$0")" && pwd)"
WORK="$ROOT/build"
DIST="$ROOT/dist"
LOGS="$ROOT/logs"
ISO_NAME="$NAME-$VERSION-$ARCH.iso"
RETRIES="${BUILD_RETRIES:-2}"
MIRROR="${FT_MIRROR:-http://deb.debian.org/debian/}"

mkdir -p "$DIST" "$LOGS"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$LOGS/build-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
ln -sfn "$(basename "$LOG")" "$LOGS/build-latest.log"

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- container mode
if [[ "${1:-}" == "--container" ]]; then
	ENGINE="$(command -v docker || command -v podman || true)"
	[[ -n "$ENGINE" ]] || die "--container needs docker or podman"
	say "Building inside debian:$SUITE with $ENGINE"
	exec "$ENGINE" run --rm --privileged \
		-e BUILD_RETRIES -e FT_MIRROR -e FT_SECURITY_MIRROR \
		-v "$ROOT":/ft-desk -w /ft-desk "debian:$SUITE" \
		bash -c 'apt-get update && apt-get install -y ca-certificates curl && ./build.sh'
fi

say "FT Desk $VERSION build started $(date -Is)"
[[ $EUID -eq 0 ]] || die "run as root (live-build needs root for chroot/mount): sudo $0"

# ---------------------------------------------------------------- host checks
. /etc/os-release
echo "Host: $PRETTY_NAME ($(uname -m)), kernel $(uname -r)"
echo "Free space in $ROOT: $(df -h --output=avail "$ROOT" | tail -1 | tr -d ' ')"
avail_kb=$(df --output=avail "$ROOT" | tail -1)
(( avail_kb > 15*1024*1024 )) || die "need at least 15 GB free in $ROOT"
[[ "$(dpkg --print-architecture)" == "amd64" ]] || die "build host must be amd64"

problems=()
say "Checking Debian mirror: $MIRROR"
if curl -fsS -m 30 -o /dev/null "${MIRROR%/}/dists/$SUITE/Release"; then
	echo "mirror OK"
else
	problems+=("cannot reach ${MIRROR%/}/dists/$SUITE/Release - the build downloads every package from a Debian mirror (set FT_MIRROR to use another)")
fi
if [[ "${ID:-}" != "debian" ]]; then
	problems+=("host is $PRETTY_NAME, not Debian. Build on Debian 13 (trixie) or run: sudo $0 --container (Ubuntu's live-build is an old fork that cannot build trixie)")
fi
if (( ${#problems[@]} )); then
	printf '\nPREFLIGHT FAILED:\n'; printf '  - %s\n' "${problems[@]}"
	exit 1
fi

# ---------------------------------------------------------------- dependencies
say "Installing build dependencies"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
	live-build debootstrap xorriso squashfs-tools mtools dosfstools \
	isolinux syslinux-common syslinux-utils grub-pc-bin grub-efi-amd64-bin \
	grub-efi-amd64-signed shim-signed cpio rsync curl ca-certificates
echo "live-build version: $(dpkg-query -W -f='${Version}' live-build)"

# ---------------------------------------------------------------- build
say "Preparing work tree $WORK"
mkdir -p "$WORK"
rsync -a --delete \
	--exclude cache/ --exclude chroot/ --exclude binary/ --exclude .build/ \
	--exclude '*.iso' --exclude '*.contents' --exclude '*.files' --exclude '*.packages' \
	"$ROOT/live-build/" "$WORK/"
chmod +x "$WORK"/auto/* "$WORK"/config/hooks/normal/*.hook.* \
	"$WORK"/config/includes.chroot/usr/local/bin/*

cd "$WORK"
attempt=1
while :; do
	say "lb build, attempt $attempt of $((RETRIES + 1))"
	lb clean                       # keeps cache/ so retries do not re-download
	lb config
	if lb build; then break; fi
	(( attempt > RETRIES )) && die "lb build failed after $attempt attempts - see $LOG"
	attempt=$((attempt + 1))
	sleep 10
done

OUT="$(ls -1 "$WORK"/*.hybrid.iso "$WORK"/*.iso 2>/dev/null | head -1 || true)"
[[ -n "$OUT" && -s "$OUT" ]] || die "lb build finished but produced no ISO - see $LOG"

# ---------------------------------------------------------------- release files
say "Writing release files"
mv -f "$OUT" "$DIST/$ISO_NAME"
cd "$DIST"
sha256sum "$ISO_NAME" > "$ISO_NAME.sha256"
sha256sum -c "$ISO_NAME.sha256"
ls -lh "$DIST"
say "Build finished $(date -Is): $DIST/$ISO_NAME"

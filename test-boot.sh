#!/usr/bin/env bash
# Boot-test the FT Desk ISO headless in QEMU, once with BIOS (SeaBIOS) and
# once with UEFI (OVMF). Uses KVM when available, otherwise TCG software
# emulation (much slower - allow up to ~30 minutes per mode).
#
#   ./test-boot.sh                 test both modes
#   ./test-boot.sh bios|uefi       test one mode
#   TIMEOUT=2400 ./test-boot.sh    override the per-mode timeout (seconds)
#
# Pass = the XFCE session's autostart reports FT-DESK-DESKTOP-READY on the
# serial console. Screenshots of the boot menu and desktop go in test/.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
ISO="${ISO:-$ROOT/dist/ft-desk-0.1.0-amd64.iso}"
OUTDIR="$ROOT/test"
if (( $# > 0 )); then MODES=("$@"); else MODES=(bios uefi); fi
mkdir -p "$OUTDIR"
[[ -s "$ISO" ]] || { echo "ISO not found: $ISO" >&2; exit 2; }

for t in qemu-system-x86_64 socat convert; do
	command -v "$t" >/dev/null || { echo "missing $t (apt install qemu-system-x86 ovmf socat imagemagick)" >&2; exit 2; }
done

if [[ -r /dev/kvm && -w /dev/kvm ]]; then ACCEL=kvm; CPU=host; DEF_TIMEOUT=600
else ACCEL=tcg; CPU=max; DEF_TIMEOUT=1800; fi
TIMEOUT="${TIMEOUT:-$DEF_TIMEOUT}"
SMP=$(( $(nproc) > 4 ? 4 : $(nproc) ))

find_ovmf() {
	for c in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/ovmf/OVMF.fd; do
		[[ -f $c ]] && { echo "$c"; return; }; done
}

shot() { # $1 = socket, $2 = png path
	local ppm="${2%.png}.ppm"
	echo "screendump $ppm" | socat - "UNIX-CONNECT:$1" >/dev/null 2>&1 || return 1
	sleep 1; [[ -s $ppm ]] && convert "$ppm" "$2" && rm -f "$ppm"
}

RESULTS="$OUTDIR/results.txt"
echo "FT Desk boot test $(date -Is)  iso=$(basename "$ISO")  accel=$ACCEL  timeout=${TIMEOUT}s" > "$RESULTS"
overall=0

for MODE in "${MODES[@]}"; do
	SER="$OUTDIR/$MODE-serial.log"; SOCK="$OUTDIR/$MODE-monitor.sock"
	rm -f "$SER" "$SOCK" "$OUTDIR/$MODE"-*.png
	FW=(); MACHINE=pc
	if [[ $MODE == uefi ]]; then
		CODE="$(find_ovmf)"; [[ -n $CODE ]] || { echo "OVMF not found (apt install ovmf)"; exit 2; }
		VARS_SRC="${CODE/CODE/VARS}"; cp "$VARS_SRC" "$OUTDIR/uefi-vars.fd"
		FW=(-drive "if=pflash,format=raw,readonly=on,file=$CODE"
		    -drive "if=pflash,format=raw,file=$OUTDIR/uefi-vars.fd")
		MACHINE=q35
	fi

	echo "==> [$MODE] booting ($ACCEL, ${SMP} vCPU, 4 GB RAM)"
	qemu-system-x86_64 -machine "$MACHINE,accel=$ACCEL" -cpu "$CPU" -smp "$SMP" -m 4096 \
		"${FW[@]}" -cdrom "$ISO" -boot d -vga std \
		-nic user,model=virtio-net-pci \
		-fw_cfg name=opt/ft-desk/selftest,string=1 \
		-serial "file:$SER" -monitor "unix:$SOCK,server,nowait" \
		-display none -no-reboot &
	QPID=$!
	start=$(date +%s); status=TIMEOUT; menu_done=0

	while kill -0 $QPID 2>/dev/null; do
		el=$(( $(date +%s) - start ))
		if (( menu_done == 0 && el >= 3 )); then shot "$SOCK" "$OUTDIR/$MODE-bootmenu.png"; menu_done=1; fi
		if (( menu_done == 1 && el >= 8 )); then shot "$SOCK" "$OUTDIR/$MODE-bootmenu2.png"; menu_done=2; fi
		if grep -qa 'FT-DESK-DESKTOP-READY' "$SER" 2>/dev/null; then status=PASS; break; fi
		if grep -qaE 'Kernel panic|Unable to find a medium containing a live file system' "$SER" 2>/dev/null; then status=FAIL; break; fi
		(( el >= TIMEOUT )) && break
		(( el % 60 == 0 && el > 0 )) && shot "$SOCK" "$OUTDIR/$MODE-progress.png"
		sleep 1
	done
	el=$(( $(date +%s) - start ))
	kill -0 $QPID 2>/dev/null || [[ $status == PASS ]] || status=FAIL
	[[ $status == PASS ]] && sleep 20      # let the wallpaper settle
	shot "$SOCK" "$OUTDIR/$MODE-desktop.png" || true
	if [[ $status == PASS ]]; then
		# The session opens FramTab + Thunar for the self-test (see ft-desk-session-setup)
		for _ in $(seq 1 90); do
			grep -qa 'FT-DESK-SELFTEST-APPS' "$SER" 2>/dev/null && break
			sleep 1
		done
		sleep 4
		shot "$SOCK" "$OUTDIR/$MODE-apps.png" || true
	fi
	echo "quit" | socat - "UNIX-CONNECT:$SOCK" >/dev/null 2>&1; sleep 2; kill $QPID 2>/dev/null; wait $QPID 2>/dev/null

	net="$(tr -d '\r' < "$SER" | grep -aoE 'FT-DESK-NET.*' | tail -1)"
	line="[$MODE] $status after ${el}s  ${net:-FT-DESK-NET (no report)}"
	echo "$line" | tee -a "$RESULTS"
	[[ $status == PASS ]] || overall=1
done

echo "Screenshots and serial logs: $OUTDIR"
exit $overall

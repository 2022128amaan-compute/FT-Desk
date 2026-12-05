#!/bin/sh
# Runs the FramTab tests headless (needs xvfb, python3-gi, gir1.2-gtk-3.0, imagemagick).
#   sh tests/framtab/run.sh [shots-dir]
cd "$(dirname "$0")/../.." || exit 1
python3 tests/framtab/mock_xtream.py 8765 2>/tmp/framtab-mock.log &
MOCK=$!
trap 'kill $MOCK 2>/dev/null' EXIT INT TERM
sleep 1
# Keep GTK and mpv on the virtual X server (WSLg/desktop sessions export Wayland).
unset WAYLAND_DISPLAY
export GDK_BACKEND=x11
xvfb-run -a -s "-screen 0 1280x800x24" python3 tests/framtab/test_framtab.py "${1:-test/framtab-shots}"

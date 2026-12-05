#!/bin/sh
# Regenerates the FT Desk wallpaper in the FramTab palette
# (deep navy #05090C -> #080F17, accent green #19C95A / logo green #00C43B).
# Requires ImageMagick 6 ("convert") or 7 ("magick").
#   sh branding/make-wallpaper.sh [out.png]
set -e
OUT="${1:-ft-desk-wallpaper.png}"
IM=convert; command -v convert >/dev/null 2>&1 || IM="magick"
FONT=$(fc-match -f '%{file}' 'DejaVu Sans:bold' 2>/dev/null || echo DejaVu-Sans-Bold)
FONT2=$(fc-match -f '%{file}' 'DejaVu Sans' 2>/dev/null || echo DejaVu-Sans)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

# 1. Base: diagonal deep-navy gradient
$IM -size 1080x1920 gradient:'#04080B'-'#0A1420' -rotate -90 "$TMP/base.png"

# 2. Soft green glows (bottom-left large, top-right small)
$IM -size 1400x1400 radial-gradient:'rgba(25,201,90,0.30)'-'rgba(25,201,90,0)' "$TMP/glow1.png"
$IM -size 900x900 radial-gradient:'rgba(0,196,59,0.22)'-'rgba(0,196,59,0)' "$TMP/glow2.png"

# 3. Line work: concentric arcs + a faint grid of dots
$IM -size 1920x1080 xc:none -fill none \
  -stroke '#19C95A55' -strokewidth 3 -draw "circle 1660,180 1660,440" \
  -stroke '#19C95A2A' -strokewidth 2 -draw "circle 1660,180 1660,560" \
  -stroke '#19C95A16' -strokewidth 2 -draw "circle 1660,180 1660,700" \
  -stroke '#19C95A22' -strokewidth 2 -draw "circle 260,1010 260,1330" \
  -stroke '#19C95A12' -strokewidth 2 -draw "circle 260,1010 260,1480" \
  "$TMP/lines.png"
$IM -size 48x48 xc:none -fill '#FFFFFF0C' -draw "circle 24,24 25.4,24" -write mpr:dot +delete \
  -size 1920x1080 tile:mpr:dot "$TMP/dots.png"

# 4. Wordmark
$IM -size 1920x1080 xc:none -gravity center \
  -font "$FONT" -fill '#FFFFFF' -pointsize 140 -annotate +0-60 'FT Desk' \
  "$TMP/text.png"
$IM "$TMP/text.png" -gravity center \
  -fill '#19C95A' -stroke none -draw "roundrectangle 890,558 1030,566 4,4" \
  -font "$FONT2" -fill '#91969A' -pointsize 32 -annotate +0+80 'Debian 13 trixie   •   XFCE   •   FramTab inside' \
  -fill '#5E656B' -pointsize 22 -annotate +0+135 'v0.1.0' \
  "$TMP/text.png"

$IM "$TMP/base.png" "$TMP/dots.png" -compose over -composite \
  "$TMP/glow1.png" -geometry -440+310 -compose over -composite \
  "$TMP/glow2.png" -geometry +1210-270 -compose over -composite \
  "$TMP/lines.png" -geometry +0+0 -compose over -composite \
  "$TMP/text.png" -compose over -composite \
  -depth 8 -strip "$OUT"
echo "wrote $OUT"

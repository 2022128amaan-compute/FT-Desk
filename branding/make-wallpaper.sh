#!/bin/sh
# Regenerates the FT Desk wallpaper (requires ImageMagick 6 "convert").
set -e
OUT="${1:-ft-desk-wallpaper.png}"
FONT=$(fc-match -f '%{file}' 'DejaVu Sans:bold' 2>/dev/null || echo DejaVu-Sans-Bold)
convert -size 1920x1080 gradient:'#0b1d3a'-'#0f6e7a' \
  \( -size 1920x1080 radial-gradient:'#ffffff30'-'#00000000' \) -compose over -composite \
  -fill '#ffffff14' -stroke none \
  -draw "circle 1640,170 1640,470" -draw "circle 300,900 300,1180" \
  -fill none -stroke '#5fe0d055' -strokewidth 3 -draw "circle 1640,170 1640,420" \
  -stroke none -font "$FONT" -fill '#ffffff' -pointsize 132 -gravity center -annotate +0-40 'FT Desk' \
  -fill '#9fe8df' -pointsize 34 -annotate +0+70 'Debian 13 trixie  •  XFCE  •  v0.1.0' \
  -depth 8 "$OUT"

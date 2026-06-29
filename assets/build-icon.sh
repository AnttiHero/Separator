#!/bin/bash
# Regenerate AppIcon.icns from icon.svg.
# Requires: rsvg-convert (brew install librsvg), plus macOS sips + iconutil.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"

rsvg-convert -w 1024 -h 1024 "$HERE/icon.svg" -o "$HERE/icon_1024.png"
SET="$HERE/AppIcon.iconset"; rm -rf "$SET"; mkdir -p "$SET"
for s in 16 32 128 256 512; do
  sips -z "$s" "$s" "$HERE/icon_1024.png" --out "$SET/icon_${s}x${s}.png" >/dev/null
  d=$((s*2)); sips -z "$d" "$d" "$HERE/icon_1024.png" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$SET" -o "$HERE/AppIcon.icns"
rm -rf "$SET" "$HERE/icon_1024.png"
echo "Wrote $HERE/AppIcon.icns"

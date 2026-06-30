#!/bin/bash
# Assemble "SP-1 Stem Foundry.app" from the source in this repo.
# Usage: ./build.sh [output-path]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${1:-$HERE/SP-1 Stem Foundry.app}"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/ui"

cp "$HERE/app/Info.plist"                 "$APP/Contents/Info.plist"
cp "$HERE/app/launcher.sh"                "$APP/Contents/MacOS/stem-foundry"
chmod +x "$APP/Contents/MacOS/stem-foundry"
cp "$HERE/app/Resources/app.py"           "$APP/Contents/Resources/"
cp "$HERE/app/Resources/engine.py"        "$APP/Contents/Resources/"
cp "$HERE/app/Resources/_selfcheck.py"    "$APP/Contents/Resources/"
cp "$HERE/app/Resources/requirements.txt" "$APP/Contents/Resources/"
cp "$HERE/app/Resources/ui/index.html"    "$APP/Contents/Resources/ui/"
cp "$HERE/assets/AppIcon.icns"            "$APP/Contents/Resources/AppIcon.icns"
# Pinned lockfile is optional; copy it when present so installs are reproducible.
[ -f "$HERE/app/Resources/requirements.lock.txt" ] && \
  cp "$HERE/app/Resources/requirements.lock.txt" "$APP/Contents/Resources/"

# Register so Finder picks up the icon.
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true

echo "Built: $APP"
echo "Double-click it, or run: open \"$APP\""

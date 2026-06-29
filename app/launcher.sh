#!/bin/bash
# SP-1 Stem Foundry launcher.
# First launch bootstraps a private Python venv (downloads the audio
# engine, ~2 GB), then starts the app. Later launches just start it.

set -o pipefail

RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
SUPPORT="$HOME/Library/Application Support/SP-1 Stem Foundry"
VENV="$SUPPORT/venv"
PY="$VENV/bin/python"
LOG="$SUPPORT/setup.log"
STAMP="$VENV/.ready"

mkdir -p "$SUPPORT"

dialog() { # message  [buttons...]
  /usr/bin/osascript -e "display dialog \"$1\" buttons {\"OK\"} default button 1 with title \"SP-1 Stem Foundry\" with icon note" >/dev/null 2>&1
}

find_python() {
  for c in python3.12 python3.11 python3.10 python3; do
    p="$(command -v "$c" 2>/dev/null)" || continue
    "$p" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3,10) else 1)' 2>/dev/null \
      && { echo "$p"; return 0; }
  done
  return 1
}

if [ ! -f "$STAMP" ]; then
  SYS_PY="$(find_python)"
  if [ -z "$SYS_PY" ]; then
    dialog "Python 3.10 or newer is required and was not found. Install it from python.org, then open SP-1 Stem Foundry again."
    open "https://www.python.org/downloads/macos/"
    exit 1
  fi

  dialog "First launch setup. The audio engine (Demucs + PyTorch, about 2 GB) will now download and install. This can take 5–15 minutes depending on your connection. The app window will open automatically when it is ready."

  {
    echo "=== setup $(date) ==="
    "$SYS_PY" -m venv "$VENV" || exit 1
    "$PY" -m pip install --upgrade pip
    "$PY" -m pip install -r "$RES/requirements.txt"
  } >"$LOG" 2>&1

  if [ ! -x "$PY" ] || ! "$PY" -c 'import webview, demucs, librosa, imageio_ffmpeg' >>"$LOG" 2>&1; then
    dialog "Setup failed while installing the audio engine. See the log at: $LOG"
    open "$LOG"
    exit 1
  fi

  # Make a static ffmpeg available on PATH (no Homebrew needed).
  FF="$("$PY" -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())' 2>/dev/null)"
  [ -n "$FF" ] && ln -sf "$FF" "$VENV/bin/ffmpeg"

  touch "$STAMP"
fi

exec "$PY" "$RES/app.py"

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

dialog() { # message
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

setup_fail() { # message
  dialog "Setup failed: $1. See the log: $LOG"
  open "$LOG" 2>/dev/null
  rm -rf "$VENV"   # clear the half-built env so the next launch starts clean
  exit 1
}

if [ ! -f "$STAMP" ]; then
  SYS_PY="$(find_python)"
  if [ -z "$SYS_PY" ]; then
    dialog "Python 3.10 or newer is required and was not found. Install it (e.g. 'brew install python@3.12'), then open SP-1 Stem Foundry again."
    open "https://www.python.org/downloads/macos/"
    exit 1
  fi

  dialog "First launch setup. The audio engine (Demucs + PyTorch, about 2 GB) will now download and install. This can take 5–15 minutes depending on your connection. The app window will open automatically when it is ready."

  # Prefer a pinned lockfile for reproducible installs; fall back to the loose list.
  REQ="$RES/requirements.txt"
  [ -f "$RES/requirements.lock.txt" ] && REQ="$RES/requirements.lock.txt"

  echo "=== setup $(date) ===" >"$LOG"
  echo "=== python: $SYS_PY  requirements: $REQ ===" >>"$LOG"
  "$SYS_PY" -m venv "$VENV"          >>"$LOG" 2>&1 || setup_fail "could not create the Python environment"
  "$PY" -m pip install --upgrade pip >>"$LOG" 2>&1 || setup_fail "could not upgrade pip"
  "$PY" -m pip install -r "$REQ"     >>"$LOG" 2>&1 || setup_fail "the dependency install did not complete"

  # Make a static ffmpeg available on PATH for our own merge calls (best effort).
  # Note: this is the merge step only — torchcodec/torchaudio (used by Demucs to
  # write stems) needs the system FFmpeg *libraries*, checked by the self-check below.
  FF="$("$PY" -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())' 2>/dev/null)"
  [ -n "$FF" ] && ln -sf "$FF" "$VENV/bin/ffmpeg"

  # Real self-check: imports + an actual torchaudio.save round-trip, which
  # exercises torchcodec and dlopens the system FFmpeg libs. This fails loudly
  # now instead of after a 2 GB download on the user's first song.
  "$PY" "$RES/_selfcheck.py"         >>"$LOG" 2>&1 || setup_fail "the audio engine failed its self-check (is FFmpeg installed? 'brew install ffmpeg')"

  touch "$STAMP"
fi

exec "$PY" "$RES/app.py"

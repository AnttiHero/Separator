"""SP-1 Stem Foundry — pywebview shell.

Hosts the Teenage Engineering-style UI in a native macOS window and
bridges drag-and-drop / file-picker events to the audio engine.
"""

import base64
import json
import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path

import webview

import engine

BASE = Path(__file__).resolve().parent

# Put the venv's bin dir (which holds our ffmpeg symlink) on PATH so demucs
# and any subprocess can find ffmpeg.
os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")

ROOT = Path.home() / "Music" / "SP-1 Stem Foundry"
INPUT = ROOT / "Input"
READY = ROOT / "Ready"
WORK = ROOT / ".work"
for d in (INPUT, READY, WORK):
    d.mkdir(parents=True, exist_ok=True)

AUDIO_TYPES = ("Audio files (*.mp3;*.wav;*.flac;*.m4a;*.aif;*.aiff;*.ogg)", "All files (*.*)")

# Demucs loads a full PyTorch model per run; running several at once thrashes
# memory and the GPU. Serialize the heavy work — extra jobs wait their turn
# (and show as "queued" in the UI).
_ENGINE_SLOTS = threading.BoundedSemaphore(1)


class Api:
    def __init__(self):
        self.window = None
        self.model = "htdemucs"
        self._counter = 0
        self._lock = threading.Lock()

    def set_model(self, model):
        self.model = model if model in ("htdemucs", "htdemucs_ft") else "htdemucs"
        return self.model

    def pick_files(self):
        result = self.window.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=True, file_types=AUDIO_TYPES
        )
        for p in result or []:
            # Picked files are the user's originals — never delete them.
            self._start(Path(p), staged=False)
        return [Path(p).name for p in (result or [])]

    def ingest(self, name, data_url):
        """Receive a dropped file's bytes (data URL) and stage it. Path(name).name
        strips any directory component, so a crafted name can't escape INPUT."""
        raw = base64.b64decode(data_url.split(",", 1)[-1])
        dest = INPUT / Path(name).name
        dest.write_bytes(raw)
        # Staged copy in INPUT — safe to remove once processed.
        self._start(dest, staged=True)
        return dest.name

    def reveal(self):
        subprocess.run(["open", str(READY)], check=False)

    def open_ready(self):
        return str(READY)

    def _start(self, path, staged=False):
        with self._lock:
            self._counter += 1
            jid = f"job{self._counter}"
        self._emit(jid, path.name, "queued", "queued", None, "gray")
        threading.Thread(target=self._run, args=(jid, path, staged), daemon=True).start()
        return jid

    def _run(self, jid, path, staged):
        def progress(stage, msg):
            self._emit(jid, path.name, stage, msg, None, "orange")

        with _ENGINE_SLOTS:
            try:
                dest, bpm = engine.process(
                    path, self.model, WORK, READY, sys.executable, progress, job_id=jid
                )
                self._emit(jid, dest.name, "ready", "ready", bpm, "green", str(dest))
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self._emit(jid, path.name, "error", str(e)[:90], None, "red")
            finally:
                if staged:
                    try:
                        Path(path).unlink()
                    except OSError:
                        pass

    def _emit(self, jid, name, stage, msg, bpm, color, dest=""):
        payload = json.dumps(
            {"id": jid, "name": name, "stage": stage, "msg": msg,
             "bpm": bpm, "color": color, "dest": dest}
        )
        if self.window:
            try:
                self.window.evaluate_js(f"window.updateJob({payload})")
            except Exception:
                pass


def main():
    api = Api()
    window = webview.create_window(
        "SP-1 Stem Foundry",
        str(BASE / "ui" / "index.html"),
        js_api=api,
        width=640,
        height=690,
        min_size=(560, 560),
        background_color="#0a0a09",
    )
    api.window = window
    webview.start()


if __name__ == "__main__":
    main()

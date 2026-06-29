"""SP-1 Stem Foundry — pywebview shell.

Hosts the Teenage Engineering-style UI in a native macOS window and
bridges drag-and-drop / file-picker events to the audio engine.
"""

import base64
import json
import os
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
            self._start(Path(p))
        return [Path(p).name for p in (result or [])]

    def ingest(self, name, data_url):
        """Receive a dropped file's bytes (data URL) and stage it."""
        raw = base64.b64decode(data_url.split(",", 1)[-1])
        dest = INPUT / Path(name).name
        dest.write_bytes(raw)
        self._start(dest)
        return dest.name

    def reveal(self):
        os.system(f'open {json.dumps(str(READY))}')

    def open_ready(self):
        return str(READY)

    def _start(self, path):
        with self._lock:
            self._counter += 1
            jid = f"job{self._counter}"
        self._emit(jid, path.name, "queued", "queued", None, "gray")
        threading.Thread(target=self._run, args=(jid, path), daemon=True).start()
        return jid

    def _run(self, jid, path):
        def progress(stage, msg):
            self._emit(jid, path.name, stage, msg, None, "orange")

        try:
            dest, bpm = engine.process(
                path, self.model, WORK, READY, sys.executable, progress
            )
            self._emit(jid, dest.name, "ready", "ready", bpm, "green", str(dest))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self._emit(jid, path.name, "error", str(e)[:90], None, "red")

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

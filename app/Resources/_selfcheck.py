"""First-run self-check.

Verifies the engine can both import AND actually write audio. Demucs writes
stems via torchaudio.save, which routes through torchcodec and dlopens the
system FFmpeg libraries — a bare `import torchcodec` does not trigger that. So
we do a real save round-trip here: if FFmpeg libs are missing, setup fails now
(loudly, with a clear message) instead of after a 2 GB download on the first
song. Exits non-zero on any problem.
"""

import os
import sys
import tempfile

try:
    import webview          # noqa: F401  pywebview
    import numpy            # noqa: F401
    import librosa          # noqa: F401
    import imageio_ffmpeg   # noqa: F401
    import demucs           # noqa: F401
    import torch
    import torchaudio
    import torchcodec       # noqa: F401
except Exception as e:  # noqa: BLE001
    print("self-check: import failed:", e)
    sys.exit(1)

try:
    p = os.path.join(tempfile.gettempdir(), "sf_selfcheck.wav")
    torchaudio.save(p, torch.zeros(2, 4800), 48000)
    os.remove(p)
except Exception as e:  # noqa: BLE001
    print("self-check: audio write failed (is FFmpeg installed? `brew install ffmpeg`):", e)
    sys.exit(1)

print("self-check OK")

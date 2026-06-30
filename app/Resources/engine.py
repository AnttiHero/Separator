"""SP-1 Stem Foundry — audio engine.

Pipeline per song:
  1. demucs   -> 4 stereo stems (vocals, drums, bass, other) @ 44.1k
  2. ffmpeg   -> resample 48k + merge into one 8-channel 24-bit WAV
  3. librosa  -> detect BPM, encode it into the filename so the SP-1
                 Stem Loader auto-reads it on drop.

Channel map written for the SP-1:
  ch 1/2 = vocals (stem 1)   ch 5/6 = bass  (stem 3)
  ch 3/4 = drums  (stem 2)   ch 7/8 = other (stem 4)
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

# Order of stems -> SP-1 stems 1..4. Change this list to remap.
STEM_ORDER = ["vocals", "drums", "bass", "other"]

# Left boundary (?<!\d) so a longer run like "1200bpm" doesn't match as "200".
_BPM_RE = re.compile(r"(?<!\d)(\d{2,3})\s*bpm", re.IGNORECASE)


def ffmpeg_exe():
    """Return a usable ffmpeg path for the merge step. Prefer the pip-provided
    static binary (imageio-ffmpeg) so the merge never depends on Homebrew.

    Note: this only covers our own ffmpeg CLI calls. Demucs writes stems via
    torchaudio/torchcodec, which dlopens the system FFmpeg *libraries* — those
    still need to be installed (e.g. `brew install ffmpeg`)."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def detect_bpm_from_name(name):
    """The SP-1 loader auto-detects e.g. '128BPM' in a filename. If the
    source is already named that way, trust it and skip analysis."""
    m = _BPM_RE.search(name)
    if m:
        v = int(m.group(1))
        if 30 <= v <= 300:
            return v
    return None


def clean_name(stem):
    """Strip an existing 'NNBPM' token and tidy whitespace so we don't
    end up with 'song 128BPM 128BPM.wav'."""
    out = _BPM_RE.sub("", stem)
    return re.sub(r"\s{2,}", " ", out).strip(" -_") or stem


def analyze_bpm(wav_path):
    """Estimate tempo from the isolated drums stem (a clean percussive
    signal). Raises if the stem is effectively silent — e.g. a cappella,
    ambient or classical tracks — so the caller can fall back to a default
    instead of baking in a meaningless clamped tempo."""
    import librosa
    import numpy as np

    y, sr = librosa.load(str(wav_path), mono=True)
    rms = float(np.sqrt(np.mean(np.square(y)))) if y.size else 0.0
    if rms < 1e-4:
        raise ValueError("drums stem too quiet for a reliable beat track")
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    bpm = int(round(float(tempo)))
    return max(30, min(300, bpm))


def run_demucs(input_path, work_dir, model, python_exe, progress):
    """Separate the song into 4 stems. Returns the folder of stem WAVs."""
    out = Path(work_dir) / "demucs"
    cmd = [python_exe, "-m", "demucs", "-n", model, "-o", str(out), str(input_path)]
    progress("split", f"separating stems with {model}…")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:]
        raise RuntimeError("demucs failed: " + (tail[0] if tail else "unknown error"))
    track = Path(input_path).stem
    stem_dir = out / model / track
    if not stem_dir.is_dir():
        raise RuntimeError("demucs produced no output folder")
    return stem_dir


def merge_to_sp1(stem_dir, dest, progress, ff):
    """Merge 4 stereo stems into one interleaved 8-channel WAV,
    resampled to 48 kHz and encoded as signed 24-bit PCM."""
    inputs = []
    for stem in STEM_ORDER:
        p = stem_dir / f"{stem}.wav"
        if not p.exists():
            raise RuntimeError(f"missing stem: {stem}")
        inputs += ["-i", str(p)]

    fc = "[0:a][1:a][2:a][3:a]amerge=inputs=4[a]"
    cmd = [
        ff, "-y", *inputs,
        "-filter_complex", fc,
        "-map", "[a]",
        "-ac", "8",
        "-ar", "48000",
        "-c:a", "pcm_s24le",
        str(dest),
    ]
    progress("merge", "merging 8ch · 48k · 24-bit…")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-1:]
        raise RuntimeError("ffmpeg merge failed: " + (tail[0] if tail else "unknown"))


def process(input_path, model, work_dir, ready_dir, python_exe, progress, job_id="job"):
    """Full pipeline. Returns (dest_path, bpm).

    Each call runs in its own isolated work dir keyed by job_id, so concurrent
    jobs — even two songs that share a filename — can never read each other's
    stems. The final WAV is written to a temp file inside that dir and only
    moved into Ready atomically on success, so an interrupted run never leaves
    a truncated file behind. The work dir is always cleaned up afterwards.
    """
    input_path = Path(input_path)
    job_work = Path(work_dir) / job_id
    shutil.rmtree(job_work, ignore_errors=True)
    job_work.mkdir(parents=True, exist_ok=True)

    try:
        bpm = detect_bpm_from_name(input_path.name)

        stem_dir = run_demucs(input_path, job_work, model, python_exe, progress)

        if bpm is None:
            progress("bpm", "detecting bpm…")
            try:
                bpm = analyze_bpm(stem_dir / "drums.wav")
            except Exception:
                bpm = 80  # SP-1 loader's own default

        base = clean_name(input_path.stem)
        dest = Path(ready_dir) / f"{base} {bpm}BPM.wav"
        tmp = job_work / "out.partial.wav"
        merge_to_sp1(stem_dir, tmp, progress, ff=ffmpeg_exe())
        os.replace(tmp, dest)  # atomic; same volume as work dir
        return dest, bpm
    finally:
        shutil.rmtree(job_work, ignore_errors=True)

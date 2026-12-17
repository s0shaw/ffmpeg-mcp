import subprocess
from pathlib import Path

import numpy as np

from ffmpeg_mcp import ff, fonts

RATE = 8000
STEP = 0.05  # loudness resolution in seconds
FLOOR = -90.0
SILENCE_MIN = 0.3
SILENCE_ABSOLUTE, SILENCE_BELOW_LOUD = -45.0, 30.0
MAX_SERIES = 120
DIP_WINDOW, DIP_DEPTH, DIP_SPACING, MAX_DIPS = 1.0, 6.0, 0.5, 40
# a rise of 6 dB within 0.15 s; on a song-synced fan edit these landed within 0.15 s of the editor's cuts
RISE, RISE_LOOKBACK, RISE_SPACING, MAX_RISES = 6.0, 3, 0.25, 80


def samples(src: Path, start: float, end: float) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(start), "-t", str(end - start), "-i", str(src),
         "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def levels(pcm: np.ndarray) -> np.ndarray:
    """dBFS every STEP seconds."""
    n = int(RATE * STEP)
    frames = pcm[: len(pcm) // n * n].reshape(-1, n)
    return np.maximum(20 * np.log10(np.sqrt((frames ** 2).mean(1)) + 1e-9), FLOOR)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    edges = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))


def analyze(src: Path, start: float = 0, end: float | None = None) -> dict:
    info = ff.probe(src)
    if info["audio"] is None:
        raise ValueError("this video has no audio track")
    end = info["duration"] if end is None else min(end, info["duration"])
    if not 0 <= start < end:
        raise ValueError(f"invalid range {start}-{end} for a {info['duration']}s video")
    db = levels(samples(src, start, end))
    if not len(db):
        raise ValueError("range too short to measure")
    loud = float(np.percentile(db, 95))
    threshold = max(SILENCE_ABSOLUTE, loud - SILENCE_BELOW_LOUD)
    silences = [[round(start + a * STEP, 2), round(start + b * STEP, 2)]
                for a, b in _runs(db < threshold) if (b - a) * STEP >= SILENCE_MIN]
    # dips: clearly quieter than the second around them; gaps between words, phrases and beats
    half = int(DIP_WINDOW / STEP)
    dips = []
    for i in range(len(db)):
        around = db[max(0, i - half):i + half + 1]
        if db[i] == around.min() and np.median(around) - db[i] >= DIP_DEPTH:
            dips.append((float(np.median(around) - db[i]), i))
    chosen: list[int] = []
    for _, i in sorted(dips, reverse=True):
        if all(abs(i - j) * STEP >= DIP_SPACING for j in chosen):
            chosen.append(i)
    chosen = sorted(chosen[:MAX_DIPS])
    rise = np.array([db[i] - db[max(0, i - RISE_LOOKBACK):i].min() if i else 0.0 for i in range(len(db))])
    peaks = [i for i in range(1, len(db) - 1) if rise[i] >= RISE and rise[i] >= rise[i - 1] and rise[i] >= rise[i + 1]]
    accents: list[int] = []
    for i in sorted(peaks, key=lambda i: -rise[i]):
        if all(abs(i - j) * STEP >= RISE_SPACING for j in accents):
            accents.append(i)
    accents = sorted(accents[:MAX_RISES])
    bucket = max(0.5, (end - start) / MAX_SERIES)
    per = max(1, round(bucket / STEP))
    series = [round(float(db[i:i + per].mean())) for i in range(0, len(db), per)]
    return {
        "silences": silences,
        "quiet_points": [round(start + (i + 0.5) * STEP, 2) for i in chosen],
        "accents": [round(start + i * STEP, 2) for i in accents],
        "loudness_db": {"every_seconds": round(per * STEP, 2), "start": start, "values": series},
        "loud_db": round(loud),
        "silence_below_db": round(threshold),
        "note": ("silences: no sound to speak of; quiet_points: short dips such as gaps between words, phrases or "
                 "beats. Cut on these rather than mid-sound. accents: sudden rises in sound (a beat, a hit, a voice starting); "
                 "music edits cut on them. loudness_db: dBFS per step, 0 = full scale."),
    }


def waveform(src: Path, out: Path, start: float = 0, end: float | None = None, width: int = 1536,
             height: int = 240, ticks: int = 8) -> dict:
    info = ff.probe(src)
    if info["audio"] is None:
        raise ValueError("this video has no audio track")
    end = info["duration"] if end is None else min(end, info["duration"])
    if not 0 <= start < end:
        raise ValueError(f"invalid range {start}-{end} for a {info['duration']}s video")
    labels = ",".join(
        f"drawtext=fontfile='{fonts.font_file()}':text='{start + k * (end - start) / ticks:.1f}s'"
        f":x={round(k * width / ticks) + 4}:y=4:fontsize=16:fontcolor=white,"
        f"drawbox=x={round(k * width / ticks)}:y=0:w=1:h=ih:color=white@0.4:t=fill"
        for k in range(ticks))
    ff.run(["-ss", str(start), "-t", str(end - start), "-i", str(src), "-filter_complex",
            f"[0:a]aformat=channel_layouts=mono,showwavespic=s={width}x{height}:colors=0x66ccff:scale=sqrt,"
            f"format=yuv420p,{labels}",
            "-frames:v", "1", "-q:v", "3", "-y", str(out)])
    return {"image": out, "start": start, "end": end, "seconds_per_pixel": round((end - start) / width, 4)}

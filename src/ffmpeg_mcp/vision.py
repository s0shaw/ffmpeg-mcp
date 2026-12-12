import re
from pathlib import Path

from ffmpeg_mcp import ff, fonts

SHEET_WIDTH = 1536
MOTION_MODES = ("diff", "trail", "vectors")


def timestamp(offset: float, size: int) -> str:
    return (
        f"drawtext=fontfile='{fonts.font_file()}':text='%{{pts\\:hms\\:{offset}}}'"
        f":x=6:y=6:fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=4"
    )


def window(src: Path, start: float, end: float | None) -> tuple[float, float, dict]:
    info = ff.probe(src)
    end = info["duration"] if end is None else min(end, info["duration"])
    if not 0 <= start < end:
        raise ValueError(f"invalid range {start}-{end} for a {info['duration']}s video")
    return start, end, info


def _sheet(src: Path, out: Path, start: float, span: float, prefix: str, cols: int, rows: int,
           input_args: tuple[str, ...] = ()) -> None:
    cell = SHEET_WIDTH // cols
    grid = f"fps={cols * rows}/{span},scale={cell}:-2,{timestamp(start, max(14, cell // 16))},tile={cols}x{rows}"
    ff.run([
        *input_args, "-ss", str(start), "-t", str(span), "-i", str(src),
        "-vf", f"{prefix}{grid}", "-frames:v", "1", "-q:v", "3", "-y", str(out),
    ])


def contact_sheet(src: Path, out: Path, start: float = 0, end: float | None = None,
                  cols: int = 4, rows: int = 4) -> dict:
    start, end, _ = window(src, start, end)
    span = end - start
    _sheet(src, out, start, span, "", cols, rows)
    return {"image": out, "start": start, "end": end, "frames": cols * rows,
            "every_seconds": round(span / (cols * rows), 3)}


def motion_sheet(src: Path, out: Path, mode: str = "diff", start: float = 0, end: float | None = None,
                 cols: int = 4, rows: int = 4) -> dict:
    if mode not in MOTION_MODES:
        raise ValueError(f"mode must be one of {MOTION_MODES}")
    start, end, info = window(src, start, end)
    span = end - start
    # each cell accumulates the frames since the previous cell
    frames = max(2, min(1024, round((info["video"]["fps"] or 30) * span / (cols * rows))))
    prefix, input_args = {
        "diff": (f"format=gray,tblend=all_mode=difference,tmix=frames={frames},lut=c0='min(val*8,255)',format=yuv420p,", ()),
        "trail": (f"tmix=frames={frames},", ()),
        "vectors": ("codecview=mv=pf+bf+bb,", ("-flags2", "+export_mvs")),
    }[mode]
    _sheet(src, out, start, span, prefix, cols, rows, input_args)
    return {"image": out, "mode": mode, "start": start, "end": end, "frames": cols * rows,
            "every_seconds": round(span / (cols * rows), 3), "window_frames": frames}


def motion_profile(src: Path, start: float = 0, end: float | None = None, interval: float = 0.5) -> dict:
    start, end, _ = window(src, start, end)
    out = ff.run([
        "-ss", str(start), "-t", str(end - start), "-i", str(src), "-an",
        "-vf", "scale=320:-2,format=gray,tblend=all_mode=difference,signalstats,"
               "metadata=print:key=lavfi.signalstats.YAVG:file=-",
        "-f", "null", "-",
    ])
    buckets: dict[int, list[float]] = {}
    time = 0.0
    for line in out.splitlines():
        if m := re.search(r"pts_time:([\d.]+)", line):
            time = float(m.group(1))
        elif m := re.search(r"YAVG=([\d.]+)", line):
            buckets.setdefault(int(time // interval), []).append(float(m.group(1)))
    curve = [{"t": round(start + b * interval, 3), "motion": round(sum(v) / len(v), 2)}
             for b, v in sorted(buckets.items())]
    peaks = sorted(curve, key=lambda p: p["motion"], reverse=True)[:5]
    still = [p["t"] for p in curve if p["motion"] < 0.3]
    return {"interval": interval, "curve": curve, "peaks": peaks, "still_starts": still,
            "note": "motion = mean absolute luma change per frame, 0-255; under 0.3 is effectively still"}

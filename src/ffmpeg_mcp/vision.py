import subprocess
from pathlib import Path

from ffmpeg_mcp import ff, fonts

SHEET_WIDTH = 1536
MOTION_MODES = ("stable", "diff", "trail", "vectors")
LABEL_MAX = 28
LABEL_BAND = LABEL_MAX + 12


def timestamp(offset: float, cell: int) -> str:
    """Time label in a band above the frame, so it never hides picture content."""
    size = max(14, min(LABEL_MAX, cell // 16))
    band = size + 12
    return (
        f"pad=iw:ih+{band}:0:{band}:black,"
        f"drawtext=fontfile='{fonts.font_file()}':text='%{{pts\\:hms\\:{offset}}}'"
        f":x=6:y=6:fontsize={size}:fontcolor=white"
    )


def window(src: Path, start: float, end: float | None) -> tuple[float, float, dict]:
    info = ff.probe(src)
    end = info["duration"] if end is None else min(end, info["duration"])
    if not 0 <= start < end:
        raise ValueError(f"invalid range {start}-{end} for a {info['duration']}s video")
    return start, end, info


def cell_width(src: Path, cols: int, rows: int) -> int:
    """Widest cell that keeps the whole grid inside SHEET_WIDTH x SHEET_WIDTH."""
    video = ff.probe(src)["video"]
    by_height = (SHEET_WIDTH - rows * LABEL_BAND) * video["width"] // (video["height"] * rows)
    return max(64, min(SHEET_WIDTH // cols, by_height)) // 2 * 2


def _sheet(src: Path, out: Path, start: float, span: float, prefix: str, cols: int, rows: int,
           input_args: tuple[str, ...] = ()) -> None:
    cell = cell_width(src, cols, rows)
    grid = f"fps={cols * rows}/{span},scale={cell}:-2,{timestamp(start, cell)},tile={cols}x{rows}"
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


def _stable_sheet(src: Path, out: Path, start: float, end: float, cols: int, rows: int) -> list[float]:
    from ffmpeg_mcp import camera

    video = ff.probe(src)["video"]
    box = ff.content_box(src)
    w, h = box[:2] if box else (video["width"], video["height"])
    cell = cell_width(src, cols, rows)
    height = max(2, round(cell * h / w / 2) * 2)
    images, unreadable = camera.stable_diff(src, start, end, cols * rows, cell, height)
    span = end - start
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{cell}x{height}",
         "-r", f"{cols * rows}/{span}", "-i", "-",
         "-vf", f"format=yuv420p,{timestamp(start, cell)},tile={cols}x{rows}", "-frames:v", "1", "-q:v", "3",
         "-y", str(out)],
        input=b"".join(i.tobytes() for i in images), capture_output=True,
    )
    if proc.returncode != 0:
        raise ff.FFmpegError(proc.stderr.decode(errors="replace").strip()[-2000:])
    return [round(start + k * span / (cols * rows), 3) for k in unreadable]


def motion_sheet(src: Path, out: Path, mode: str = "stable", start: float = 0, end: float | None = None,
                 cols: int = 4, rows: int = 4) -> dict:
    if mode not in MOTION_MODES:
        raise ValueError(f"mode must be one of {MOTION_MODES}")
    start, end, info = window(src, start, end)
    span = end - start
    if mode == "stable":
        unreadable = _stable_sheet(src, out, start, end, cols, rows)
        result = {"image": out, "mode": mode, "start": start, "end": end, "frames": cols * rows,
                  "every_seconds": round(span / (cols * rows), 3)}
        if unreadable:
            result["gray_cells"] = unreadable
            result["gray_means"] = "camera moved too fast or the shot changed: motion could not be separated"
        return result
    # each cell accumulates the frames since the previous cell
    frames = max(2, min(1024, round((info["video"]["fps"] or 30) * span / (cols * rows))))
    prefix, input_args = {
        "diff": (f"format=gray,tblend=all_mode=difference,tmix=frames={frames},lut=c0='255*pow(min(val*4,255)/255,0.6)',format=yuv420p,", ()),
        "trail": (f"tmix=frames={frames},", ()),
        "vectors": ("codecview=mv=pf+bf+bb,", ("-flags2", "+export_mvs")),
    }[mode]
    _sheet(src, out, start, span, prefix, cols, rows, input_args)
    return {"image": out, "mode": mode, "start": start, "end": end, "frames": cols * rows,
            "every_seconds": round(span / (cols * rows), 3), "window_frames": frames}


def scene_sheet(src: Path, out: Path, scene_list: list[dict], cols: int = 4) -> dict:
    """One frame from early in every scene (skips fades), labeled with its time."""
    shown = scene_list[:cols * 6]
    rows = -(-len(shown) // cols)
    cell = cell_width(src, cols, rows)
    fps = ff.probe(src)["video"]["fps"]
    # shortcut: frame index from time assumes constant frame rate; switch to pts-based select if VFR sources misalign
    picks = "+".join(f"eq(n\\,{round((s['start'] + min(0.5, (s['end'] - s['start']) * 0.3)) * fps)})" for s in shown)
    ff.run([
        "-i", str(src), "-an",
        "-vf", f"select='{picks}',scale={cell}:-2,{timestamp(0, cell)},tile={cols}x{rows}",
        "-frames:v", "1", "-q:v", "3", "-y", str(out),
    ])
    return {"image": out, "scenes": scene_list, "shown": len(shown)}

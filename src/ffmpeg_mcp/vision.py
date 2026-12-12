from pathlib import Path

from ffmpeg_mcp import ff, fonts

SHEET_WIDTH = 1536


def timestamp(offset: float, size: int) -> str:
    return (
        f"drawtext=fontfile='{fonts.font_file()}':text='%{{pts\\:hms\\:{offset}}}'"
        f":x=6:y=6:fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=4"
    )


def window(src: Path, start: float, end: float | None) -> tuple[float, float]:
    duration = ff.probe(src)["duration"]
    end = duration if end is None else min(end, duration)
    if not 0 <= start < end:
        raise ValueError(f"invalid range {start}-{end} for a {duration}s video")
    return start, end


def contact_sheet(src: Path, out: Path, start: float = 0, end: float | None = None,
                  cols: int = 4, rows: int = 4) -> dict:
    start, end = window(src, start, end)
    count = cols * rows
    span = end - start
    cell = SHEET_WIDTH // cols
    ff.run([
        "-ss", str(start), "-t", str(span), "-i", str(src),
        "-vf", f"fps={count}/{span},scale={cell}:-2,{timestamp(start, max(14, cell // 16))},tile={cols}x{rows}",
        "-frames:v", "1", "-q:v", "3", "-y", str(out),
    ])
    return {"image": out, "start": start, "end": end, "frames": count, "every_seconds": round(span / count, 3)}

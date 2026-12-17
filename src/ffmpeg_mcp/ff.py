import functools
import json
import math
import re
import subprocess
from fractions import Fraction
from pathlib import Path


class FFmpegError(RuntimeError):
    pass


def run(args: list[str], tool: str = "ffmpeg") -> str:
    cmd = [tool, "-hide_banner", *args]
    if tool == "ffmpeg":
        cmd[2:2] = ["-nostdin", "-loglevel", "error"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise FFmpegError(proc.stderr.strip()[-2000:] or f"{tool} exited with {proc.returncode}")
    return proc.stdout


def probe(path: Path) -> dict:
    data = json.loads(run(
        ["-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        tool="ffprobe",
    ))
    fmt = data["format"]
    result = {
        "duration": round(float(fmt.get("duration", 0)), 3),
        "size_mb": round(int(fmt.get("size", 0)) / 1e6, 2),
        "container": fmt.get("format_name"),
        "video": None,
        "audio": None,
    }
    for s in data["streams"]:
        if s["codec_type"] == "video" and result["video"] is None and not s.get("disposition", {}).get("attached_pic"):
            rotation = next((int(d["rotation"]) for d in s.get("side_data_list", []) if "rotation" in d), 0)
            w, h = s["width"], s["height"]
            if rotation % 180:
                w, h = h, w
            rate = s.get("avg_frame_rate", "0/0")
            fps = 0.0 if rate.endswith("/0") else float(Fraction(rate))
            result["video"] = {
                "codec": s["codec_name"],
                "width": w,
                "height": h,
                "aspect": str(Fraction(w, h)).replace("/", ":"),
                "fps": round(fps, 3),
                "rotation": rotation,
                "pix_fmt": s.get("pix_fmt"),
                "bitrate_kbps": int(s["bit_rate"]) // 1000 if s.get("bit_rate") else None,
            }
        elif s["codec_type"] == "audio" and result["audio"] is None:
            result["audio"] = {"codec": s["codec_name"], "channels": s.get("channels"), "sample_rate": s.get("sample_rate")}
    return result


DETECT_WIDTH = 480
MIN_BAR = 0.02


@functools.cache
def content_box(path: Path) -> tuple[int, int, int, int] | None:
    """Picture area (w, h, x, y) inside baked-in black bars, or None when there are none."""
    video = probe(path)["video"]
    width, height = video["width"], video["height"]
    small_h = round(height * DETECT_WIDTH / width / 2) * 2
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-an",
         "-vf", f"fps=2,scale={DETECT_WIDTH}:{small_h},cropdetect=limit=24:round=2:reset=0:skip=0", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    ).stderr
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", out)
    if not found:
        return None
    w, h, x, y = map(int, found[-1])
    # bars come in symmetric pairs; a lopsided box is dark content, not letterboxing
    left, right, top, bottom = x, DETECT_WIDTH - w - x, y, small_h - h - y
    keep_x = abs(left - right) <= 4 and min(left, right) >= DETECT_WIDTH * MIN_BAR
    keep_y = abs(top - bottom) <= 4 and min(top, bottom) >= small_h * MIN_BAR
    if not (keep_x or keep_y):
        return None
    sx, sy = width / DETECT_WIDTH, height / small_h
    bx = math.ceil(left * sx / 2) * 2 if keep_x else 0
    by = math.ceil(top * sy / 2) * 2 if keep_y else 0
    return width - 2 * bx, height - 2 * by, bx, by

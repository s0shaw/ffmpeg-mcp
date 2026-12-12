import json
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

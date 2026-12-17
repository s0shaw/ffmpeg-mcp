from pathlib import Path

from ffmpeg_mcp import ff, fonts

ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
POSITIONS = {
    "top": ("(w-text_w)/2", "h*0.06"),
    "center": ("(w-text_w)/2", "(h-text_h)/2"),
    "bottom": ("(w-text_w)/2", "h*0.94-text_h"),
    "top-left": ("w*0.04", "h*0.06"),
    "top-right": ("w*0.96-text_w", "h*0.06"),
    "bottom-left": ("w*0.04", "h*0.94-text_h"),
    "bottom-right": ("w*0.96-text_w", "h*0.94-text_h"),
}


def _atempo(speed: float) -> str:
    parts = []
    while speed > 2:
        parts.append("atempo=2")
        speed /= 2
    while speed < 0.5:
        parts.append("atempo=0.5")
        speed /= 0.5
    parts.append(f"atempo={speed:.6g}")
    return ",".join(parts)


def cut(segments: list[dict], out: Path) -> dict:
    """segments: [{"src": Path, "start": s, "end": s, "speed": 1}] rendered in order into one file."""
    if not segments:
        raise ValueError("no segments")
    infos = [ff.probe(s["src"]) for s in segments]
    if any(i["video"] is None for i in infos):
        raise ValueError("every segment needs a video stream")
    first = infos[0]["video"]
    width, height, fps = first["width"], first["height"], first["fps"] or 30
    with_audio = any(i["audio"] for i in infos)
    args, graph, labels = [], [], []
    n = 0
    total = 0.0
    for k, (seg, info) in enumerate(zip(segments, infos)):
        start = float(seg.get("start", 0))
        end = min(float(seg.get("end", info["duration"])), info["duration"])
        speed = float(seg.get("speed", 1))
        if not 0 <= start < end or not 0.1 <= speed <= 16:
            raise ValueError(f"segment {k}: need 0 <= start < end and 0.1 <= speed <= 16")
        span = end - start
        exact = span / speed * fps
        # the last frames of a file may be missing, so never ask for more than it holds
        frames = max(1, int(exact) if end >= info["duration"] - 0.05 else round(exact))
        total += frames / fps
        # read a little past the end; trim cuts the exact frame count
        args += ["-ss", str(start), "-t", str(span + 0.1), "-i", str(seg["src"])]
        graph.append(
            f"[{n}:v]setpts=(PTS-STARTPTS)/{speed},scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},trim=end_frame={frames}[v{k}]"
        )
        labels.append(f"[v{k}]")
        video_input = n
        n += 1
        if with_audio:
            if info["audio"]:
                graph.append(f"[{video_input}:a]asetpts=PTS-STARTPTS,{_atempo(speed)},"
                             f"atrim=duration={frames / fps:.6f},aformat=sample_rates=48000:channel_layouts=stereo[a{k}]")
            else:
                args += ["-f", "lavfi", "-t", f"{frames / fps:.6f}", "-i", "anullsrc=r=48000:cl=stereo"]
                graph.append(f"[{n}:a]asetpts=PTS-STARTPTS[a{k}]")
                n += 1
            labels.append(f"[a{k}]")
    a = 1 if with_audio else 0
    graph.append(f"{''.join(labels)}concat=n={len(segments)}:v=1:a={a}[v]" + ("[a]" if a else ""))
    maps = ["-map", "[v]"] + (["-map", "[a]"] if a else [])
    ff.run([*args, "-filter_complex", ";".join(graph), *maps, *ENCODE, "-y", str(out)])
    return {"file": out, "duration": round(total, 3), "size": f"{width}x{height}", "audio": with_audio}


def drawtext(text_file: Path, start: float = 0, end: float | None = None, position: str = "bottom",
             size: float = 0.06, color: str = "white", box: bool = True) -> str:
    """drawtext filter; size is a fraction of video height."""
    if position not in POSITIONS:
        raise ValueError(f"position must be one of {list(POSITIONS)}")
    x, y = POSITIONS[position]
    enable = f"between(t,{start},{end})" if end is not None else f"gte(t,{start})"
    textfile = str(text_file).replace("\\", "/").replace(":", "\\:")
    return (f"drawtext=fontfile='{fonts.font_file()}':textfile='{textfile}':expansion=none:x={x}:y={y}"
            f":fontsize=h*{size}:fontcolor={color}:enable='{enable}'"
            + (":box=1:boxcolor=black@0.5:boxborderw=12" if box else ":borderw=3:bordercolor=black"))


def add_text(src: Path, out: Path, text_file: Path, start: float = 0, end: float | None = None,
             position: str = "bottom", size: float = 0.06, color: str = "white", box: bool = True) -> dict:
    draw = drawtext(text_file, start, end, position, size, color, box)
    ff.run(["-i", str(src), "-vf", draw, "-map", "0:v", "-map", "0:a?", *ENCODE, "-y", str(out)])
    return {"file": out}


def crop(src: Path, out: Path, x: int, y: int, width: int, height: int) -> dict:
    video = ff.probe(src)["video"]
    if x < 0 or y < 0 or width < 16 or height < 16 or x + width > video["width"] or y + height > video["height"]:
        raise ValueError(f"crop box must fit inside {video['width']}x{video['height']}")
    width, height = width // 2 * 2, height // 2 * 2
    ff.run(["-i", str(src), "-vf", f"crop={width}:{height}:{x}:{y}", "-map", "0:v", "-map", "0:a?",
            *ENCODE, "-y", str(out)])
    return {"file": out, "size": f"{width}x{height}"}

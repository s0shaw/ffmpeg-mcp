from pathlib import Path

from ffmpeg_mcp import camera, ff, text

# max_fps caps the source rate; bitrates are ceilings for a quality-targeted (CRF) encode
PRESETS = {
    "shorts": {"size": (1080, 1920), "max_fps": 60, "video_k": (8000, 12000), "audio_k": 384, "max_seconds": 180,
               "about": "YouTube Shorts, vertical 9:16"},
    "tiktok": {"size": (1080, 1920), "max_fps": 60, "video_k": (8000, 12000), "audio_k": 192,
               "about": "TikTok, vertical 9:16"},
    "reels": {"size": (1080, 1920), "max_fps": 30, "video_k": (8000, 8000), "audio_k": 192,
              "about": "Instagram/Facebook Reels, vertical 9:16, constant 30 fps max"},
    "youtube_1080": {"size": (1920, 1080), "max_fps": 60, "video_k": (8000, 12000), "audio_k": 384,
                     "about": "YouTube 1080p, 16:9"},
    "youtube_4k": {"size": (3840, 2160), "max_fps": 60, "video_k": (45000, 68000), "audio_k": 384,
                   "about": "YouTube 2160p, 16:9"},
    "x": {"size": (1920, 1080), "max_fps": 60, "video_k": (8000, 8000), "audio_k": 192,
          "about": "X (Twitter), 16:9"},
    "square": {"size": (1080, 1080), "max_fps": 30, "video_k": (8000, 8000), "audio_k": 192,
               "about": "Instagram/Facebook/LinkedIn feed, 1:1"},
}
FRAMINGS = ("auto", "blur", "crop", "fit", "smart")


def _framing_filter(framing: str, w: int, h: int, focus_x: float | str, focus_y: float, zoom: float = 1) -> str:
    if framing in ("crop", "smart"):
        return (f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h}:x='(iw-{w})*{focus_x}':y='(ih-{h})*{focus_y}'")
    if framing == "fit":
        return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    return (f"split[bg][fg];[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=luma_radius=min(h\\,w)/20:luma_power=2[bgb];"
            f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease,scale=iw*{zoom}:ih*{zoom},"
            f"crop=min(iw\\,{w}):min(ih\\,{h}):x='(iw-ow)*{focus_x}':y='(ih-oh)*{focus_y}'[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2")


def _focus_at(track: list[dict], t: float) -> float:
    shot = next((s for s in reversed(track) if s["start"] <= t), track[0])
    return next((f for k, f in reversed(shot["keys"]) if k <= t), shot["keys"][0][1])


def _cut_text(src: Path, track: list[dict] | None, focus_x: float, focus_y: float, w_frac: float,
              h_frac: float, duration: float) -> list[str]:
    """Time spans where a crop edge runs through burned-in text."""
    times = []
    for t, boxes in text.captions(text.detect(src, 0, duration)):
        fx = _focus_at(track, t) if track else focus_x
        x0, y0 = fx * (1 - w_frac), focus_y * (1 - h_frac)
        if text.cut_by(boxes, x0, x0 + w_frac, y0, y0 + h_frac):
            times.append(t)
    spans = []
    for t in times:
        if spans and t - spans[-1][1] <= 1 / text.RATE + 0.01:
            spans[-1][1] = t
        else:
            spans.append([t, t])
    half = 0.5 / text.RATE
    return [f"{max(0, a - half):g}-{b + half:g}s" for a, b in spans]


def export(src: Path, out: Path, preset: str, framing: str = "auto", focus_x: float = 0.5, focus_y: float = 0.5,
           blur_zoom: float = 1, overlay: str = "") -> dict:
    """blur_zoom enlarges the sharp picture inside blur framing (1-2), trimming its sides at focus_x/focus_y.
    overlay is a filter (such as drawtext) applied after framing."""
    if preset not in PRESETS:
        raise ValueError(f"preset must be one of {list(PRESETS)}")
    if framing not in FRAMINGS:
        raise ValueError(f"framing must be one of {FRAMINGS}")
    if not 1 <= blur_zoom <= 2:
        raise ValueError("blur_zoom is between 1 and 2")
    if not (0 <= focus_x <= 1 and 0 <= focus_y <= 1):
        raise ValueError("focus_x and focus_y are fractions between 0 and 1")
    p = PRESETS[preset]
    info = ff.probe(src)
    video = info["video"]
    if video is None:
        raise ValueError("source has no video stream")
    w, h = p["size"]
    box = ff.content_box(src)
    unboxed = f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}," if box else ""
    src_w, src_h = box[:2] if box else (video["width"], video["height"])
    if framing == "auto":
        mismatch = abs((src_w / src_h) / (w / h) - 1)
        framing = "crop" if mismatch < 0.1 else "blur"
    track = None
    still_focus_x = focus_x
    if framing == "smart":
        width_fraction = (w / h) / (src_w / src_h)
        if width_fraction >= 1:
            raise ValueError("smart framing follows motion sideways; the source must be wider than the target")
        track = camera.focus_track(src, width_fraction)
        focus_x = camera.focus_expression(track)
    fps = min(video["fps"] or 30, p["max_fps"])
    high_rate = fps > 30
    maxrate = p["video_k"][1 if high_rate else 0]
    framed = _framing_filter(framing, w, h, focus_x, focus_y, blur_zoom)
    vf = f"[0:v]{unboxed}{framed},{overlay + ',' if overlay else ''}fps={fps},format=yuv420p[v]"
    ff.run([
        "-i", str(src), "-filter_complex", vf, "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-crf", "19",
        "-maxrate", f"{maxrate}k", "-bufsize", f"{maxrate * 2}k",
        "-g", str(round(fps * 2)), "-flags", "+cgop", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", f"{p['audio_k']}k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", "-y", str(out),
    ])
    warnings = []
    if video["width"] < w * 0.9 and video["height"] < h * 0.9:
        warnings.append(f"source {video['width']}x{video['height']} was upscaled; expect softness")
    if p.get("max_seconds") and info["duration"] > p["max_seconds"]:
        warnings.append(f"{preset} allows up to {p['max_seconds']}s; this is {info['duration']:.0f}s")
    if info["audio"] is None:
        warnings.append("no audio track")
    if track:
        def spans(shots):
            return ", ".join(f"{s['start']}-{s['end']}s" for s in shots)
        if outside := [s for s in track if s.get("people_outside")]:
            warnings.append(f"people don't all fit the crop at {spans(outside)}; check them, or use blur framing")
        if by_motion := [s for s in track if s["aim"] == "motion"]:
            warnings.append(f"no faces found at {spans(by_motion)}, so the crop follows motion there; check those shots")
    src_ratio, out_ratio = src_w / src_h, w / h
    if framing in ("crop", "smart"):
        window = min(1, out_ratio / src_ratio), min(1, src_ratio / out_ratio)
    elif framing == "blur" and blur_zoom > 1:
        window = (1 / blur_zoom, 1) if src_ratio > out_ratio else (1, 1 / blur_zoom)
    else:
        window = None
    if window:
        cut = _cut_text(src, track, still_focus_x, focus_y, *window, info["duration"])
        if cut:
            warnings.append(f"the crop cuts through on-screen text (subtitles, lyrics, titles) at {', '.join(cut)}; "
                            "if that text matters, export with blur framing")
    result = {"file": out, "preset": preset, "framing": framing, "fps": fps, "warnings": warnings}
    if box:
        result["removed_black_bars"] = f"kept {box[0]}x{box[1]} at {box[2]},{box[3]}"
    if track:
        result["focus_track"] = track
    return result

import argparse
import json
import secrets
import sys
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.prompts import Prompt
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from ffmpeg_mcp import audio, camera, edit, ff, guides, presets, vision, workspace

mcp = MCPServer(
    "ffmpeg-mcp",
    instructions=(
        "Video editing with ffmpeg. Every video lives in its own workspace. "
        "You cannot watch video: use the analysis tools to see frames and motion "
        "before deciding on cuts. Read guide('workflow') first, then the guide for the video type."
    ),
)


@mcp.tool()
def workspace_create(source_path: str, name: str | None = None) -> dict:
    """Create a workspace for a video file on this machine. Returns the workspace name used by every other tool."""
    ws = workspace.create(source_path, name)
    return {"workspace": ws.name, "path": str(ws), "files": workspace.files(ws.name)}


@mcp.tool()
def workspace_list() -> list[str]:
    """List existing workspaces."""
    return workspace.list_all()


@mcp.tool()
def workspace_files(workspace_name: str) -> dict:
    """List files in a workspace's source, analysis and output folders."""
    return {"path": str(workspace.get(workspace_name)), "files": workspace.files(workspace_name)}


@mcp.tool()
def probe(workspace_name: str, path: str | None = None) -> dict:
    """Duration, resolution, fps, codecs and rotation of a video. path is workspace-relative; defaults to the source video."""
    return ff.probe(_source(workspace_name, path))


def _source(workspace_name: str, path: str | None):
    return workspace.resolve(workspace_name, path or workspace.main_source(workspace_name))


def _span(start: float, end: float | None) -> str:
    return f"{start:g}-{end:g}" if end is not None else f"{start:g}-end"


def _with_image(info: dict, ws) -> list:
    image = info.pop("image")
    info["file"] = image.relative_to(ws).as_posix()
    return [Image(path=image), json.dumps(info)]


@mcp.tool()
def contact_sheet(workspace_name: str, start: float = 0, end: float | None = None,
                  cols: int = 4, rows: int = 4, path: str | None = None) -> list:
    """Grid of evenly spaced frames with timestamps burned in. Start with the whole video, then zoom into ranges."""
    ws = workspace.get(workspace_name)
    out = workspace.new_file(workspace_name, "analysis", f"sheet_{_span(start, end)}.jpg")
    return _with_image(vision.contact_sheet(_source(workspace_name, path), out, start, end, cols, rows), ws)


@mcp.tool()
def motion_sheet(workspace_name: str, mode: str = "stable", start: float = 0, end: float | None = None,
                 cols: int = 4, rows: int = 4, path: str | None = None) -> list:
    """See movement as an image grid, bright = more motion.
    stable (default): what moves on its own, with the camera's pan, tilt, zoom and rotation taken out, so it
    works on handheld and moving shots. Each cell covers the time until the next cell; gray cells could not
    be read (camera too fast).
    diff: raw frame difference since the previous cell; on a moving camera the whole frame lights up.
    trail: long-exposure blur showing paths. vectors: codec motion arrows (direction; noisy on flat areas)."""
    ws = workspace.get(workspace_name)
    out = workspace.new_file(workspace_name, "analysis", f"motion_{mode}_{_span(start, end)}.jpg")
    return _with_image(vision.motion_sheet(_source(workspace_name, path), out, mode, start, end, cols, rows), ws)


@mcp.tool()
def motion_analysis(workspace_name: str, start: float = 0, end: float | None = None,
                    path: str | None = None) -> dict:
    """Read the whole video cheaply as numbers: hard cuts, camera moves (pan, tilt, zoom, rotate) with speeds,
    how much of the frame moves on its own, screen-fixed overlays, and still (frozen or paused) ranges. Use it first to plan, then look at images."""
    return camera.analyze(_source(workspace_name, path), start, end)


@mcp.tool()
def audio_analysis(workspace_name: str, start: float = 0, end: float | None = None, path: str | None = None) -> dict:
    """Read the soundtrack as numbers: silences, quiet points (gaps between words, phrases, beats) and accents
    (beats, hits, a voice starting), plus a loudness curve. Use it to place cuts so they don't land mid-word,
    and on the beat for music edits. No speech recognition."""
    return audio.analyze(_source(workspace_name, path), start, end)


@mcp.tool()
def waveform(workspace_name: str, start: float = 0, end: float | None = None, path: str | None = None) -> list:
    """Image of the soundtrack's waveform with time labels: where it is loud, quiet or silent."""
    ws = workspace.get(workspace_name)
    out = workspace.new_file(workspace_name, "analysis", f"waveform_{_span(start, end)}.jpg")
    return _with_image(audio.waveform(_source(workspace_name, path), out, start, end), ws)


@mcp.tool()
def scenes(workspace_name: str, cols: int = 4, path: str | None = None) -> list:
    """Scenes between hard cuts, plus one image per scene taken just after it starts (up to 24).
    Camera pans and head turns are not counted as cuts."""
    ws = workspace.get(workspace_name)
    src = _source(workspace_name, path)
    duration = ff.probe(src)["duration"]
    bounds = [0.0, *camera.analyze(src)["cuts"], duration]
    scene_list = [{"start": a, "end": b, "duration": round(b - a, 2)} for a, b in zip(bounds, bounds[1:])]
    out = workspace.new_file(workspace_name, "analysis", "scenes.jpg")
    return _with_image(vision.scene_sheet(src, out, scene_list, cols), ws)


class Segment(BaseModel):
    start: float = Field(0, description="seconds into the clip")
    end: float | None = Field(None, description="seconds; defaults to clip end")
    speed: float = Field(1, description="0.1-16; 2 = twice as fast")
    path: str | None = Field(None, description="workspace-relative clip; defaults to the source video")


def _output(workspace_name: str, name: str):
    return workspace.new_file(workspace_name, "output", f"{Path(name).stem}.mp4")


def _result(info: dict, ws) -> dict:
    out = info.pop("file")
    return {"file": out.relative_to(ws).as_posix(), **info, **{"probe": ff.probe(out)}}


@mcp.tool()
def cut(workspace_name: str, segments: list[Segment], output_name: str = "cut") -> dict:
    """Render segments in order into one new video: trim, drop parts, reorder, change speed, join clips.
    Clips are fitted to the first segment's size and fps. Check the result with contact_sheet(path=...)."""
    ws = workspace.get(workspace_name)
    parts = [{"src": _source(workspace_name, s.path), "start": s.start,
              **({"end": s.end} if s.end is not None else {}), "speed": s.speed} for s in segments]
    return _result(edit.cut(parts, _output(workspace_name, output_name)), ws)


@mcp.tool()
def add_text(workspace_name: str, text: str, start: float = 0, end: float | None = None,
             position: str = "bottom", size: float = 0.06, color: str = "white", box: bool = True,
             path: str | None = None, output_name: str = "text") -> dict:
    """Burn text into a video. position: top, center, bottom, top-left, top-right, bottom-left, bottom-right.
    size is a fraction of video height (0.06 = subtitle, 0.1 = title). Use \n for line breaks."""
    ws = workspace.get(workspace_name)
    text_file = workspace.new_file(workspace_name, "analysis", "text.txt")
    text_file.write_text(text, encoding="utf-8")
    info = edit.add_text(_source(workspace_name, path), _output(workspace_name, output_name), text_file,
                         start, end, position, size, color, box)
    return _result(info, ws)


@mcp.tool()
def crop(workspace_name: str, x: int, y: int, width: int, height: int,
         path: str | None = None, output_name: str = "crop") -> dict:
    """Crop to a pixel box (x, y = top-left corner). Get the frame size from probe first."""
    ws = workspace.get(workspace_name)
    return _result(edit.crop(_source(workspace_name, path), _output(workspace_name, output_name),
                             x, y, width, height), ws)


@mcp.tool(description=(
    "Encode a finished video for a platform. Presets: "
    + "; ".join(f"{k} ({v['about']}, {v['size'][0]}x{v['size'][1]})" for k, v in presets.PRESETS.items())
    + ". framing when the aspect ratio differs: blur (fit inside a blurred fill, keeps everything), "
    "crop (fill the frame; aim with focus_x/focus_y 0-1, e.g. focus_x=0.7 keeps the right side), "
    "fit (black bars), smart (crop that aims at faces, or at on-screen motion when there are none, per shot and pans smoothly "
    "inside long shots; "
    "returns focus_track so you can check it against motion_sheet), auto (crop if ratios differ by under 10%, else blur). "
    "crop and smart warn when the crop cuts through subtitles or lyrics. blur_zoom (1-2) enlarges the sharp "
    "picture in blur framing, trimming its sides at focus_x. text burns a title onto the final frame in the same "
    "encode (text_position, text_size as a fraction of height, text_start/text_end in seconds), placed after "
    "framing so the crop cannot cut it. Check warnings and look at the result."
))
def export(workspace_name: str, preset: str, framing: str = "auto", focus_x: float = 0.5, focus_y: float = 0.5,
           blur_zoom: float = 1, text: str | None = None, text_position: str = "top", text_size: float = 0.07,
           text_start: float = 0, text_end: float | None = None,
           path: str | None = None, output_name: str | None = None) -> dict:
    ws = workspace.get(workspace_name)
    out = _output(workspace_name, output_name or preset)
    overlay = ""
    if text:
        text_file = workspace.new_file(workspace_name, "analysis", "text.txt")
        text_file.write_text(text, encoding="utf-8")
        overlay = edit.drawtext(text_file, text_start, text_end, text_position, text_size)
    return _result(presets.export(_source(workspace_name, path), out, preset, framing, focus_x, focus_y,
                                  blur_zoom, overlay), ws)


@mcp.tool(description=(
    "Editing guides. Read 'workflow' before your first edit, then the one matching the video: "
    + "; ".join(f"{n}: {guides.summary(n)}" for n in guides.names())
))
def guide(name: str = "workflow") -> str:
    return guides.read(name)


def _register_prompt(name: str) -> None:
    def prompt(workspace_name: str, goal: str) -> str:
        return (f"{guides.read('workflow')}\n\n{guides.read(name)}\n\n"
                f"Workspace: {workspace_name}\nGoal: {goal}\nStart by mapping the video, then propose a plan.")

    mcp.add_prompt(Prompt.from_function(prompt, name=f"edit_{name}", description=guides.summary(name)))


for _name in guides.names():
    if _name != "workflow":
        _register_prompt(_name)


def main() -> None:
    parser = argparse.ArgumentParser(prog="ffmpeg-mcp")
    parser.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--path", default="/mcp", help="HTTP endpoint path")
    parser.add_argument("--public-host", action="append", default=[],
                        help="public host name a tunnel forwards to this server, e.g. abc.trycloudflare.com")
    args = parser.parse_args()
    if not args.http:
        mcp.run()
        return
    path = args.path
    if args.public_host and path == "/mcp":
        # anyone with the URL can read and write workspaces, so never expose a guessable path
        path = f"/mcp-{secrets.token_urlsafe(16)}"
    security = TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", *args.public_host],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*",
                         *(f"https://{h}" for h in args.public_host)],
    )
    for h in args.public_host:
        print(f"ffmpeg-mcp public endpoint: https://{h}{path}", file=sys.stderr)
    print(f"ffmpeg-mcp local endpoint: http://{args.host}:{args.port}{path}", file=sys.stderr)
    mcp.run("streamable-http", host=args.host, port=args.port, streamable_http_path=path, transport_security=security)


if __name__ == "__main__":
    main()

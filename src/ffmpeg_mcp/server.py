import argparse
import json

from mcp.server.mcpserver import Image, MCPServer

from ffmpeg_mcp import ff, vision, workspace

mcp = MCPServer(
    "ffmpeg-mcp",
    instructions=(
        "Video editing with ffmpeg. Every video lives in its own workspace. "
        "You cannot watch video: use the analysis tools to see frames and motion "
        "before deciding on cuts."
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
def motion_sheet(workspace_name: str, mode: str = "diff", start: float = 0, end: float | None = None,
                 cols: int = 4, rows: int = 4, path: str | None = None) -> list:
    """See movement as an image grid. Each cell summarizes the motion since the previous cell.
    diff: only moving pixels, bright = more motion (best for what moves and where). Static overlays stay dark.
    If the whole frame lights up, the camera is panning/zooming rather than an object moving.
    trail: long-exposure blur showing paths. vectors: codec motion arrows (direction; noisy on flat areas)."""
    ws = workspace.get(workspace_name)
    out = workspace.new_file(workspace_name, "analysis", f"motion_{mode}_{_span(start, end)}.jpg")
    return _with_image(vision.motion_sheet(_source(workspace_name, path), out, mode, start, end, cols, rows), ws)


@mcp.tool()
def motion_profile(workspace_name: str, start: float = 0, end: float | None = None,
                   interval: float = 0.5, path: str | None = None) -> dict:
    """Motion amount over time as numbers: find action peaks, still parts to cut or speed up, and where to look closer."""
    return vision.motion_profile(_source(workspace_name, path), start, end, interval)


@mcp.tool()
def scenes(workspace_name: str, threshold: float = 0.3, min_length: float = 0.5,
           cols: int = 4, path: str | None = None) -> list:
    """Detect hard cuts. Returns scene list plus an image of each scene's first frame (up to 24).
    Lower threshold (0.1-0.2) catches softer changes; higher (0.4+) only hard cuts.
    Fast pans and head turns in screen/VR/game recordings can register as cuts: check the image."""
    ws = workspace.get(workspace_name)
    src = _source(workspace_name, path)
    out = workspace.new_file(workspace_name, "analysis", "scenes.jpg")
    return _with_image(vision.scene_sheet(src, out, vision.scenes(src, threshold, min_length), cols), ws)


def main() -> None:
    parser = argparse.ArgumentParser(prog="ffmpeg-mcp")
    parser.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.http:
        mcp.run("streamable-http", host=args.host, port=args.port)
    else:
        mcp.run()


if __name__ == "__main__":
    main()

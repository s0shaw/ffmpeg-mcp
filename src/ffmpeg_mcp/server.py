import argparse

from mcp.server.mcpserver import MCPServer

from ffmpeg_mcp import workspace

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

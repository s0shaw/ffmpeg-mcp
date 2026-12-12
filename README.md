# ffmpeg-mcp

An MCP server that lets an LLM edit video with ffmpeg, in any MCP client: Claude Desktop, Claude Code,
Gemini CLI, ChatGPT and others.

Models cannot watch video, so the server turns video into things they read well:

- **Numbers for the whole video** (`motion_analysis`): hard cuts, camera pan/tilt/zoom/rotate with speeds,
  how much of the frame moves on its own, screen-fixed overlays. Computed from every frame at low resolution.
- **Images on demand**: timestamped frame grids (`contact_sheet`), motion views (`motion_sheet`: frame
  difference, motion trail, motion vectors) and one frame per shot (`scenes`).

Editing is `cut` (trim, reorder, speed, join), `add_text`, `crop`, and `export` with platform presets
(Shorts, TikTok, Reels, YouTube 1080p/4K, X, square) including motion-following `smart` vertical framing.
Editing guides per video type are served by the `guide` tool and as MCP prompts.

## Requirements

- ffmpeg and ffprobe on `PATH`
- Python 3.11+ and [uv](https://docs.astral.sh/uv/)

```sh
git clone <this repo> ffmpeg_mcp
cd ffmpeg_mcp
uv sync
```

## Workspaces

Every video gets its own folder with `source/`, `analysis/` and `output/`. Tools only accept paths inside
a workspace and never overwrite files.

| Variable | Default | |
|---|---|---|
| `FFMPEG_MCP_ROOT` | `~/ffmpeg-mcp-workspaces` | where workspaces live |
| `FFMPEG_MCP_FONT` | Arial / DejaVu Sans | `.ttf` used for timestamps and text |

## Clients

Replace `/path/to/ffmpeg_mcp` with the clone location (use forward slashes on Windows).

### Claude Desktop

`claude_desktop_config.json` (Windows: `%APPDATA%\Claude\`, macOS: `~/Library/Application Support/Claude/`):

```json
{
  "mcpServers": {
    "ffmpeg": {
      "command": "uv",
      "args": ["--directory", "/path/to/ffmpeg_mcp", "run", "ffmpeg-mcp"],
      "env": { "FFMPEG_MCP_ROOT": "/path/to/workspaces" }
    }
  }
}
```

### Claude Code

```sh
claude mcp add ffmpeg -e FFMPEG_MCP_ROOT=/path/to/workspaces -- uv --directory /path/to/ffmpeg_mcp run ffmpeg-mcp
```

### Gemini CLI

`~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "ffmpeg": {
      "command": "uv",
      "args": ["--directory", "/path/to/ffmpeg_mcp", "run", "ffmpeg-mcp"],
      "env": { "FFMPEG_MCP_ROOT": "/path/to/workspaces" }
    }
  }
}
```

### ChatGPT and other remote clients

ChatGPT connects to MCP servers over HTTPS from the internet, so the server runs in HTTP mode behind a tunnel.

1. Start a tunnel and note its host name, for example with cloudflared:
   `cloudflared tunnel --url http://localhost:8000` prints `https://<name>.trycloudflare.com`.
2. Start the server with that host:
   `uv run ffmpeg-mcp --http --port 8000 --public-host <name>.trycloudflare.com`
3. The server prints its public endpoint with a random path, `https://<name>.trycloudflare.com/mcp-<secret>`.
   Add it in ChatGPT as a custom MCP connector (developer mode) with no authentication.

**Security:** anyone who knows the endpoint can read and write files in your workspaces and run ffmpeg on
your machine. The random path is the only protection: do not share it, and stop the tunnel when you are done.

## Development

```sh
uv run pytest
```

Tests generate their own clips with ffmpeg. `docs/PLAN.md` has the roadmap.

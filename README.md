# ffmpeg-mcp

An MCP server that lets an LLM edit video with ffmpeg, in any MCP client: Claude Desktop, Claude Code,
Gemini CLI, ChatGPT and others.

Models cannot watch video, so the server turns video into things they read well:

- **Numbers for the whole video** (`motion_analysis`): hard cuts, camera pan/tilt/zoom/rotate with speeds,
  how much of the frame moves on its own, screen-fixed overlays, frozen or paused ranges. Computed from every
  frame at low resolution.
- **Numbers for the soundtrack** (`audio_analysis`): silences, quiet points between words or beats, accents
  (beats, hits) and a loudness curve. `waveform` draws it.
- **Images on demand**: timestamped frame grids (`contact_sheet`), motion views (`motion_sheet`: frame
  difference, motion trail, motion vectors) and one frame per shot (`scenes`).

Editing is `cut` (trim, reorder, speed, join), `add_text`, `crop`, and `export` with platform presets
(Shorts, TikTok, Reels, YouTube 1080p/4K, X, square). For vertical video, `smart` framing aims the crop at
faces, or at on-screen motion when there are none. Baked-in black bars are removed before framing.
Editing guides per video type are served by the `guide` tool and as MCP prompts.

## Requirements

- ffmpeg and ffprobe on `PATH`
- [uv](https://docs.astral.sh/uv/) (it fetches Python 3.11+ if needed)

No clone is needed: MCP clients can start the server straight from GitHub with
`uvx --from git+https://github.com/s0shaw/ffmpeg-mcp ffmpeg-mcp`. The first start downloads and builds it.
To work on the code instead:

```sh
git clone https://github.com/s0shaw/ffmpeg-mcp ffmpeg_mcp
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

### Claude Desktop

`claude_desktop_config.json` (Windows: `%APPDATA%\Claude\`, macOS: `~/Library/Application Support/Claude/`):

```json
{
  "mcpServers": {
    "ffmpeg": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/s0shaw/ffmpeg-mcp", "ffmpeg-mcp"],
      "env": { "FFMPEG_MCP_ROOT": "/path/to/workspaces" }
    }
  }
}
```

### Claude Code

```sh
claude mcp add ffmpeg -e FFMPEG_MCP_ROOT=/path/to/workspaces -- uvx --from git+https://github.com/s0shaw/ffmpeg-mcp ffmpeg-mcp
```

### Gemini CLI

`~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "ffmpeg": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/s0shaw/ffmpeg-mcp", "ffmpeg-mcp"],
      "env": { "FFMPEG_MCP_ROOT": "/path/to/workspaces" }
    }
  }
}
```

From a clone, use `"command": "uv"` with `"args": ["--directory", "/path/to/ffmpeg_mcp", "run", "ffmpeg-mcp"]`
(forward slashes on Windows). Use forward slashes in `FFMPEG_MCP_ROOT` too.

### ChatGPT and other remote clients

ChatGPT connects to MCP servers over HTTPS from the internet, so the server runs in HTTP mode behind a tunnel.

1. Start a tunnel and note its host name, for example with cloudflared:
   `cloudflared tunnel --url http://localhost:8000` prints `https://<name>.trycloudflare.com`.
2. Start the server with that host:
   `uvx --from git+https://github.com/s0shaw/ffmpeg-mcp ffmpeg-mcp --http --port 8000 --public-host <name>.trycloudflare.com`
3. The server prints its public endpoint with a random path, `https://<name>.trycloudflare.com/mcp-<secret>`.
   Add it in ChatGPT as a custom MCP connector (developer mode) with no authentication.

**Security:** anyone who knows the endpoint can read and write files in your workspaces and run ffmpeg on
your machine. The random path is the only protection: do not share it, and stop the tunnel when you are done.

## Limits

- Audio is read as levels only (silences, dips, accents, loudness): no speech recognition or tempo.
- `crop` and `smart` framing warn when the crop edge runs through burned-in subtitles or lyrics, but do not
  move to keep them; use `blur` for such videos.
- Where no faces are found (cartoons, games, VR), `smart` follows motion and can lose the subject during
  fast camera swings. The export warns about those shots; check them with `contact_sheet`.
- Tested end to end in Claude Code. The other client setups above are documented but not yet tried.

## Development

```sh
uv run pytest
```

Tests generate their own clips with ffmpeg. `docs/PLAN.md` has the roadmap.

## License

MIT, see `LICENSE`. Bundled models from [opencv_zoo](https://github.com/opencv/opencv_zoo): YuNet face
detection (MIT, `src/ffmpeg_mcp/models/LICENSE-yunet`) and PP-OCRv3 text detection (Apache-2.0,
`src/ffmpeg_mcp/models/LICENSE-ppocr`).

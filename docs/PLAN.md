# Plan

## Vision

An MCP server that lets any LLM client (Claude Desktop, Claude Code, ChatGPT, Gemini CLI)
edit video with ffmpeg. The model cannot watch video, so the server turns video into
things a vision model reads well: timestamped frame grids, motion maps and scene lists.
Platform presets handle the encoding details; per-video-type guides handle the creative side.

## Principles

- Portable: plain MCP tools, stdio and streamable HTTP. Guides are exposed as both MCP
  prompts and a tool, because not every client supports prompts.
- One workspace per video: `<root>/<name>/{source,analysis,output}`. Tools only take
  workspace-relative paths; nothing escapes the workspace, nothing is overwritten.
- Images go back as MCP image content plus their file path.
- Audio is read without models: silences, dips, accents, loudness, waveform. No speech recognition yet.

## Roadmap

Each item is a `feat/*` branch merged into `main` with atomic commits.

1. `feat/workspace`: create, list, inspect workspaces; safe path resolution.
2. `feat/probe`: ffprobe summary (duration, resolution, fps, codecs, rotation).
3. `feat/contact-sheet`: timestamped frame grid for a time range.
4. `feat/motion`: motion views: frame difference, motion vectors, motion trail.
5. `feat/scenes`: scene cut detection with timestamps.
   `feat/camera`: whole-video numeric pass at low resolution (12 fps, 192x108): cuts, camera
   pan/tilt/zoom/rotate, independent object motion, screen-fixed overlays. Images only on demand.
6. `feat/edit`: trim, concat, speed, crop, text overlay.
7. `feat/presets`: platform render presets (Shorts/Reels/TikTok, YouTube, square).
8. `feat/smart-crop`: horizontal to vertical reframing driven by motion.
9. `feat/guides`: video-type guides: screencast/tutorial, gaming highlight, visual montage.
10. `feat/clients`: setup docs for each client.

Done after v1: camera-compensated motion sheets, caption detection for crops, audio analysis.

Later: transcription, beat tracking with tempo.

import os
from pathlib import Path

CANDIDATES = (
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
)


def font_file() -> str:
    for candidate in (os.environ.get("FFMPEG_MCP_FONT"), *CANDIDATES):
        if candidate and Path(candidate).is_file():
            # drawtext option value: escape the drive colon, keep forward slashes
            return candidate.replace("\\", "/").replace(":", "\\:")
    raise FileNotFoundError("no font found for drawtext; set FFMPEG_MCP_FONT to a .ttf file")

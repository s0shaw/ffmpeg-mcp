import os
import re
import shutil
from pathlib import Path

SUBDIRS = ("source", "analysis", "output")


def root() -> Path:
    path = Path(os.environ.get("FFMPEG_MCP_ROOT", Path.home() / "ffmpeg-mcp-workspaces"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "video"


def unique(path: Path) -> Path:
    if not path.exists():
        return path
    n = 1
    while (candidate := path.with_name(f"{path.stem}-{n}{path.suffix}")).exists():
        n += 1
    return candidate


def create(source: str, name: str | None = None) -> Path:
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"source video not found: {src}")
    ws = unique(root() / _slug(name or src.stem))
    for sub in SUBDIRS:
        (ws / sub).mkdir(parents=True)
    dest = ws / "source" / src.name
    try:
        os.link(src, dest)
    except OSError:
        shutil.copy2(src, dest)
    return ws


def get(name: str) -> Path:
    ws = (root() / name).resolve()
    if ws.parent != root().resolve() or not ws.is_dir():
        raise FileNotFoundError(f"workspace not found: {name}")
    return ws


def resolve(name: str, rel: str) -> Path:
    ws = get(name)
    path = (ws / rel).resolve()
    if not path.is_relative_to(ws):
        raise ValueError(f"path escapes workspace: {rel}")
    return path


def new_file(name: str, sub: str, filename: str) -> Path:
    if sub not in SUBDIRS[1:]:
        raise ValueError(f"outputs go to analysis or output, not {sub}")
    return unique(resolve(name, f"{sub}/{Path(filename).name}"))


def list_all() -> list[str]:
    return sorted(p.name for p in root().iterdir() if p.is_dir())


def files(name: str) -> dict[str, list[str]]:
    ws = get(name)
    return {sub: sorted(p.name for p in (ws / sub).iterdir()) for sub in SUBDIRS}


def main_source(name: str) -> str:
    sources = files(name)["source"]
    if not sources:
        raise FileNotFoundError(f"workspace {name} has no source video")
    return f"source/{sources[0]}"

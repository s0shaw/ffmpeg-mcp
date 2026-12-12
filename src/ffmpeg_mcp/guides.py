from importlib.resources import files

_DIR = files("ffmpeg_mcp") / "guides"


def names() -> list[str]:
    return sorted(p.name.removesuffix(".md") for p in _DIR.iterdir() if p.name.endswith(".md"))


def read(name: str) -> str:
    if name not in names():
        raise ValueError(f"unknown guide {name!r}; available: {', '.join(names())}")
    return (_DIR / f"{name}.md").read_text(encoding="utf-8")


def summary(name: str) -> str:
    return read(name).splitlines()[0].removeprefix("# ")

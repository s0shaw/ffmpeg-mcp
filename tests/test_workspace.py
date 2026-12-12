import pytest

from ffmpeg_mcp import workspace


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("FFMPEG_MCP_ROOT", str(tmp_path / "ws"))
    return tmp_path


def make_source(root, name="My Clip.mp4"):
    src = root / name
    src.write_bytes(b"video")
    return src


def test_create_layout_and_unique_name(root):
    src = make_source(root)
    first = workspace.create(str(src))
    second = workspace.create(str(src))
    assert first.name == "my-clip" and second.name == "my-clip-1"
    assert workspace.files("my-clip") == {"source": ["My Clip.mp4"], "analysis": [], "output": []}
    assert workspace.main_source("my-clip") == "source/My Clip.mp4"
    assert workspace.list_all() == ["my-clip", "my-clip-1"]


def test_missing_source(root):
    with pytest.raises(FileNotFoundError):
        workspace.create(str(root / "nope.mp4"))


def test_paths_stay_inside(root):
    workspace.create(str(make_source(root)))
    with pytest.raises(ValueError):
        workspace.resolve("my-clip", "../../secret.txt")
    with pytest.raises(FileNotFoundError):
        workspace.get("..")


def test_new_file_never_overwrites(root):
    workspace.create(str(make_source(root)))
    first = workspace.new_file("my-clip", "output", "cut.mp4")
    first.write_bytes(b"x")
    assert workspace.new_file("my-clip", "output", "cut.mp4").name == "cut-1.mp4"
    with pytest.raises(ValueError):
        workspace.new_file("my-clip", "source", "x.mp4")

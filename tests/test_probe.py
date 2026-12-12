import pytest

from ffmpeg_mcp import ff, workspace


def test_probe(ws):
    info = ff.probe(workspace.resolve(ws, workspace.main_source(ws)))
    assert abs(info["duration"] - 6) < 0.1
    assert info["video"]["width"] == 640 and info["video"]["aspect"] == "16:9"
    assert info["video"]["fps"] == 30
    assert info["audio"]["codec"] == "aac"


def test_probe_error(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(ff.FFmpegError):
        ff.probe(bad)

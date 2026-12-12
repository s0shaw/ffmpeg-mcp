import subprocess

import pytest

from ffmpeg_mcp import workspace


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory):
    """6s 640x360@30: 3s moving test pattern, hard cut, 3s static red."""
    path = tmp_path_factory.mktemp("media") / "sample.mp4"
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=3",
        "-f", "lavfi", "-i", "color=red:s=640x360:r=30:d=3",
        "-f", "lavfi", "-i", "sine=f=440:d=6",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]",
        "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(path),
    ], check=True)
    return path


@pytest.fixture
def ws(tmp_path, monkeypatch, sample_video):
    monkeypatch.setenv("FFMPEG_MCP_ROOT", str(tmp_path / "ws"))
    return workspace.create(str(sample_video)).name

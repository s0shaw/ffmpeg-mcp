import subprocess

import pytest

from ffmpeg_mcp import audio


@pytest.fixture
def speechlike(tmp_path):
    """Tone bursts: 0-1 s tone, 1-1.6 s silence, 1.6-3 s tone, 3-3.2 s gap, 3.2-4 s tone, over black video."""
    path = tmp_path / "bursts.mp4"
    volume = "volume='if(between(t,1,1.6)+between(t,3,3.2),0,1)':eval=frame"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x240:d=4",
                    "-f", "lavfi", "-i", "sine=f=330:d=4", "-af", volume, "-shortest",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)], check=True)
    return path


def test_silences_quiet_points_and_accents(speechlike):
    result = audio.analyze(speechlike)
    assert any(abs(a - 1) < 0.1 and abs(b - 1.6) < 0.1 for a, b in result["silences"])
    assert any(3 <= t <= 3.2 for t in result["quiet_points"])
    assert any(abs(t - 1.6) < 0.15 for t in result["accents"]) and any(abs(t - 3.2) < 0.15 for t in result["accents"])


def test_waveform(speechlike, tmp_path):
    out = tmp_path / "wave.jpg"
    info = audio.waveform(speechlike, out)
    assert out.stat().st_size > 0 and info["end"] == pytest.approx(4, abs=0.1)


def test_no_audio_track(tmp_path):
    path = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x240:d=1",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    with pytest.raises(ValueError):
        audio.analyze(path)

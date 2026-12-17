import subprocess

import pytest

import numpy as np

from ffmpeg_mcp import camera, edit, ff, workspace


@pytest.fixture
def silent(tmp_path):
    path = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=2",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def test_cut_speed_and_mixed_sources(ws, silent):
    src = workspace.resolve(ws, workspace.main_source(ws))
    out = workspace.new_file(ws, "output", "cut.mp4")
    result = edit.cut([
        {"src": src, "start": 1, "end": 2, "speed": 2},
        {"src": silent, "start": 0, "end": 1},
        {"src": src, "start": 4, "end": 5, "speed": 0.5},
    ], out)
    info = ff.probe(out)
    assert result["duration"] == 3.5 and abs(info["duration"] - 3.5) < 0.02
    assert (info["video"]["width"], info["video"]["height"], info["video"]["fps"]) == (640, 360, 30)
    assert info["audio"] is not None


def test_cut_rejects_bad_range(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    with pytest.raises(ValueError):
        edit.cut([{"src": src, "start": 3, "end": 2}], workspace.new_file(ws, "output", "x.mp4"))


def test_add_text_and_crop(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    text = workspace.new_file(ws, "analysis", "title.txt")
    text.write_text("Hello: it's 100% \"quoted\"", encoding="utf-8")
    out = workspace.new_file(ws, "output", "text.mp4")
    edit.add_text(src, out, text, start=1, end=3, position="top")
    assert abs(ff.probe(out)["duration"] - 6) < 0.15

    def frame(path, t):
        return next(camera.frames(path, t, t + 0.2))[0]

    assert np.abs(frame(out, 2) - frame(src, 2)).mean() > 1
    assert np.abs(frame(out, 4.5) - frame(src, 4.5)).mean() < 1
    cropped = workspace.new_file(ws, "output", "crop.mp4")
    assert edit.crop(src, cropped, 100, 0, 203, 360)["size"] == "202x360"
    assert ff.probe(cropped)["video"]["width"] == 202
    with pytest.raises(ValueError):
        edit.crop(src, cropped, 500, 0, 200, 360)

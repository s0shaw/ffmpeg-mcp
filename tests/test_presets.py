import pytest

from ffmpeg_mcp import ff, presets, workspace


@pytest.mark.parametrize("preset,framing,size", [
    ("shorts", "blur", (1080, 1920)),
    ("reels", "crop", (1080, 1920)),
    ("square", "fit", (1080, 1080)),
    ("youtube_1080", "crop", (1920, 1080)),
])
def test_export(ws, preset, framing, size):
    src = workspace.resolve(ws, workspace.main_source(ws))
    out = workspace.new_file(ws, "output", f"{preset}.mp4")
    result = presets.export(src, out, preset, framing="auto" if preset == "youtube_1080" else framing, focus_x=0.2)
    assert result["framing"] == framing
    info = ff.probe(out)
    assert (info["video"]["width"], info["video"]["height"]) == size
    assert info["video"]["fps"] == 30 and info["audio"]["sample_rate"] == "48000"
    assert any("upscaled" in w for w in result["warnings"])


def test_bad_arguments(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    out = workspace.new_file(ws, "output", "x.mp4")
    for kwargs in ({"preset": "myspace"}, {"preset": "shorts", "framing": "zoom"}, {"preset": "shorts", "focus_x": 2}):
        with pytest.raises(ValueError):
            presets.export(src, out, **kwargs)

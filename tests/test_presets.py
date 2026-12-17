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


def test_letterbox_is_removed(tmp_path):
    import subprocess
    src = tmp_path / "letterbox.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x536:r=30:d=2",
                    "-vf", "pad=1280:720:0:92", "-pix_fmt", "yuv420p", str(src)], check=True)
    w, h, x, y = ff.content_box(src)
    assert (w, x) == (1280, 0) and 92 <= y <= 96 and h == 720 - 2 * y
    result = presets.export(src, tmp_path / "out.mp4", "youtube_1080", framing="crop")
    assert "removed_black_bars" in result
    assert ff.content_box(tmp_path / "out.mp4") is None


def test_blur_zoom_and_overlay(ws):
    from ffmpeg_mcp import edit
    src = workspace.resolve(ws, workspace.main_source(ws))
    text_file = workspace.new_file(ws, "analysis", "title.txt")
    text_file.write_text("Hook", encoding="utf-8")
    out = workspace.new_file(ws, "output", "zoomed.mp4")
    result = presets.export(src, out, "shorts", framing="blur", blur_zoom=1.5,
                            overlay=edit.drawtext(text_file, 0, 2, "top", 0.07))
    assert (ff.probe(out)["video"]["width"], ff.probe(out)["video"]["height"]) == (1080, 1920)
    assert result["framing"] == "blur"
    with pytest.raises(ValueError):
        presets.export(src, out, "shorts", framing="blur", blur_zoom=3)

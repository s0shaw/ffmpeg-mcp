import subprocess

from ffmpeg_mcp import fonts, presets, text


def test_cut_by_ignores_text_wholly_outside():
    caption, corner = (0.3, 0.45, 0.7, 0.55), (0.85, 0.9, 0.97, 0.95)
    assert text.cut_by([caption], 0.34, 0.66)
    assert not text.cut_by([corner], 0.34, 0.66)
    assert not text.cut_by([caption], 0.0, 1.0)
    assert text.cut_by([(0.34, 0.47, 0.65, 0.53)], 0.342, 0.658)  # sy lyric grazing a 9:16 crop


def test_captions_need_center_and_steady_height():
    lyric = (0.3, 0.47, 0.7, 0.53)
    shirt = (0.1, 0.6, 0.3, 0.7)
    found = [(0.5, [lyric, shirt]), (1.5, [(0.35, 0.47, 0.65, 0.53)]), (2.5, [(0.4, 0.2, 0.6, 0.25)])]
    kept = text.captions(found)
    assert kept[0][1] == [lyric] and len(kept[1][1]) == 1 and kept[2][1] == []


def test_export_warns_when_crop_cuts_a_subtitle(tmp_path):
    src = tmp_path / "subtitle.mp4"
    font = str(fonts.font_file()).replace("\\", "/").replace(":", "\\:")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=0x336699:s=1280x720:d=3",
                    "-vf", f"drawtext=fontfile='{font}':text='SUBTITLES ACROSS THE FRAME':fontsize=56:"
                           "fontcolor=white:x=(w-text_w)/2:y=h*0.8",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    result = presets.export(src, tmp_path / "out.mp4", "shorts", framing="crop")
    assert any("on-screen text" in w for w in result["warnings"])


def test_words_join_into_lines():
    words = [(0.6, 0.8, 0.68, 0.86), (0.17, 0.79, 0.4, 0.86), (0.42, 0.8, 0.58, 0.86), (0.1, 0.2, 0.2, 0.25)]
    assert text.lines(words) == [(0.1, 0.2, 0.2, 0.25), (0.17, 0.79, 0.68, 0.86)]

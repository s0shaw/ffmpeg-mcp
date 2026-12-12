import subprocess

import pytest

from ffmpeg_mcp import camera, workspace


def make_pan(path, panel_width=0):
    """3s pan right at 15% of frame width per second, then 2s still. Optional static panel on the left."""
    pan = "crop=1280:720:x='t*192':y=180,trim=duration=3,setpts=PTS-STARTPTS"
    still = "crop=1280:720:576:180,trim=duration=2,setpts=PTS-STARTPTS"
    graph = f"[0]split=3[a][b][c];[a]{pan}[pan];[b]{still}[still];[pan][still]concat=n=2:v=1[v]"
    if panel_width:
        graph += f";[c]crop={panel_width}:720:200:100,trim=duration=5,setpts=PTS-STARTPTS[p];[v][p]overlay=0:0[out]"
    else:
        graph += ";[c]nullsink;[v]null[out]"
    still_image = path.with_suffix(".png")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=1920x1080",
                    "-frames:v", "1", str(still_image)], check=True)
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30", "-t", "5", "-i", str(still_image),
        "-filter_complex", graph, "-map", "[out]", "-r", "30", "-pix_fmt", "yuv420p", str(path),
    ], check=True)
    return path


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    folder = tmp_path_factory.mktemp("camera")
    return {w: make_pan(folder / f"pan_{w}.mp4", w) for w in (0, 400)}


@pytest.mark.parametrize("panel", [0, 400])
def test_pan_then_still(media, panel):
    result = camera.analyze(media[panel])
    pan = result["segments"][0]
    assert pan["camera"] == "pan right" and pan["end"] >= 2.5
    assert 12 <= pan["speed"]["pan_x"] <= 17 and abs(pan["speed"]["zoom"]) < 2
    assert result["segments"][-1]["camera"] == "static"
    assert result["cuts"] == []


def test_hard_cut(ws):
    result = camera.analyze(workspace.resolve(ws, workspace.main_source(ws)))
    assert len(result["cuts"]) == 1 and abs(result["cuts"][0] - 3) < 0.1

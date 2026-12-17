import subprocess

import numpy as np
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


def test_shaky_single_shot_has_no_cuts(tmp_path):
    """Handheld chaos: one scene, the frame jumps far and blurs every frame. The camera model fails, no cut."""
    still_image = tmp_path / "bg.png"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=1920x1080",
                    "-frames:v", "1", str(still_image)], check=True)
    clip = tmp_path / "shaky.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30", "-t", "3",
                    "-i", str(still_image), "-vf",
                    "crop=1280:720:x='320+300*sin(n*1.7)':y='180+150*cos(n*2.3)',boxblur=6",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    result = camera.analyze(clip)
    assert result["cuts"] == []
    assert camera.focus_track(clip, 0.32)[0]["end"] >= 2.9


def test_focus_follows_motion(tmp_path):
    """Still background, a moving box on the right for 3s, hard cut, then on the left."""
    still_image = tmp_path / "bg.png"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=1280x720",
                    "-frames:v", "1", str(still_image)], check=True)
    clip = tmp_path / "box.mp4"
    box = "[1]format=yuv420p[box]"
    graph = (f"{box};[box]split[b1][b2];"
             "[0]crop=1280:720:0:0,split[bg1][bg2];"
             "[bg1][b1]overlay=x='1000+60*sin(t*4)':y='300+60*cos(t*4)',trim=duration=3[s1];"
             "[bg2]hflip,hue=h=120[bgf];[bgf][b2]overlay=x='150+60*sin(t*4)':y='300+60*cos(t*4)',trim=duration=3,"
             "setpts=PTS-STARTPTS[s2];[s1][s2]concat=n=2:v=1[out]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30", "-t", "3",
                    "-i", str(still_image), "-f", "lavfi", "-i", "testsrc2=s=120x120:r=30:d=3",
                    "-filter_complex", graph, "-map", "[out]", "-pix_fmt", "yuv420p", str(clip)], check=True)
    shots = camera.focus_track(clip, 0.32)
    assert len(shots) == 2
    assert shots[0]["keys"][0][1] > 0.7 and shots[1]["keys"][0][1] < 0.3
    expr = camera.focus_expression(shots)
    assert expr.startswith("if(lt(t,") and expr.count("if(") == len(shots) - 1


def test_smart_export(media):
    from ffmpeg_mcp import ff, presets
    out = media[0].with_name("smart.mp4")
    result = presets.export(media[0], out, "shorts", framing="smart")
    assert result["framing"] == "smart" and result["focus_track"]
    assert (ff.probe(out)["video"]["width"], ff.probe(out)["video"]["height"]) == (1080, 1920)


def test_frozen_frames_are_reported(tmp_path):
    path = tmp_path / "freeze.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4",
                    "-vf", "trim=0:1.5,tpad=stop_mode=clone:stop_duration=1", "-pix_fmt", "yuv420p", str(path)],
                   check=True)
    still = camera.analyze(path)["still"]
    assert len(still) == 1 and abs(still[0][0] - 1.5) < 0.15 and abs(still[0][1] - 2.5) < 0.15


def test_labels_name_dominant_moves_and_merge_drift():
    assert camera._camera_label(10, 2, 0, 0) == "pan right"
    assert camera._camera_label(10, -6, 0, 0) == "pan right + tilt up"
    assert camera._same_move("pan left", "pan left + tilt up")
    assert not camera._same_move("static", "pan left")


def test_fast_motion_color_change_is_not_a_cut():
    def pair(diff, hist, match=0.05):
        return {"diff": diff, "hist": hist, "match": match}
    calm = [pair(4, 0.01, 0.6)] * 3
    whip = [pair(26, 0.28), pair(20, 0.14), pair(15.5, 0.10), pair(18, 0.04)]
    real = [pair(16.5, 0.05), pair(41, 0.28), pair(16, 0.03)]
    assert camera._cuts(calm + whip + calm) == []
    assert camera._cuts(calm + real + calm) == [real[1]]


def test_face_focus_prefers_big_faces_and_flags_crowds():
    samples = [(t, [(0.2, 0.15), (0.8, 0.05)]) for t in range(4)]
    focus, outside = camera._face_focus(samples, 0.32)
    center = focus * (1 - 0.32) + 0.16
    assert abs(center - 0.2) < 0.1 and not outside
    _, outside = camera._face_focus([(t, [(0.1, 0.15), (0.9, 0.15)]) for t in range(4)], 0.32)
    assert outside
    assert camera._face_focus([(t, []) for t in range(4)], 0.32) is None


def test_face_detector_loads(media):
    from ffmpeg_mcp import faces
    found = faces.detect(media[0], 0, 1)
    assert len(found) == 2 and all(isinstance(f, list) for _, f in found)


def test_stable_diff_takes_camera_motion_out(media):
    """A pure pan lights up the raw difference but stays dark once the camera is taken out."""
    images, unreadable = camera.stable_diff(media[0], 0, 2.5, 2, 320, 180)
    assert unreadable == [] and max(float(i.mean()) for i in images) < 25
    frames = list(camera._gray(media[0], 0, 2.5, 320, 180))
    raw = [float(np.abs(a - b).mean()) for a, b in zip(frames, frames[1:])]
    assert sum(raw) / len(raw) > 5

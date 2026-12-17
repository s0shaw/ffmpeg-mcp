from ffmpeg_mcp import vision, workspace


def test_contact_sheet(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    out = workspace.new_file(ws, "analysis", "sheet.jpg")
    info = vision.contact_sheet(src, out, start=1, end=5, cols=3, rows=2)
    assert out.stat().st_size > 0
    assert info["frames"] == 6 and info["every_seconds"] == round(4 / 6, 3)


def test_motion_sheets(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    for mode in vision.MOTION_MODES:
        out = workspace.new_file(ws, "analysis", f"{mode}.jpg")
        info = vision.motion_sheet(src, out, mode, cols=2, rows=2)
        assert out.stat().st_size > 0 and info["frames"] == 4
        assert mode == "stable" or info["window_frames"] == 45


def test_scene_sheet(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    found = [{"start": 0, "end": 3}, {"start": 3, "end": 6}]
    out = workspace.new_file(ws, "analysis", "scenes.jpg")
    assert vision.scene_sheet(src, out, found)["shown"] == 2 and out.stat().st_size > 0


def test_vertical_sheet_stays_within_budget(ws, tmp_path):
    import subprocess
    from ffmpeg_mcp import ff
    vertical = tmp_path / "vertical.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=2",
                    "-pix_fmt", "yuv420p", str(vertical)], check=True)
    out = tmp_path / "sheet.jpg"
    vision.contact_sheet(vertical, out, cols=4, rows=4)
    video = ff.probe(out)["video"]
    assert video["width"] <= vision.SHEET_WIDTH and video["height"] <= vision.SHEET_WIDTH

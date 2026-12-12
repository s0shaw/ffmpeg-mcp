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
        assert out.stat().st_size > 0 and info["window_frames"] == 45


def test_scene_sheet(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    found = [{"start": 0, "end": 3}, {"start": 3, "end": 6}]
    out = workspace.new_file(ws, "analysis", "scenes.jpg")
    assert vision.scene_sheet(src, out, found)["shown"] == 2 and out.stat().st_size > 0

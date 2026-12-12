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


def test_motion_profile_finds_still_half(ws):
    profile = vision.motion_profile(workspace.resolve(ws, workspace.main_source(ws)), interval=1)
    moving = [p["motion"] for p in profile["curve"] if p["t"] < 3]
    still = [p["motion"] for p in profile["curve"] if p["t"] >= 4]
    assert min(moving) > 1 and max(still) < 0.3
    assert profile["peaks"][0]["t"] < 3

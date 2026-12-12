from ffmpeg_mcp import vision, workspace


def test_contact_sheet(ws):
    src = workspace.resolve(ws, workspace.main_source(ws))
    out = workspace.new_file(ws, "analysis", "sheet.jpg")
    info = vision.contact_sheet(src, out, start=1, end=5, cols=3, rows=2)
    assert out.stat().st_size > 0
    assert info["frames"] == 6 and info["every_seconds"] == round(4 / 6, 3)

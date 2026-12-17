import subprocess
from pathlib import Path

import cv2
import numpy as np

from ffmpeg_mcp import ff

# PP-OCRv3 text detector from opencv_zoo, Apache-2.0 (models/LICENSE-ppocr)
MODEL = Path(__file__).parent / "models" / "text_detection_en_ppocrv3_2023may_int8.onnx"
WIDTH = 640
RATE = 1


def detect(src: Path, start: float, end: float) -> list[tuple[float, list[tuple[float, float, float, float]]]]:
    """Text boxes at RATE fps: (time, [(x0, y0, x1, y1) as fractions of the frame]), inside any black bars."""
    video = ff.probe(src)["video"]
    box = ff.content_box(src)
    w, h = box[:2] if box else (video["width"], video["height"])
    height = max(32, round(h * WIDTH / w / 32) * 32)  # the model needs multiples of 32
    unboxed = f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}," if box else ""
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(start), "-t", str(end - start), "-i", str(src),
         "-an", "-vf", f"{unboxed}fps={RATE},scale={WIDTH}:{height}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        capture_output=True,
    ).stdout
    size = WIDTH * height * 3
    model = cv2.dnn_TextDetectionModel_DB(cv2.dnn.readNet(str(MODEL)))
    model.setBinaryThreshold(0.3)
    model.setPolygonThreshold(0.5)
    model.setUnclipRatio(2.0)
    model.setMaxCandidates(200)
    model.setInputParams(1 / 255, (WIDTH, height), (123.675, 116.28, 103.53), True)
    model.setInputScale(1 / 255 / np.array([0.229, 0.224, 0.225]))
    found = []
    for i in range(len(raw) // size):
        frame = np.frombuffer(raw, np.uint8, size, i * size).reshape(height, WIDTH, 3)
        polygons, _ = model.detect(frame)
        boxes = []
        for poly in polygons:
            pts = np.asarray(poly, np.float32)
            x0, y0 = pts.min(0)
            x1, y1 = pts.max(0)
            boxes.append((float(x0 / WIDTH), float(y0 / height), float(x1 / WIDTH), float(y1 / height)))
        found.append((start + (i + 0.5) / RATE, boxes))
    return found


EDGE = 0.005
CAPTION_CENTER, CAPTION_WIDTH, CAPTION_DRIFT = 0.1, 0.12, 0.03


LINE_GAP = 0.05


def lines(boxes: list) -> list:
    """Joins word boxes on one line: the detector often splits a subtitle into words."""
    merged = []
    for b in sorted(boxes):
        last = merged[-1] if merged else None
        if last and abs((b[1] + b[3]) / 2 - (last[1] + last[3]) / 2) <= CAPTION_DRIFT and b[0] - last[2] <= LINE_GAP:
            merged[-1] = (last[0], min(last[1], b[1]), max(last[2], b[2]), max(last[3], b[3]))
        else:
            merged.append(b)
    return merged


def _caption_like(box) -> bool:
    x0, _, x1, _ = box
    return abs((x0 + x1) / 2 - 0.5) <= CAPTION_CENTER and x1 - x0 >= CAPTION_WIDTH


def captions(found: list) -> list[tuple[float, list]]:
    """Keeps subtitle-like boxes: centered, wide, and at the same height in a neighboring sample.
    Text on shirts and props moves with the scene or sits off-center; captions and lyrics stay put."""
    rows = [[b for b in lines(boxes) if _caption_like(b)] for _, boxes in found]
    kept = []
    for i, (t, _) in enumerate(found):
        # two samples each way: the detector sometimes misses a lyric over a busy background for one sample
        near = [b for j in (i - 2, i - 1, i + 1, i + 2) if 0 <= j < len(rows) for b in rows[j]]
        kept.append((t, [b for b in rows[i]
                         if any(abs((b[1] + b[3]) / 2 - (n[1] + n[3]) / 2) <= CAPTION_DRIFT for n in near)]))
    return kept


def cut_by(boxes: list[tuple[float, float, float, float]], x0: float, x1: float, y0: float = 0, y1: float = 1) -> bool:
    """True when a crop edge runs through or grazes a text box. Text wholly outside (corner watermarks) does not
    count. Detector boxes hug the glyphs, so an edge within EDGE of a box already clips letters."""
    def crosses(lo, hi, edge):
        return 0 < edge < 1 and lo - EDGE < edge < hi + EDGE
    return any(crosses(bx0, bx1, x0) or crosses(bx0, bx1, x1) or crosses(by0, by1, y0) or crosses(by0, by1, y1)
               for bx0, by0, bx1, by1 in boxes)

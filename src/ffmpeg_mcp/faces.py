import subprocess
from pathlib import Path

import cv2
import numpy as np

from ffmpeg_mcp import ff

# YuNet from opencv_zoo, MIT license (models/LICENSE-yunet)
MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
WIDTH = 640
RATE = 2
MIN_SCORE = 0.6

cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)


def detect(src: Path, start: float, end: float) -> list[tuple[float, list[tuple[float, float]]]]:
    """Faces at RATE fps: (time, [(center x as a fraction of width, face width fraction)]), inside any black bars."""
    video = ff.probe(src)["video"]
    box = ff.content_box(src)
    w, h = box[:2] if box else (video["width"], video["height"])
    height = max(2, round(h * WIDTH / w / 2) * 2)
    unboxed = f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}," if box else ""
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(start), "-t", str(end - start), "-i", str(src),
         "-an", "-vf", f"{unboxed}fps={RATE},scale={WIDTH}:{height}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        capture_output=True,
    ).stdout
    frames = np.frombuffer(raw, np.uint8)[: len(raw) // (WIDTH * height * 3) * WIDTH * height * 3]
    detector = cv2.FaceDetectorYN.create(str(MODEL), "", (WIDTH, height), MIN_SCORE, 0.3, 5000)
    found = []
    for i, frame in enumerate(frames.reshape(-1, height, WIDTH, 3)):
        _, faces = detector.detect(frame)
        found.append((start + (i + 0.5) / RATE,
                      [] if faces is None else [(float((f[0] + f[2] / 2) / WIDTH), float(f[2] / WIDTH)) for f in faces]))
    return found

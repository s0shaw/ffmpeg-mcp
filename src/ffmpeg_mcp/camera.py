import subprocess
from pathlib import Path

import numpy as np

from ffmpeg_mcp import ff

W, H, B = 192, 108, 24
STEP = B // 2
RATE = 12
_ys, _xs = np.mgrid[0:H - B + 1:STEP, 0:W - B + 1:STEP]
CENTERS = np.stack([_xs.ravel() + B / 2 - W / 2, _ys.ravel() + B / 2 - H / 2], 1).astype(np.float32)
NB = len(CENTERS)
COLUMN = (_xs.ravel() // STEP).astype(int)
COLUMN_X = (np.unique(_xs) + B / 2) / W
WINDOW = np.outer(np.hanning(B), np.hanning(B)).astype(np.float32)
# block shift = translation + zoom * offset + rotation * perpendicular(offset)
MODEL = np.zeros((2 * NB, 4), np.float32)
MODEL[0::2, 0] = 1
MODEL[0::2, 2] = CENTERS[:, 0]
MODEL[0::2, 3] = -CENTERS[:, 1]
MODEL[1::2, 1] = 1
MODEL[1::2, 2] = CENTERS[:, 1]
MODEL[1::2, 3] = CENTERS[:, 0]


def _hist(yuv: np.ndarray) -> np.ndarray:
    """64-bin RGB histogram (4 levels per channel). Moves with content, not with camera motion."""
    c, d, e = yuv[0] - 16, yuv[1] - 128, yuv[2] - 128
    rgb = np.stack([1.164 * c + 1.596 * e, 1.164 * c - 0.392 * d - 0.813 * e, 1.164 * c + 2.017 * d])
    q = (np.clip(rgb, 0, 255) // 64).astype(int).clip(0, 3)
    h = np.bincount((q[0] * 16 + q[1] * 4 + q[2]).ravel(), minlength=64).astype(np.float32)
    return h / h.sum()


def frames(src: Path, start: float, end: float):
    """Yields (gray image, color histogram) at RATE fps, measured inside any black bars."""
    box = ff.content_box(src)
    unboxed = f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}," if box else ""
    proc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(start), "-t", str(end - start), "-i", str(src),
         "-an", "-vf", f"{unboxed}fps={RATE},scale={W}:{H}:flags=area,format=yuv444p", "-f", "rawvideo", "-"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    size = 3 * W * H
    count = 0
    while len(chunk := proc.stdout.read(size)) == size:
        count += 1
        yuv = np.frombuffer(chunk, np.uint8).reshape(3, H, W).astype(np.float32)
        yield yuv[0], _hist(yuv)
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0 and not count:
        raise ff.FFmpegError(err.strip()[-2000:])


def blocks(img: np.ndarray) -> np.ndarray:
    return np.lib.stride_tricks.sliding_window_view(img, (B, B))[::STEP, ::STEP].reshape(-1, B, B)


def _subpixel(c0, before, after):
    den = before - 2 * c0 + after
    safe = np.where(np.abs(den) > 1e-6, den, 1)
    return np.where(np.abs(den) > 1e-6, np.clip((before - after) / (2 * safe), -0.5, 0.5), 0)


def shifts(a: np.ndarray, b: np.ndarray):
    """Phase correlation per block: shift vectors, peak strength, texture."""
    fa = np.fft.fft2((a - a.mean((1, 2), keepdims=True)) * WINDOW)
    fb = np.fft.fft2((b - b.mean((1, 2), keepdims=True)) * WINDOW)
    cross = fb * np.conj(fa)
    corr = np.fft.ifft2(cross / (np.abs(cross) + 1e-6)).real
    flat = corr.reshape(len(corr), -1)
    dy, dx = np.unravel_index(flat.argmax(1), (B, B))
    n = np.arange(len(corr))
    c0 = corr[n, dy, dx]
    fx = _subpixel(c0, corr[n, dy, (dx - 1) % B], corr[n, dy, (dx + 1) % B])
    fy = _subpixel(c0, corr[n, (dy - 1) % B, dx], corr[n, (dy + 1) % B, dx])
    vec = np.stack([np.where(dx > B // 2, dx - B, dx) + fx, np.where(dy > B // 2, dy - B, dy) + fy], 1)
    return vec.astype(np.float32), c0, a.std((1, 2))


_rng = np.random.default_rng(0)


def fit(vec: np.ndarray, ok: np.ndarray, thresh: float = 0.35, hypotheses: int = 64):
    """RANSAC similarity fit, so static overlays and moving objects don't bend the camera estimate."""
    idx = np.flatnonzero(ok)
    if len(idx) < 4:
        return None, np.zeros(NB, bool)
    v = vec.reshape(-1)
    pairs = _rng.choice(idx, size=(hypotheses, 2))
    pairs = pairs[pairs[:, 0] != pairs[:, 1]]
    rows = np.stack([np.concatenate([MODEL[2 * a:2 * a + 2], MODEL[2 * b:2 * b + 2]]) for a, b in pairs])
    rhs = np.stack([np.concatenate([v[2 * a:2 * a + 2], v[2 * b:2 * b + 2]]) for a, b in pairs])
    solvable = np.abs(np.linalg.det(rows)) > 1e-3
    candidates = [np.linalg.solve(rows[solvable], rhs[solvable][..., None])[..., 0], np.zeros((1, 4), np.float32)]
    translations = np.zeros((len(idx), 4), np.float32)
    translations[:, :2] = vec[idx]
    candidates.append(translations)
    sols = np.concatenate(candidates)
    residual = np.abs(sols @ MODEL.T - v).reshape(len(sols), NB, 2).max(2)
    inliers = ok & (residual[((residual < thresh) & ok).sum(1).argmax()] < thresh)
    for _ in range(2):
        w = np.repeat(inliers, 2)
        sol, *_ = np.linalg.lstsq(MODEL[w], v[w], rcond=None)
        inliers = ok & (np.abs(MODEL @ sol - v).reshape(NB, 2).max(1) < thresh)
    return sol, inliers


def measure(prev_img, img, prev_blocks, cur_blocks) -> dict:
    vec, peak, texture = shifts(prev_blocks, cur_blocks)
    ok = (texture > 4) & (peak > 0.15)
    sol, inliers = fit(vec, ok)
    size = np.abs(vec).max(1)
    result = {
        "diff": float(np.abs(img - prev_img).mean()),
        "match": float(inliers.sum() / max(ok.sum(), 1)) if sol is not None else 0.0,
        "objects": float((ok & ~inliers & (size > 0.5)).mean()),
        "fixed": float((ok & ~inliers & (size < 0.2)).mean()),
        "object_columns": np.bincount(COLUMN, weights=(ok & ~inliers & (size > 0.5)) * size, minlength=len(COLUMN_X)),
        "camera": None,
        "sol": sol,
    }
    if sol is not None:
        result["camera"] = [-sol[0] * RATE / W * 100, -sol[1] * RATE / H * 100,
                            sol[2] * RATE * 100, float(np.degrees(sol[3])) * RATE]
    return result


def measure_all(src: Path, start: float, end: float) -> list[dict]:
    out = []
    prev = prev_blocks = None
    for i, (img, hist) in enumerate(frames(src, start, end)):
        cur_blocks = blocks(img)
        if prev is not None:
            out.append({"t": start + (i - 0.5) / RATE, **measure(prev, img, prev_blocks, cur_blocks),
                        "hist": float(np.abs(hist - prev_hist).sum() / 2)})
        prev, prev_blocks, prev_hist = img, cur_blocks, hist
    return out


LABEL_PARTS = (("pan right", "pan left", 1.5), ("tilt down", "tilt up", 1.5),
               ("zoom in", "zoom out", 1.5), ("rotate cw", "rotate ccw", 1))


def _camera_label(*values: float) -> str:
    """Names the dominant moves only: a part a third as strong as the main one is jitter, not a move."""
    scores = [abs(v) / limit for v, (_, _, limit) in zip(values, LABEL_PARTS)]
    keep = max(1, max(scores) / 3)
    parts = [pos if v > 0 else neg for v, score, (pos, neg, _) in zip(values, scores, LABEL_PARTS) if score >= keep]
    return " + ".join(parts) or "static"


CUT_DIFF, CUT_MATCH = 15, 0.2
# color change across the pair: real cuts measured 0.12-0.42, shaky handheld in one room up to 0.16
# shortcut: misses cuts between shots with the same colors (mirror, same room from another angle); add a
# spatial check if such cuts show up in real footage
CUT_HIST, CUT_HIST_ALONE = 0.25, 0.1
# inside a run of breaks (fast motion), a cut is a strong color change or a lone spike in picture change;
# a VR jump scare measured hist 0.28 with diff only 1.3x its neighbors, a real cut 0.28 with 2.5x
CUT_HIST_SURE, CUT_SPIKE = 0.4, 1.5


def _broken(p: dict) -> bool:
    """The camera model can't link the two frames: a cut, or motion too fast/blurred to follow."""
    return p["diff"] > CUT_DIFF and p["match"] < CUT_MATCH


def _spike(pairs: list[dict], i: int) -> bool:
    around = [p["diff"] for p in pairs[max(0, i - 2):i] + pairs[i + 1:i + 3]]
    return not around or pairs[i]["diff"] >= CUT_SPIKE * max(around)


def _cuts(pairs: list[dict]) -> list[dict]:
    """A cut changes the colors too. A lone break needs less change: shaky footage breaks in runs."""
    broken = [_broken(p) for p in pairs] + [False]
    cuts = []
    for i, p in enumerate(pairs):
        if not broken[i]:
            continue
        lone = not broken[i - 1] and not broken[i + 1]
        if (p["hist"] >= CUT_HIST_ALONE if lone else
                p["hist"] >= CUT_HIST_SURE or (p["hist"] >= CUT_HIST and _spike(pairs, i))):
            cuts.append(p)
    return cuts


STILL_DIFF, STILL_MIN, STILL_GAP = 0.5, 0.3, 0.2


def _stills(pairs: list[dict]) -> list[list[float]]:
    """Ranges where the picture does not change at all: frozen video, a paused screen, a title card."""
    ranges, run = [], []
    for p in pairs + [{"diff": STILL_DIFF}]:
        if p["diff"] < STILL_DIFF:
            run.append(p["t"])
            continue
        if run and run[-1] - run[0] + 1 / RATE >= STILL_MIN:
            lo, hi = round(run[0] - 0.5 / RATE, 2), round(run[-1] + 0.5 / RATE, 2)
            # a cursor blink should not split one pause into many
            if ranges and lo - ranges[-1][1] <= STILL_GAP:
                ranges[-1][1] = hi
            else:
                ranges.append([lo, hi])
        run = []
    return ranges


ACTIVITY_STEP = 0.15


def _label(group: list[dict]) -> str:
    return _camera_label(*np.mean([p["camera"] for p in group], 0)) if group else "unknown"


def _same_move(a: str, b: str) -> bool:
    """One move that drifts (pan left, then pan left + tilt up) stays one segment."""
    return a == b or ("static" not in (a, b) and "unknown" not in (a, b) and bool(set(a.split(" + ")) & set(b.split(" + "))))


def _segment(pairs: list[dict], lo: float, hi: float, bucket: float, segments: list[dict]) -> list[float]:
    fixed_while_moving = []
    current = None
    t = lo
    while t < hi:
        group = [p for p in pairs if t <= p["t"] < min(t + bucket, hi) and p["camera"] is not None]
        label = _label(group)
        activity = float(np.mean([p["objects"] for p in group])) if group else 0.0
        if group and label != "static":
            fixed_while_moving.append(float(np.mean([p["fixed"] for p in group])))
        # a burst of activity gets its own segment, so long calm stretches don't average it away
        jump = current is not None and current["_pairs"] and group and abs(
            activity - float(np.mean([p["objects"] for p in current["_pairs"]]))) >= ACTIVITY_STEP
        if current is None or jump or not _same_move(current["camera"], label):
            current = {"start": round(t, 2), "end": None, "camera": label, "_pairs": []}
            segments.append(current)
        current["_pairs"] += group
        if current["camera"] != label:
            current["camera"] = _label(current["_pairs"])
        t += bucket
        current["end"] = round(min(t, hi), 2)
    return fixed_while_moving


def analyze(src: Path, start: float = 0, end: float | None = None, bucket: float = 0.5) -> dict:
    from ffmpeg_mcp.vision import window

    start, end, _ = window(src, start, end)
    pairs = measure_all(src, start, end)
    cut_pairs = _cuts(pairs)
    # report the cut at the first frame of the new shot
    cuts = [round(p["t"] + 0.5 / RATE, 3) for p in cut_pairs]
    bounds = [start, *cuts, end]
    segments: list[dict] = []
    fixed: list[float] = []
    steady = [p for p in pairs if not _broken(p)]
    for lo, hi in zip(bounds, bounds[1:]):
        fixed += _segment(steady, lo, hi, bucket, segments)
    segments = [s for s in segments if s["_pairs"] or s["end"] - s["start"] >= bucket]
    for s in segments:
        group = s.pop("_pairs")
        s["objects_pct"] = round(float(np.mean([p["objects"] for p in group])) * 100) if group else None
        if group and s["camera"] not in ("static", "unknown"):
            pan_x, pan_y, zoom, rot = np.mean([p["camera"] for p in group], 0)
            s["speed"] = {"pan_x": round(float(pan_x), 1), "pan_y": round(float(pan_y), 1),
                          "zoom": round(float(zoom), 1), "rotate": round(float(rot), 1)}
    overlay = float(np.median(fixed)) if fixed else 0.0
    return {
        "cuts": cuts,
        "still": _stills(pairs),
        "segments": segments,
        "screen_fixed_overlay_pct": round(overlay * 100) if overlay >= 0.1 else None,
        "note": ("speeds: pan/tilt in % of frame per second (camera direction), zoom in %/s, rotate in deg/s "
                 "of picture content. Forward motion (driving, runner games) reads as zoom in. "
                 "objects_pct = share of the frame moving independently of the camera. "
                 "screen_fixed_overlay_pct = share of frame that stays put while the camera moves (HUD, UI, watermark). "
                 "still = ranges with an unchanging picture (frozen video, paused screen, title card). "
                 "unknown = too little texture, or motion too fast/blurred to tell. static with a high objects_pct can also be "
                 "a camera move too fast or too three-dimensional to measure (VR head turns): check a contact_sheet."),
    }


MIN_FOCUS_ENERGY = 8
FOCUS_WINDOW = 1.5
MIN_FOCUS_MOVE = 0.15
FOCUS_PAN = 0.75
FACE_SHARE = 0.25  # faces in at least this share of sampled frames steer the crop
OUTSIDE_SHARE = 0.3  # warn when this much face area falls outside the crop


def _to_focus(center: float, width_fraction: float) -> float:
    return round((center - width_fraction / 2) / (1 - width_fraction), 3)


def _best_focus(group: list[dict], width_fraction: float) -> float | None:
    if not group or width_fraction >= 1:
        return None
    energy = sum((p["object_columns"] for p in group), np.zeros(len(COLUMN_X)))
    if energy.sum() / len(group) < MIN_FOCUS_ENERGY:
        return None
    centers = np.linspace(width_fraction / 2, 1 - width_fraction / 2, 41)
    inside = np.abs(COLUMN_X[None, :] - centers[:, None]) <= width_fraction / 2
    scores = inside @ energy
    best = centers[scores == scores.max()]
    return _to_focus(float(best[np.argmin(np.abs(best - 0.5))]), width_fraction)


def _face_focus(samples: list, width_fraction: float) -> tuple[float, bool] | None:
    """Crop that holds the most face area (bigger faces matter more), and whether much of it is left out."""
    if not samples or sum(1 for _, found in samples if found) < FACE_SHARE * len(samples):
        return None
    xs, ws = np.array([[x, w] for _, found in samples for x, w in found]).T
    weight = ws ** 2
    centers = np.linspace(width_fraction / 2, 1 - width_fraction / 2, 41)
    inside = np.abs(xs[None, :] - centers[:, None]) <= (width_fraction - ws[None, :]) / 2
    scores = inside @ weight
    best = centers[scores == scores.max()]
    held = inside[np.flatnonzero(scores == scores.max())[0]]
    target = float(np.average(xs[held], weights=weight[held])) if held.any() else float(np.average(xs, weights=weight))
    center = float(best[np.argmin(np.abs(best - target))])
    return _to_focus(center, width_fraction), scores.max() < (1 - OUTSIDE_SHARE) * weight.sum()


def focus_track(src: Path, width_fraction: float) -> list[dict]:
    """Horizontal crop position over time (0 = left edge, 1 = right edge), width_fraction of the frame wide.
    Aims at faces when there are any, otherwise at independent motion; shots with neither stay centered.
    Each key holds from its time until the next key. people_outside marks shots whose faces don't fit."""
    from ffmpeg_mcp import faces
    from ffmpeg_mcp.vision import window

    start, end, _ = window(src, 0, None)
    pairs = [p for p in measure_all(src, start, end)]
    found = faces.detect(src, start, end)
    cuts = [p["t"] + 0.5 / RATE for p in _cuts(pairs)]
    usable = [p for p in pairs if p["match"] >= 0.5]  # skip fades and blur where the camera model breaks down
    bounds = [start, *cuts, end]
    shots = []
    for lo, hi in zip(bounds, bounds[1:]):
        in_shot = [p for p in usable if lo <= p["t"] < hi]
        shot_faces = [f for f in found if lo <= f[0] < hi]
        by_face = _face_focus(shot_faces, width_fraction)
        shot_focus = by_face[0] if by_face else _best_focus(in_shot, width_fraction)
        aim = "faces" if by_face else "motion" if shot_focus is not None else "center"
        shot_focus = 0.5 if shot_focus is None else shot_focus
        outside = bool(by_face and by_face[1])
        count = max(1, int((hi - lo) / FOCUS_WINDOW))
        edges = np.linspace(lo, hi, count + 1)
        keys = []
        for a, b in zip(edges, edges[1:]):
            f = None
            if count > 1:
                window_faces = _face_focus([x for x in shot_faces if a <= x[0] < b], width_fraction)
                if window_faces:
                    f, cut_off = window_faces
                    outside = outside or cut_off
                elif aim != "faces":
                    f = _best_focus([p for p in in_shot if a <= p["t"] < b], width_fraction)
            f = shot_focus if f is None else f
            if keys and abs(f - keys[-1][1]) < MIN_FOCUS_MOVE:
                f = keys[-1][1]
            keys.append([round(float(a), 3), f])
        shot = {"start": round(lo, 3), "end": round(hi, 3), "aim": aim, "keys": keys}
        if outside:
            shot["people_outside"] = True
        shots.append(shot)
    return shots


def focus_expression(shots: list[dict]) -> str:
    """ffmpeg expression in t: hold each key, pan to the next over the last FOCUS_PAN seconds, jump at cuts."""
    pieces = []
    for shot in shots:
        keys = shot["keys"]
        pieces.append((shot["start"], f"{keys[0][1]}"))
        for (t0, f0), (t1, f1) in zip(keys, keys[1:]):
            if f1 == f0:
                continue
            pan = min(FOCUS_PAN, (t1 - t0) / 2)
            begin = round(t1 - pan, 3)
            pieces.append((begin, f"({f0}+({f1}-{f0})*(t-{begin})/{pan})"))
            pieces.append((t1, f"{f1}"))
    expr = pieces[-1][1]
    for (_, value), (t1, _) in zip(reversed(pieces[:-1]), reversed(pieces[1:])):
        expr = f"if(lt(t,{t1}),{value},{expr})"
    return expr


def _gray(src: Path, start: float, end: float, width: int, height: int):
    """Grayscale frames at RATE fps and width x height, inside any black bars."""
    box = ff.content_box(src)
    unboxed = f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}," if box else ""
    proc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(start), "-t", str(end - start), "-i", str(src),
         "-an", "-vf", f"{unboxed}fps={RATE},scale={width}:{height}:flags=area,format=gray", "-f", "rawvideo", "-"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    size = width * height
    while len(chunk := proc.stdout.read(size)) == size:
        yield np.frombuffer(chunk, np.uint8).reshape(height, width).astype(np.float32)
    proc.wait()


def _undo_camera(sol: np.ndarray, width: int, height: int) -> np.ndarray:
    """Affine map that moves the previous frame onto the current one, at width x height."""
    tx, ty, zoom, rot = sol
    sx, sy = width / W, height / H
    a = np.array([[1 + zoom, -rot * sx / sy], [rot * sy / sx, 1 + zoom]], np.float32)
    center = np.array([width / 2, height / 2], np.float32)
    shift = np.array([tx * sx, ty * sy], np.float32) + center - a @ center
    return np.hstack([a, shift[:, None]])


STABLE_MATCH = 0.3


UNREADABLE_GRAY = 64


def stable_diff(src: Path, start: float, end: float, cells: int, width: int, height: int):
    """One image per cell: pixels that moved on their own until the next cell, with the camera's own
    pan, tilt, zoom and rotation taken out. Cuts and unreadable frames are skipped; a cell with no readable
    frame is plain gray. Returns (images, indexes of gray cells)."""
    import cv2

    sums = np.zeros((cells, height, width), np.float32)
    counts = np.zeros(cells)
    span = end - start
    prev = prev_small = prev_blocks = None
    for i, img in enumerate(_gray(src, start, end, width, height)):
        small = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
        cur_blocks = blocks(small)
        if prev is not None:
            p = measure(prev_small, small, prev_blocks, cur_blocks)
            if p["sol"] is not None and p["match"] >= STABLE_MATCH and not _broken(p):
                aligned = cv2.warpAffine(prev, _undo_camera(p["sol"], width, height), (width, height),
                                         borderMode=cv2.BORDER_CONSTANT, borderValue=-1)
                # a pixel only counts as moved if no neighbor within a pixel matches: hides edge shimmer
                # left by subpixel misalignment and parallax
                kernel = np.ones((3, 3), np.uint8)
                diff = np.maximum(img - cv2.dilate(aligned, kernel), 0) + np.maximum(cv2.erode(aligned, kernel) - img, 0)
                diff[cv2.erode(aligned, kernel) < 0] = 0
                cell = min(cells - 1, int((i - 0.5) / RATE / span * cells))
                sums[cell] += diff
                counts[cell] += 1
        prev, prev_small, prev_blocks = img, small, cur_blocks
    mean = sums / np.maximum(counts, 1)[:, None, None]
    images = [np.clip(255 * (np.clip(m * 4, 0, 255) / 255) ** 0.6, 0, 255).astype(np.uint8) for m in mean]
    unreadable = [k for k in range(cells) if not counts[k]]
    for k in unreadable:
        images[k][:] = UNREADABLE_GRAY
    return images, unreadable

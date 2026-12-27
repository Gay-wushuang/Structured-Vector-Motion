"""Visible shirt mask for the distant blue-sky shot of the reviewed runner reel.

The sparse track only limits the search. Re-estimate the chin from the face
on each drawing, then follow the connected cloth, never all white in the shot.
"""

import cv2 as cv
import numpy as np

# Zero-based frame, approximate chin x/y, local face height in a 1280x720 raster.
_TRACK = np.array(
    [
        (645, 183, 702, 8),
        (652, 187, 692, 8),
        (660, 199, 689, 9),
        (664, 211, 695, 9),
        (669, 207, 677, 9),
        (683, 220, 653, 10),
        (692, 235, 648, 10),
        (695, 231, 635, 10),
        (714, 242, 599, 10),
        (716, 248, 600, 10),
        (733, 238, 540, 11),
        (744, 234, 509, 12),
        (749, 217, 457, 13),
        (755, 206, 402, 15),
        (757, 205, 384, 15),
        (762, 210, 341, 15),
        (766, 221, 313, 16),
        (770, 239, 303, 17),
        (773, 256, 260, 18),
        (779, 320, 168, 20),
        (780, 331, 157, 21),
    ]
)


def _face(frame: np.ndarray, index: int) -> tuple[int, int, int] | None:
    x, y, h = [round(np.interp(index, _TRACK[:, 0], col)) for col in _TRACK[:, 1:].T]
    b, g, r = frame[y - 2 * h : y + h, x - 2 * h : x + 2 * h].astype(np.int16).transpose(2, 0, 1)
    red = (r > g + 36) & (r > b + 25)
    _, _, stats, _ = cv.connectedComponentsWithStats(np.uint8(red))
    found = []
    for u, v, w, height, area in stats[1:]:
        if height < h * 0.48 or area < h * h * 0.14 or height > h * 1.8:
            continue
        dx, dy = int(u + w // 2) - 2 * h, int(v + height) - 2 * h
        score = np.hypot(dx, dy) + abs(height - h) * 0.8 + abs(w - 0.72 * h) * 0.8
        if score < h * 0.86:
            found.append((score, x + dx, y + dy))
    if found:
        _, x, y = min(found)
    elif index <= 651 or index == 752:
        # The entrance flash and the crossing slash hide the face. Only
        # follow the interpolated chin if the shorts still support the pose.
        shorts = frame[y + h : y + 3 * h, x - h : x + 2 * h]
        if np.count_nonzero(shorts.max(axis=2) < 130) < 0.25 * h * h:
            return None
    else:
        return None
    return x, y, h


def mask(frame: np.ndarray, index: int) -> np.ndarray:
    """Binary visible fabric only. Abstain during the complete streak occlusion."""
    out = np.zeros(frame.shape[:2], np.uint8)
    if frame.shape != (720, 1280, 3) or not 645 <= index <= 780 or index == 753:
        return out
    face = _face(frame, index)
    if face is None:
        return out
    x, y, h = face
    roi = np.s_[y - h : y + 2 * h, x - 2 * h : x + 2 * h]
    b, g, r = frame[roi].astype(np.int16).transpose(2, 0, 1)
    v, u = np.mgrid[-h : 2 * h, -2 * h : 2 * h] / h
    # The runner pitches forward across the shot. Hair touches the white
    # shoulder, so cut along the chin instead of flooding the entire shape.
    bias = np.interp(
        index, [645, 665, 735, 752, 760, 772, 780], [0.58, 0.38, 0.28, -0.10, -0.22, -0.35, -0.42]
    )
    collar = np.clip(-0.3 * u, -0.09, 0.21)
    if index >= 754:
        collar = np.clip(0.17 * u, 0.04, 0.11)
    domain = (v >= collar) & (v < 1.86) & (abs(u - bias) < 1.2)
    if index < 656:
        domain &= (v >= 0.20) & (abs(u - 0.55) < 0.95) & (v < 1.72) & (u < 0.9 + 0.52 * v)
    white = (
        (r >= 222)
        & (b >= 218)
        & (g >= 218)
        & (r - g <= 12)
        & ((r - b < 20) | ((index <= 648) & (abs(r - g) < 5)))
    )
    if index < 657:
        white &= (r >= 236) & (g - r <= 13)
    elif index < 746:
        # Raised sleeve sometimes reaches above the chin; require a
        # bright shoulder span wide enough to exclude the white head rim.
        raised = (u > 0.22) & (u < 1.4) & (v < 0) & (v > -0.5) & white
        domain |= raised & (raised.sum(axis=1, keepdims=True) >= 0.49 * h)
    if 751 <= index <= 755:
        # The white slash crosses the torso. Identify it by continuity in
        # the same direction above and below the runner, away from the body.
        a = frame[y - h - 55 : y + 2 * h - 55, x - 2 * h + 34 : x + 2 * h + 34]
        c = frame[y - h + 55 : y + 2 * h + 55, x - 2 * h - 34 : x + 2 * h - 34]
        beam = (a.min(axis=2) > 216) & (c.min(axis=2) > 216)
        domain &= ~cv.dilate(beam.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    _, components = cv.connectedComponents(np.uint8(domain & white))
    seed = (abs(u - bias) < 0.37) & (v >= 0.3) & (v < 1.24)
    counts = np.bincount(components[seed], minlength=2)
    label = np.argmax(counts[1:]) + 1
    area = np.count_nonzero(components == label)
    if counts[label] and 0.22 * h * h <= area <= 2.95 * h * h:
        out[roi][components == label] = 255
    return out

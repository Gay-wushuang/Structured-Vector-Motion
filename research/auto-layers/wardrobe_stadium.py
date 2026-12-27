"""Visible shirt of the runner in the reviewed stadium shots, at work resolution.

The animated zoom and camera bounce use sparse shot anchors in zero-based
decoded frame coordinates. Only the cloth-coloured component at the torso
can be selected. The blank interval is never filled from adjacent frames.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np

# Approximate centre and width. These only steer the search, not the contour.
_ZOOM = (
    (394, 656, 245, 814),
    (396, 649, 230, 530),
    (399, 645, 245, 309),
    (400, 642, 250, 205),
    (403, 642, 250, 150),
    (410, 641, 255, 100),
    (420, 640, 255, 76),
    (440, 640, 255, 60),
    (480, 640, 256, 50),
    (519, 640, 256, 49),
    (520, 645, 261, 49),
)
_RETURN = (
    (530, 581, 222, 69),
    (531, 574, 246, 65),
    (533, 574, 263, 64),
    (536, 602, 268, 61),
    (540, 643, 267, 59),
    (544, 657, 263, 58),
    (551, 640, 247, 58),
    (563, 640, 243, 56),
    (634, 640, 250, 53),
)


def _anchor(index: int) -> tuple[int, int, int]:
    times, xs, ys, widths = zip(*(_ZOOM if index <= 520 else _RETURN), strict=True)
    x, y, w = (round(np.interp(index, times, values)) for values in (xs, ys, widths))
    return x, y, w


def mask(frame: np.ndarray, index: int) -> np.ndarray:
    """Return a binary work-frame mask. Abstain on cuts and implausible seeds."""
    out = np.zeros(frame.shape[:2], np.uint8)
    if frame.shape != (720, 1280, 3) or frame.dtype != np.uint8:
        return out
    if not (394 <= index <= 520 or 530 <= index <= 634):
        return out

    x, y, width = _anchor(index)
    radius = round(0.65 * width)
    left, top = max(0, x - radius), max(0, y - radius)
    crop = frame[top : y + radius, left : x + radius]
    sx, sy = x - left, y - top
    sample = np.median(crop[sy - 2 : sy + 3, sx - 2 : sx + 3], axis=(0, 1))
    b, g, r = sample
    if r < 210 or g - b < 15 or g < 130 or b < 85 or r + 5 < g:
        return out
    # Pale yellow during the opening flash, peach elsewhere.
    if index <= 395:
        limit = 18
    elif index <= 418 or index in (520, 634):
        limit = 23
    else:
        limit = 35
    plausible = cv.inRange(crop, sample - limit, sample + limit)
    if cv.countNonZero(plausible) > 0.8 * plausible.size:
        return out
    # Arm highlights can have the same colour as the fabric when the
    # camera is defocused. Constrain the hem and sleeve ends on that cut.
    if 520 <= index < 543 or index >= 625:
        dy, dx = np.ogrid[: crop.shape[0], : crop.shape[1]]
        u, v = (dx - sx) / width, (dy - sy) / width
        plausible[
            (np.abs(u) > 0.51)
            | (v < -0.43)
            | (v > 0.32 - 0.19 * u)
            | ((u < -0.30) & (v > 0.22))
            | ((u > 0.35) & (v > 0.10))
        ] = 0
    # Disconnect narrow same-colour trails along the limbs before growing
    # back to the measured colour boundary. Never paint the full bounding box.
    erode = max(2, round(width * 0.012))
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * erode + 1,) * 2)
    core = cv.erode(plausible, kernel)
    _, labels, stats, _ = cv.connectedComponentsWithStats(core)
    seed = labels[sy, sx]
    if not seed:
        return out
    w, h, area = stats[seed, 2:]
    if w > 1.11 * width or h > 0.90 * width or not 0.07 * width**2 <= area <= 0.60 * width**2:
        return out
    selected = cv.dilate(np.uint8(labels == seed) * 255, kernel) & plausible
    out[top : top + crop.shape[0], left : left + crop.shape[1]] = selected
    return out

"""Optional micro-separation of a reviewed hair / thorn contact in this shot.

A dark connection is a segmentation risk, not a claim about physical occlusion.
The default movie never applies this stylistic change.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np


def bridge(gray: np.ndarray, cutoff: int) -> np.ndarray:
    """A single connected component must reach both independently seeded ends."""
    _, labels = cv.connectedComponents(np.uint8(gray <= cutoff), connectivity=8)
    shared = np.intersect1d(labels[8:35, :8], labels[6:25, 51:60])
    return np.isin(labels, shared[shared > 0])


def locate(reference: np.ndarray, source: np.ndarray) -> tuple[tuple[int, int], float]:
    template = reference[185:202, 420:439]
    area = source[167:220, 402:457]
    score = cv.matchTemplate(area, template, cv.TM_CCOEFF_NORMED)
    _, peak, _, (u, v) = cv.minMaxLoc(score)
    return (387 + u, 182 + v), peak


def separate(
    reference: np.ndarray, source: np.ndarray, current: np.ndarray
) -> tuple[np.ndarray, dict]:
    (x, y), score = locate(reference, source)
    record = dict(origin=[x, y], match=round(score, 5), edited=0)
    if score < 0.82:
        return current, dict(record, state="uncertain")
    roi = np.s_[y - 18 : y + 18, x - 30 : x + 35]
    original = source[roi]
    # Keep an eight-level guard around the 120 inspection threshold. A
    # barely separated strand can reconnect after YUV conversion / encoding.
    limit = 128
    if not bridge(original, limit).any():
        return current, dict(record, state="clear")
    lo, hi = 0, limit
    while lo < hi:
        mid = (lo + hi) // 2
        if bridge(original, mid).any():
            hi = mid
        else:
            lo = mid + 1
    record.update(state="review", saddle=lo)
    # Only consider a weak link between two real strokes. Never erase the
    # full chain, force a split through strong ink, or track it into other shots.
    if lo < 60:
        return current, record
    v, u = np.ogrid[:36, :65]
    cut = bridge(original, lo) & (original == lo) & (abs(u - 31) <= 6) & (abs(v - 21) <= 5)
    points = np.argwhere(cut)
    if not len(points):
        return current, record
    tile = current[roi]
    g = cv.cvtColor(tile, cv.COLOR_BGR2GRAY)
    samples = tile[24:30, 27:39].reshape(-1, 3)
    # Estimate the local cheek color only from the majority cluster.
    samples = samples[np.max(np.abs(samples - np.median(samples, axis=0)), axis=1) < 12]
    if len(samples) < 42:
        return current, record
    skin = np.median(samples, axis=0)
    if skin.min() < 98 or skin.max() > 225 or np.max(np.std(samples, axis=0)) > 15:
        return current, record
    for row, col in sorted(points.tolist(), key=lambda p: (p[1] - 31) ** 2 + (p[0] - 21) ** 2):
        dist = np.hypot(u - col, v - row)
        for radius in (1.60, 2.05, 2.45):
            alpha = np.clip(radius + 0.55 - dist, 0, 1) * np.clip((145.0 - g) / 15, 0, 1)
            patch = np.rint(tile + (skin - tile) * alpha[:, :, None]).astype(np.uint8)
            if bridge(cv.cvtColor(patch, cv.COLOR_BGR2GRAY), 129).any():
                continue
            out = current.copy()
            out[roi] = patch
            return out, dict(
                record,
                state="optional",
                gap=[x + col - 30, y + row - 18],
                radius=radius,
                edited=int(np.any(patch != tile, axis=2).sum()),
            )
    return current, record

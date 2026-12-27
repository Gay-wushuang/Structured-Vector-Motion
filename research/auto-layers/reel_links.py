"""Bounded visible-layer correspondences for the local vector preview only.

Labels restrict comparisons but never imply a match. A link stores no replacement
pixels, never inserts missing frames and grants no SVM identity or edit authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot

import cv2 as cv
import numpy as np


@dataclass(frozen=True)
class _Mark:
    x: int
    y: int
    support: np.ndarray
    mass: float
    center: tuple[float, float]
    bgr: tuple[float, ...]
    clipped: bool


@dataclass(frozen=True)
class Observation:
    thumb: np.ndarray
    marks: dict[str, _Mark]
    ambiguous: frozenset[str]


def _mark(frame: np.ndarray, mask: np.ndarray) -> _Mark | None:
    if mask.shape != frame.shape[:2] or mask.dtype != np.uint8:
        raise ValueError("object mask does not match frame")
    h, w = mask.shape
    x, y, rw, rh = cv.boundingRect(mask)
    if min(rw, rh) < 3 or cv.countNonZero(mask) < 16:
        return None
    # Fractional occupancy avoids dropping thin details under decimation. Only
    # the occupied rectangle travels between workers, never the original frame.
    small = cv.resize(cv.compare(mask, 0, cv.CMP_GT), (160, 90), interpolation=cv.INTER_AREA)
    left, top, width, height = cv.boundingRect(small)
    moments = cv.moments(small)
    mass = moments["m00"]
    if not mass:
        return None
    return _Mark(
        left,
        top,
        small[top : top + height, left : left + width].copy(),
        mass,
        (moments["m10"] / mass, moments["m01"] / mass),
        cv.mean(frame, mask)[:3],
        x == 0 or y == 0 or x + rw == w or y + rh == h,
    )


def observe(
    frame: np.ndarray,
    regions: list[tuple[str, str, np.ndarray]],
    glyphs: list[dict] | None = None,
) -> Observation:
    """Describe the frame's visible masks. Duplicate role assignments abstain."""
    if frame.ndim != 3 or frame.shape[2] != 3 or frame.dtype != np.uint8:
        raise ValueError("expected an 8-bit BGR image")
    ambiguous = set()
    items = [(key, mask) for key, _, mask in regions]
    if glyphs:
        import wordmark

        # Only use the same left-to-right detector that created the title
        # paths. A layout mismatch cannot be resolved by glyph number alone.
        letters = wordmark.detect(frame[None])
        keys = [layer["id"] for layer in glyphs if layer["id"].startswith("glyph")]
        if keys == [f"glyph{i + 1}" for i in range(len(letters))]:
            items.extend((k, g["mask"]) for k, g in zip(keys, letters, strict=True))
        else:
            ambiguous.update(keys)
    marks = {}
    for key, mask in items:
        if key in marks or key in ambiguous:
            marks.pop(key, None)
            ambiguous.add(key)
            continue
        mark = _mark(frame, mask)
        if mark is None:
            ambiguous.add(key)
        else:
            marks[key] = mark
    return Observation(
        cv.resize(frame, (96, 54), interpolation=cv.INTER_AREA), marks, frozenset(ambiguous)
    )


def _coverage(a: _Mark, b: _Mark, dx: int = 0, dy: int = 0) -> float:
    """Fraction of the smaller soft silhouette covered after translating a."""
    u = b.x - a.x - dx
    v = b.y - a.y - dy
    x, y = max(0, u), max(0, v)
    w = min(a.support.shape[1], u + b.support.shape[1]) - x
    h = min(a.support.shape[0], v + b.support.shape[0]) - y
    if w <= 0 or h <= 0:
        return 0.0
    p = a.support[y : y + h, x : x + w]
    q = b.support[y - v : y - v + h, x - u : x - u + w]
    return float(np.minimum(p, q).sum()) / min(a.mass, b.mass)


def _matches(a: _Mark, b: _Mark, gap: bool, seam: bool, change: float) -> bool:
    delta = max(abs(x - y) for x, y in zip(a.bgr, b.bgr, strict=True))
    ratio = min(a.mass, b.mass) / max(a.mass, b.mass)
    if delta > 32 or ratio < 0.35:
        return False
    cover = _coverage(a, b)
    if cover < 0.20:
        return False
    clipped = a.clipped and b.clipped
    # A shot *candidate* during a zoom or wipe needs independent foreground
    # support. Do not carry a gap or major appearance change across a seam.
    if seam and (gap or delta > 12 or (change >= 10 and not (clipped and cover >= 0.55))):
        return False
    if gap and (delta > 18 or ratio < 0.69):
        return False
    if (clipped and cover >= 0.54) or (ratio >= 0.60 and cover >= 0.72):
        return True
    dx = b.center[0] - a.center[0]
    dy = b.center[1] - a.center[1]
    scale = (min(a.mass, b.mass) / 255) ** 0.5
    if ratio < 0.58 or hypot(dx, dy) > max(2, scale * (1.0 if gap else 0.8)):
        return False
    # A rapidly moving small silhouette may overlap weakly in screen space.
    # Require both spatial support and shape support after centering.
    aligned = _coverage(a, b, round(dx), round(dy))
    return aligned >= 0.43


def link(observations: list[Observation], shots: list[dict]) -> list[dict[str, str]]:
    """Assign local candidate IDs. Split on cuts, ambiguity or a second miss."""
    boundaries = {s["start"] for s in shots}
    result: list[dict[str, str]] = [{} for _ in observations]
    previous: dict[str, int] = {}
    counter = 0
    last_change = 0.0
    for i, obs in enumerate(observations):
        change = 0.0
        if i:
            diff = cv.absdiff(obs.thumb, observations[i - 1].thumb).mean(2)
            change = float(diff.mean())
            if change > 48 or (diff > 35).mean() > 0.42 or (diff < 12).mean() < 0.35:
                previous.clear()
        for key in obs.ambiguous:
            previous.pop(key, None)
        for key in sorted(obs.marks):
            j = previous.get(key)
            previous[key] = i
            if j is None or i - j > 2:
                continue
            gap = i - j == 2
            if gap and (max(change, last_change) > 12 or i - 1 in boundaries):
                continue
            before, now = observations[j].marks[key], obs.marks[key]
            if not _matches(before, now, gap, i in boundaries, change):
                continue
            # Require mutual uniqueness. A label is not a tie-breaker when a
            # second visible candidate could plausibly be the same object.
            if any(
                other != key and _matches(mark, target, gap, False, change)
                for frame, target in ((obs, before), (observations[j], now))
                for other, mark in frame.marks.items()
            ):
                continue
            if gap and any(
                _matches(mark, before, False, False, change)
                for mark in observations[i - 1].marks.values()
            ):
                continue
            if key not in result[j]:
                counter += 1
                result[j][key] = f"t{counter}"
            result[i][key] = result[j][key]
        last_change = change
    return result

"""Closed outline fitting on an oversampled mask. Coordinates use pixel edges."""

from __future__ import annotations

import cv2 as cv
import numpy as np


class TooComplex(ValueError):
    """The caller may use a coarser, bounded representation."""


def _point(xy):
    return " ".join(f"{v:.1f}".removesuffix(".0") for v in xy)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)


def _filtered(xy, radius):
    k = 2 * radius + 1
    wrapped = np.pad(xy, ((radius, radius), (0, 0)), mode="wrap")
    return cv.GaussianBlur(wrapped, (1, k), 0)[radius:-radius]


def _samples(xy):
    # Blend along each contour, not across neighbouring contours. Local turns
    # confirmed at two scales keep the ends of pointed tufts and tips sharp.
    size = len(xy)
    mild = _filtered(xy, 2)
    smooth = _filtered(xy, min(7, max(3, len(xy) // 11)))
    left = mild - np.roll(mild, min(4, size // 5), axis=0)
    right = np.roll(mild, -min(4, size // 5), axis=0) - mild
    strength = 1 - (_unit(left) * _unit(right)).sum(1)
    width = min(9, size // 4)
    prev = _unit(mild - np.roll(mild, width, axis=0))
    after = _unit(np.roll(mild, -width, axis=0) - mild)
    strength *= np.maximum(0, 1 - (prev * after).sum(1))
    peaks = strength > 0.82
    for j in range(1, min(6, size // 5)):
        peaks &= (strength > np.roll(strength, j)) & (strength >= np.roll(strength, -j))
    tangent = _unit(np.roll(smooth, -3, axis=0) - np.roll(smooth, 3, axis=0))
    normal = tangent[:, ::-1] * [-1, 1]
    # OpenCV walks the inner pixel centres. Lift the path toward the boundary
    # on the 2x lattice. The normal reverses on holes without a depth flag.
    samples = smooth + 0.28 * normal
    samples[peaks] = xy[peaks] + 0.25 * normal[peaks]
    return samples, tangent, peaks


def _fit(xy, tangent, corners, knots):
    # Simultaneously solve the two handle lengths for each arc by least squares.
    n = len(xy)
    starts = np.flatnonzero(knots)
    stops = np.roll(starts, -1)
    ends = np.r_[starts[1:], n]
    groups = np.repeat(np.arange(len(starts)), ends - starts)
    a, b = xy[starts], xy[stops]
    chord = b - a
    span = np.linalg.norm(chord, axis=1)
    d0 = tangent[starts].copy()
    d1 = tangent[stops].copy()
    offset = np.minimum(5, ends - starts)
    d0[corners[starts]] = _unit(xy[(starts + offset) % n] - a)[corners[starts]]
    d1[corners[stops]] = _unit(b - xy[(stops - offset) % n])[corners[stops]]
    u = ((np.arange(n) - starts[groups]) / (ends - starts)[groups])[:, None]
    v = 1 - u
    residual = xy - a[groups] - (u * u * (1 + 2 * v)) * chord[groups]
    f = 3 * v * v * u * d0[groups]
    g = -3 * v * u * u * d1[groups]

    def dot(x, y):
        return np.bincount(groups, weights=(x * y).sum(1))

    # Soft regularization around one third of the chord for short spans.
    ff, fg, gg = dot(f, f) + 0.06, dot(f, g), dot(g, g) + 0.06
    fr, gr = dot(f, residual) + 0.02 * span, dot(g, residual) + 0.02 * span
    det = ff * gg - fg * fg
    h0 = np.clip((fr * gg - gr * fg) / det, 0, span * 0.68)
    h1 = np.clip((gr * ff - fr * fg) / det, 0, span * 0.68)
    first = a + h0[:, None] * d0
    second = b - h1[:, None] * d1
    error = np.linalg.norm(residual - f * h0[groups, None] - g * h1[groups, None], axis=1)
    return starts, ends, first, second, error


def _outline(xy, tol):
    samples, tangent, corners = _samples(xy)
    anchor = int(np.argmax(corners)) if corners.any() else int(samples[:, 1].argmin())
    samples, tangent, corners = [np.roll(a, -anchor, axis=0) for a in (samples, tangent, corners)]
    knots = corners.copy()
    knots[0] = True
    n = len(knots)
    if knots.sum() < 3:
        knots[[n // 3, 2 * n // 3]] = True
    # Refine only spans that are out of tolerance. Bound iterations even for
    # noisy textures, and avoid dropping a segment that misses its endpoint.
    for iteration in range(10):
        starts, ends, c1, c2, error = _fit(samples, tangent, corners, knots)
        worst = np.maximum.reduceat(error, starts)
        over = (worst > tol) & (ends - starts >= 4)
        if not over.any() or iteration == 9:
            break
        for a, b in zip(starts[over], ends[over], strict=True):
            knots[a + 2 + np.argmax(error[a + 2 : b - 1])] = True
    # Keep flat spans straight, especially the stems and bars of lettering.
    origin = samples[starts]
    chords = samples[ends % n] - origin
    unit = _unit(chords)
    normal = unit[:, ::-1] * [-1, 1]
    extent = np.maximum(
        np.abs(((c1 - origin) * normal).sum(1)), np.abs(((c2 - origin) * normal).sum(1))
    )
    cmd = ["M" + _point(samples[0])]
    for i, (a, b) in enumerate(zip(starts, ends, strict=True)):
        end = samples[b % n]
        if (
            extent[i] < min(0.68, 0.54 * tol)
            or b - a <= 3
            or (corners[a] and corners[b % n] and b - a < 10)
        ):
            if b != n:
                cmd.append("L" + _point(end))
        else:
            cmd.append("C" + _point(c1[i]) + " " + _point(c2[i]) + " " + _point(end))
    return "".join(cmd) + "Z"


def _boundary(c, x, y, tol):
    # Preserve exact straight rectangular strokes. Do not round the corners or
    # introduce handles on a genuinely straight edge. Respect contour winding.
    left, top, w, h = cv.boundingRect(c)
    signed = cv.contourArea(c, oriented=True)
    if abs(signed) == (w - 1) * (h - 1) and w > 1 and h > 1:
        x0, y0 = x + left / 2, y + top / 2
        x1, y1 = x0 + w / 2, y0 + h / 2
        points = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
        if signed > 0:
            points.reverse()
        return "M" + "L".join(map(_point, points)) + "Z"
    xy = c[:, 0, :].astype(float) * 0.5 + [x + 0.25, y + 0.25]
    return _outline(xy, tol)


def trace(mask: np.ndarray, tol: float = 0.72, area: float = 6, *, budget: int = 325000) -> str:
    """One compound nonzero-fill path. Preserve winding, including nested holes."""
    x, y, w, h = cv.boundingRect(mask)
    if not w:
        return ""
    roi = mask[y : y + h, x : x + w]
    if cv.countNonZero(cv.morphologyEx(roi, cv.MORPH_GRADIENT, None)) > 160000:
        raise TooComplex("过多纹理边缘")
    fine = cv.resize(roi, (2 * w, 2 * h), interpolation=cv.INTER_LINEAR)
    contours, tree = cv.findContours(
        (fine >= 128).astype("uint8"), cv.RETR_TREE, cv.CHAIN_APPROX_NONE
    )
    result = []
    keep = set()
    for i, c in enumerate(contours):
        parent = tree[0, i, 3]
        if parent >= 0 and parent not in keep:
            continue
        if cv.contourArea(c) < 4 * area or len(c) < 9:
            continue
        keep.add(i)
        if len(c) > 80000 or len(result) >= 900:
            raise TooComplex("轮廓过于复杂")
        path = _boundary(c, x, y, tol)
        budget -= len(path)
        if budget < 0:
            raise TooComplex("曲线超出路径预算")
        result.append(path)
    return "".join(result)

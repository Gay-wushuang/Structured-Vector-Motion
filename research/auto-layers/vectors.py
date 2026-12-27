"""Local, resolution-aware contour and palette fitting. No Editor or Core state."""

from __future__ import annotations

import curves
import cv2 as cv
import linework
import numpy as np
import shades


def color(bgr) -> str:
    return "#" + "".join(f"{int(x):02x}" for x in reversed(bgr))


def rect(w: int, h: int, fill: str) -> dict:
    return {"d": f"M0 0L{w} 0L{w} {h}L0 {h}Z", "color": fill}


def _point(p):
    return " ".join(f"{q:.1f}".removesuffix(".0") for q in p)


def _curve(poly: np.ndarray, rounded: bool) -> str:
    # Retain the contour winding produced by RETR_TREE, including negative space.
    if not rounded or len(poly) < 5:
        return "M" + "L".join(_point(q) for q in poly) + "Z"
    before = np.roll(poly, 1, axis=0) - poly
    after = np.roll(poly, -1, axis=0) - poly
    lengths = np.minimum(np.linalg.norm(before, axis=1), np.linalg.norm(after, axis=1))
    trim = np.minimum(lengths * 0.38, np.clip(lengths * 0.21, 1.1, 4.5))[:, None]
    left = poly + before * trim / np.maximum(np.linalg.norm(before, axis=1)[:, None], 0.01)
    right = poly + after * trim / np.maximum(np.linalg.norm(after, axis=1)[:, None], 0.01)
    return (
        "".join(
            ("L" if i else "M") + _point(a) + "Q" + _point(b) + " " + _point(c)
            for i, (a, b, c) in enumerate(zip(left, poly, right, strict=True))
        )
        + "Z"
    )


def trace(
    mask: np.ndarray,
    epsilon: float = 0.7,
    minimum: float = 5,
    *,
    smooth: bool = False,
    offset: tuple[int, int] = (0, 0),
) -> str:
    """Crop the active rectangle first. Half-pixel grid keeps thin strokes alive."""
    x, y, w, h = cv.boundingRect(mask)
    if not w:
        return ""
    roi = mask[y : y + h, x : x + w]
    fine = cv.resize(roi, (2 * w, 2 * h), interpolation=cv.INTER_LINEAR)
    # Slight overdraw within a palette limits antialias seams between adjacent fills.
    if not smooth:
        fine = cv.dilate(fine, np.ones((3, 3), np.uint8))
    edges, tree = cv.findContours(
        (fine >= 120).astype("uint8"), cv.RETR_TREE, cv.CHAIN_APPROX_SIMPLE
    )
    if tree is None:
        return ""
    keep = set()
    strings = []
    for idx, c in enumerate(edges):
        parent = tree[0, idx, 3]
        if parent != -1 and parent not in keep:
            continue
        if cv.contourArea(c) < minimum * 4:
            continue
        pts = cv.approxPolyDP(c, epsilon * 2, True)
        if len(pts) < 3 or cv.contourArea(pts) < 1:
            continue
        keep.add(idx)
        xy = pts[:, 0, :].astype(float) * 0.5 + [x + offset[0] + 0.25, y + offset[1] + 0.25]
        if not smooth:
            xy = np.rint(xy * 2) / 2
        strings.append(_curve(xy, smooth or cv.contourArea(c) > 1200))
    return "".join(strings)


def glyph(mask: np.ndarray) -> str:
    """Use the same corner-aware fit for visible letters including their holes."""
    try:
        return curves.trace(mask, 0.57, 2, budget=40000)
    except curves.TooComplex:
        return trace(mask, 0.68, 3, smooth=True)


def _cluster(pixels: np.ndarray, n: int, *, fine=False):
    # A deterministic RGB histogram and weighted farthest-point initialization.
    b, g, r = (pixels.astype(np.int32) >> 3).T
    code = (b << 10) + (g << 5) + r
    hist = np.bincount(code, minlength=32768)
    keys = np.flatnonzero(hist)
    w = hist[keys].astype(float)
    pts = np.column_stack(
        [np.bincount(code, weights=v, minlength=32768)[keys] / w for v in pixels.T]
    )
    centers = pts[[np.argmax(w)]]
    dist = np.full(len(w), np.inf)
    for _ in range(min(n, len(keys)) - 1):
        dist = np.minimum(dist, ((pts - centers[-1]) ** 2).sum(1))
        far = np.argmax(dist * (w ** (0.68 if fine else 0.90)))
        covered = dist.max() < 10**2 if fine else dist[far] < 17**2
        if covered:
            break
        centers = np.vstack([centers, pts[far]])
    for _ in range(7):
        dist = ((pts[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        idx = np.argmin(dist, axis=1)
        updated = []
        for j, c in enumerate(centers):
            valid = idx == j
            updated.append(np.average(pts[valid], weights=w[valid], axis=0) if valid.any() else c)
        centers = np.array(updated)
    lut = np.zeros(32768, np.uint8)
    lut[keys] = idx
    return np.rint(centers).astype(np.uint8), lut[code]


def letter_plate(img: np.ndarray, budget: int, methods: set[str]) -> list[dict]:
    """Preserve sparse highlights and soft glow instead of merging all darks as ink."""
    h, w = img.shape[:2]
    smooth = cv.bilateralFilter(img, 5, 18, 2)
    # Never spend the contour budget on the compression floor of a solid backdrop.
    paper = np.median(smooth[::4, ::4], axis=(0, 1)).astype(np.uint8)
    delta = np.maximum.reduce(cv.split(cv.absdiff(smooth, tuple(float(v) for v in paper))))
    smooth[delta < 14] = paper
    pal, labels = _cluster(smooth.reshape(-1, 3), 12, fine=True)
    order = np.argsort(-np.bincount(labels, minlength=len(pal)), kind="stable")
    base = int(order[0])
    paths = [rect(w, h, color(pal[base]))]
    field = labels.reshape(h, w)
    used = len(paths[0]["d"])
    for k in order[1:]:
        region = cv.compare(field, int(k), cv.CMP_EQ)
        if np.max(np.abs(paper.astype(int) - pal[k])) < 75:
            region = cv.morphologyEx(region, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            d = trace(region, 1.2, 15)
        else:
            d = trace(region, 0.45, 0.9, smooth=True)
        if not d:
            continue
        used += len(d)
        if used > budget:
            return quantize(img, None, 16, budget, methods=methods)
        paths.append(dict(color=color(pal[k]), d=d))
    methods.add("wordmark-plate-v1")
    return paths


def quantize(
    img: np.ndarray,
    mask: np.ndarray | None,
    colors: int,
    budget: int,
    *,
    methods: set[str] | None = None,
) -> list[dict]:
    """Underpaint the silhouette, then overlay color islands, darkest ink last."""
    h, w = img.shape[:2]
    active = np.ones((h, w), bool) if mask is None else mask > 0
    smooth = cv.bilateralFilter(img, 5, 28, 2)
    palette, labels = _cluster(smooth[active], colors)
    paints = linework.separate(img, smooth, mask, palette, labels, budget)
    if paints:
        if methods is not None:
            methods.add("ink-cubic-v1")
        return [dict(color=color(c), d=path) for c, path in paints]
    if mask is None and budget >= 90000 and len(palette) >= 6:
        residual = cv.absdiff(smooth, palette[labels.reshape(h, w)])
        if np.mean(residual) > 2.4:
            rich, index = _cluster(smooth.reshape(-1, 3), 36, fine=True)
            layered = shades.fit(index.reshape(h, w), rich, budget)
            if layered:
                if methods is not None:
                    methods.add("adaptive-palette-v1")
                return [rect(w, h, color(rich[layered[0][0]]))] + [
                    dict(d=d, color=color(rich[k])) for k, d in layered[1:]
                ]
    if methods is not None:
        methods.add("palette-v1")
    counts = np.bincount(labels, minlength=len(palette))
    dominant = int(np.argmax(counts))
    if mask is not None:
        dark = np.flatnonzero(palette.max(1) < 50)
        if len(dark) > 0 and counts[dark].sum() > 0.04 * counts.sum():
            dominant = int(dark[np.argmax(counts[dark])])
            for i in dark:
                labels[labels == i] = dominant
    order = sorted(
        (i for i in range(len(palette)) if i != dominant), key=lambda i: -float(np.mean(palette[i]))
    )
    field = np.full((h, w), 255, np.uint8)
    field[active] = labels
    if len(palette) > 5:
        # Only suppress unsupported pixels. Palette labels have no ordinal meaning.
        best = np.zeros_like(field)
        mode = field.copy()
        for label in range(len(palette)):
            votes = cv.boxFilter((field == label).astype("uint8"), -1, (3, 3), normalize=False)
            win = (votes >= 5) & (votes > best)
            best[win] = votes[win]
            mode[win] = label
        field[active] = mode[active]
    for tol, area in ((0.7, 5), (1.0, 8), (1.2, 12), (1.5, 16), (2.25, 45), (3.25, 110), (5, 300)):
        if mask is None:
            base = rect(w, h, color(palette[dominant]))
        else:
            d = trace(mask, tol, area)
            if not d:
                return []
            base = dict(d=d, color=color(palette[dominant]))
        paths = [base]
        size = len(base["d"])
        for k in order:
            if counts[k] < area:
                continue
            d = trace(cv.compare(field, k, cv.CMP_EQ), tol, area)
            if d:
                paths.append(dict(d=d, color=color(palette[k])))
                size += len(d)
                if size > budget:
                    break
        if size <= budget:
            return paths
    raise ValueError("细节过多，轮廓超过安全预算。请换一个构图更简单的片段。")

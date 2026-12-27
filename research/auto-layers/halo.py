"""Measured neutral halo behind bright lettering on a dark, sparse field."""

from __future__ import annotations

import cv2 as cv
import numpy as np
import vectors


def fit(image: np.ndarray, glyphs: np.ndarray, budget: int) -> tuple[list, list, list] | None:
    h, w = image.shape[:2]
    base = np.median(image[::4, ::4], axis=(0, 1)).astype(int)
    if base.max() > 64 or not glyphs.any():
        return None
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    if np.median(gray[glyphs > 0]) < 190:
        return None
    distances = cv.distanceTransform(255 - glyphs, cv.DIST_L2, 5)
    # Medians reject isolated highlights. Require a supported gradient away from the edge.
    stops = np.unique(np.rint(np.geomspace(2, min(h, w) * 0.07, 11)).astype(int))
    if len(stops) < 6:
        return None
    profile = []
    for r in stops:
        samples = image[np.abs(distances - r) < 0.8]
        if len(samples) < 40:
            return None
        color = np.median(samples, axis=0).astype(int)
        if np.ptp(color) > 15 or np.mean(np.max(abs(samples - color), axis=1) < 20) < 0.8:
            return None
        profile.append(color)
    mean = np.mean(profile, axis=1)
    if (
        mean[0] - mean[-1] < 24
        or mean[-1] > base.mean() + 12
        or (np.diff(mean) > 3).any()
        or (np.diff(mean) < -2).sum() < 4
    ):
        return None
    plate = [vectors.rect(w, h, vectors.color(base))]
    halo = []
    for r, color in reversed(list(zip(stops, profile, strict=True))):
        if np.max(color - base) < 3:
            continue
        mask = cv.compare(distances, float(r), cv.CMP_LE)
        d = vectors.trace(mask, 0.85, 4, smooth=True)
        if d:
            halo.append(dict(d=d, color=vectors.color(color)))
    predicted = np.interp(distances, stops, mean)
    points = ((gray > predicted + 30) & (distances > 3)).astype(np.uint8)
    n, labels, stats, centers = cv.connectedComponentsWithStats(points)
    if n > 1500 or stats[1:, 4].sum() > 0.01 * points.size or (stats[1:, 4] > 80).any():
        return None
    # Only retain measured highlights. Group nearby brightnesses into editable fills.
    bright = np.bincount(labels.ravel(), weights=gray.ravel()) / np.maximum(stats[:, 4], 1)
    groups = {}
    for i in range(1, n):
        if stats[i, 4] == 1 and bright[i] < 88:
            continue
        x, y = centers[i] + 0.5
        r = max(0.55, np.sqrt(stats[i, 4] / np.pi))
        k = min(255, round(bright[i] / 32) * 32)
        # Compact four-quadratic contours with the measured centroid and area.
        groups.setdefault(k, []).append(
            f"M{x - r:.1f} {y:.1f}Q{x - r:.1f} {y - r:.1f} {x:.1f} {y - r:.1f}"
            f"Q{x + r:.1f} {y - r:.1f} {x + r:.1f} {y:.1f}"
            f"Q{x + r:.1f} {y + r:.1f} {x:.1f} {y + r:.1f}"
            f"Q{x - r:.1f} {y + r:.1f} {x - r:.1f} {y:.1f}Z"
        )
    flecks = [
        dict(d="".join(paths), color=vectors.color([k] * 3)) for k, paths in sorted(groups.items())
    ]
    if sum(len(q["d"]) for q in plate + halo + flecks) > budget:
        return None
    return plate, halo, flecks

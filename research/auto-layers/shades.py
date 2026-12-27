"""Budgeted vector fills for continuous-tone plates. No raster fallback."""

from __future__ import annotations

import cv2 as cv
import numpy as np


def _outline(contours, tree, tolerance, minimum):
    if tree is None:
        return ""
    keep = set()
    strings = []
    for i, contour in enumerate(contours):
        parent = tree[0, i, 3]
        if (parent >= 0 and parent not in keep) or cv.contourArea(contour) < minimum:
            continue
        p = cv.approxPolyDP(contour, tolerance, True)
        if len(p) < 3 or cv.contourArea(p) < 1:
            continue
        keep.add(i)
        # Coordinates of the 2x sampling grid are rounded only at serialization.
        xy = p[:, 0, :]
        if tolerance < 1.7:
            strings.append(
                "M"
                + "L".join(
                    f"{x // 2}{'.5' if x % 2 else ''} {y // 2}{'.5' if y % 2 else ''}"
                    for x, y in xy.tolist()
                )
                + "Z"
            )
        else:
            strings.append("M" + "L".join(f"{x} {y}" for x, y in ((xy + 1) // 2).tolist()) + "Z")
    return "".join(strings)


def fit(labels: np.ndarray, palette: np.ndarray, budget: int) -> list[tuple[int, str]]:
    """Reserve high precision for small islands with strong local contrast."""
    counts = np.bincount(labels.ravel(), minlength=len(palette))
    order = np.argsort(-counts, kind="stable").tolist()
    base = order[0]
    # A highly textured plate can yield hundreds of thousands of tiny contours.
    if cv.countNonZero(cv.morphologyEx(labels, cv.MORPH_GRADIENT, None)) > labels.size * 0.68:
        return []
    vertices = 0
    masks = []
    above = np.zeros_like(labels)
    tiny = np.ones((3, 3), np.uint8)
    y = cv.cvtColor(palette[labels], cv.COLOR_BGR2GRAY)
    contrast = cv.morphologyEx(y, cv.MORPH_GRADIENT, np.ones((5, 5), np.uint8))
    detail = contrast > 19
    for k in reversed(order[1:]):
        if counts[k] < 4:
            continue
        m = cv.compare(labels, k, cv.CMP_EQ)
        fine = cv.mean(contrast, mask=m)[0] > 24
        # Extend paint only into regions covered later. This avoids dark seams
        # when independently simplified contours share a long boundary.
        overlap = cv.dilate(m, tiny, iterations=1 if fine else 2)
        m |= overlap & above
        above |= m
        if not fine:
            m = np.where(detail, m, cv.GaussianBlur(m, (7, 7), 1.6))
        x0, y0, w, h = cv.boundingRect(m)
        cut = cv.resize(m[y0 : y0 + h, x0 : x0 + w], (2 * w, 2 * h), interpolation=cv.INTER_LINEAR)
        cut = cv.compare(cut, 95, cv.CMP_GT)
        contours, tree = cv.findContours(
            cut, cv.RETR_TREE, cv.CHAIN_APPROX_SIMPLE, offset=(2 * x0, 2 * y0)
        )
        vertices += sum(map(len, contours))
        if vertices > 850000 or len(contours) > 20000:
            return []
        masks.append((k, contours, tree, fine))
    for scale in (1, 1.42, 2, 3):
        result = [(base, "")]
        length = 64
        for k, contours, tree, fine in reversed(masks):
            d = _outline(
                contours, tree, (1.02 if fine else 1.55) * scale, (4 if fine else 12) * scale**2
            )
            if d:
                result.append((k, d))
                length += len(d)
                if length > budget:
                    break
        if length <= budget and len(result) > 1:
            return result
    return []

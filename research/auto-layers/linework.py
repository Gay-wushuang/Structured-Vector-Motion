"""Estimate flat paint and fine linework separately for illustrated material."""

from __future__ import annotations

import curves
import cv2 as cv
import numpy as np


def _relabel(img, mask, palette, labels, dark):
    # A transition colour rarely has a nearby solid 3x3 patch. Only consider
    # supported local paints, with exceptions for narrow dark ink and highlights.
    active = mask != 0
    field = np.full(mask.shape, 255, np.uint8)
    field[active] = labels
    pixels = img[active].astype(np.float32)
    luma = cv.cvtColor(img, cv.COLOR_BGR2GRAY)[active].astype(np.float32)
    best = np.full(len(labels), np.inf, np.float32)
    new = labels.copy()
    for k, c in enumerate(palette):
        offset = 0
        if k not in dark:
            core = cv.erode(cv.compare(field, k, cv.CMP_EQ), np.ones((3, 3), np.uint8))
            if cv.countNonZero(core) < 17:
                continue
            supported = cv.dilate(core, np.ones((7, 7), np.uint8))[active] != 0
            offset = np.where(supported, 0, 46000)
            if c.min() >= 235:
                offset = np.where((~supported) & (luma > 198), 1000, offset)
        else:
            offset = -300
        gray = float(c[0]) * 0.114 + float(c[1]) * 0.587 + float(c[2]) * 0.299
        cost = ((pixels - c) ** 2).sum(1) * 0.45 + 1.65 * (luma - gray) ** 2 + offset
        take = cost < best
        new[take] = k
        best[take] = cost[take]
    field[active] = new
    return field


def _pencil(img, active):
    # Narrow low-contrast strokes on a pale field (e.g. a chain or eyelid).
    # Require a brightness valley with support on opposite sides of the stroke.
    gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
    low = cv.erode(gray, np.ones((3, 3), np.uint8))
    neutral = (gray > 80) & (gray < 200) & (low > 65) & active & (np.ptp(img, axis=2) < 40)
    support = np.zeros_like(neutral)
    pad = cv.copyMakeBorder(gray, 2, 2, 2, 2, cv.BORDER_REPLICATE)
    h, w = gray.shape
    for x, y in ((2, 0), (0, 2), (2, 2), (-2, 2)):
        a = pad[2 + y : 2 + y + h, 2 + x : 2 + x + w]
        b = pad[2 - y : 2 - y + h, 2 - x : 2 - x + w]
        support |= np.minimum(a, b) > 224
    selected = neutral & support
    if not selected.any():
        return None
    lines = selected.astype(np.uint8) * 255
    lines = cv.morphologyEx(lines, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    lines[~active] = 0
    tone = np.percentile(img[selected], 25, axis=0).round().astype(np.uint8)
    return tone, lines


def _paint_masks(mask, field, palette, base, ink):
    active = mask != 0
    # Keep the light underpaint inside the silhouette so its rim cannot halo
    # a dark outline. Common edges of the upper fills overlap beneath the ink.
    kernel = np.ones((3, 3), np.uint8)
    inner = cv.erode(mask, kernel)
    boundary = cv.dilate(cv.compare(field, base, cv.CMP_EQ), kernel)
    yield palette[base], inner | (boundary & mask), 0.78, 9
    higher = field == ink
    layers = []
    tiny = np.ones((2, 2), np.uint8)
    for index in np.argsort(palette.mean(axis=1), kind="stable"):
        if index in (base, ink) or not (field == index).any():
            continue
        region = cv.compare(field, int(index), cv.CMP_EQ)
        overlap = cv.morphologyEx(region, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        overlap = cv.dilate(overlap, kernel)
        region[higher] = overlap[higher]
        higher |= field == index
        # Opposite origins cancel the half-pixel shift of an even kernel.
        region = cv.dilate(cv.erode(region, tiny, anchor=(0, 0)), tiny, anchor=(1, 1))
        region[~active] = 0
        difference = np.linalg.norm(palette[index].astype(float) - palette[base])
        layers.append((palette[index], region, 1.03, 32 if difference < 30 else 8))
    yield from reversed(layers)
    yield palette[ink], cv.compare(field, ink, cv.CMP_EQ), 0.64, 3


def separate(
    img: np.ndarray,
    filtered: np.ndarray,
    mask: np.ndarray | None,
    palette: np.ndarray,
    labels: np.ndarray,
    budget: int,
) -> list[tuple[np.ndarray, str]]:
    """Return editable paints in back-to-front order, or abstain on textured scenes."""
    dark = np.flatnonzero(palette.max(1) < 50)
    if len(dark) == 0 or len(dark) == len(palette):
        return []
    active = np.ones(img.shape[:2], bool) if mask is None else mask != 0
    if np.isin(labels, dark).mean() < 0.012:
        return []
    full_frame = mask is None
    if full_frame:
        mask = np.full(img.shape[:2], 255, np.uint8)
    # Avoid forcing a line-art interpretation on photographs and detailed textures.
    field = np.full(mask.shape, 255, np.uint8)
    field[active] = labels
    if np.count_nonzero(cv.morphologyEx(field, cv.MORPH_GRADIENT, None)[active]) > 0.56 * len(
        labels
    ):
        return []
    field = _relabel(filtered, mask, palette, labels, dark)
    ink = int(dark[np.argmin(palette[dark].sum(1))])
    field[np.isin(field, dark)] = ink
    # Some antialiased silhouette pixels are assigned to ink because their
    # other paint belongs to the background. Test the luminance on the exposed
    # side before tracing. Keep the observation mask unchanged for optical flow.
    if not full_frame:
        gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
        outside = cv.dilate(np.where(active, 0, gray).astype(np.uint8), np.ones((5, 5), np.uint8))
        fringe = (field == ink) & (outside > 0) & (gray > np.maximum(55, 0.64 * outside))
        field[fringe] = 255
        mask = mask.copy()
        mask[fringe] = 0
        active = mask != 0
    counts = np.bincount(field[active], minlength=len(palette))
    counts[ink] = 0
    if counts.max() < len(labels) * 0.05:
        return []
    base = int(np.argmax(counts * (1 + palette.mean(1) / 550)))
    layers = list(_paint_masks(mask, field, palette, base, ink))
    ink_index = len(layers) - 1
    pencil = _pencil(img, active)
    if pencil:
        layers.append((*pencil, 0.55, 2))
    # Spend the finer tolerance only if room remains for all colours.
    for scale in (0.65, 1.0, 1.48):
        remaining = budget
        paints = []
        try:
            for i, (paint, m, tol, minimum) in enumerate(layers):
                if not i and full_frame:
                    h, w = img.shape[:2]
                    path = f"M0 0L{w} 0L{w} {h}L0 {h}Z"
                    if len(path) > remaining:
                        return []
                else:
                    path = curves.trace(
                        m, tol * scale, max(2, minimum * scale * scale), budget=remaining
                    )
                if not path:
                    if not i or i == ink_index:
                        return []
                    continue
                remaining -= len(path)
                paints.append((paint, path))
        except curves.TooComplex:
            continue
        return paints
    return []

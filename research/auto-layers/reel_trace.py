"""Independent vector exposures with common shot paints and optional visible regions."""

from __future__ import annotations

import cv2 as cv
import halo
import numpy as np
import reel_palette
import vectors
import wordmark


def _family(bgr):
    h, s, v = map(int, cv.cvtColor(np.array([[bgr]], np.uint8), cv.COLOR_BGR2HSV)[0, 0])
    if v < 66:
        return "ink", "暗部"
    if s < 36:
        return ("lights", "高光") if v > 218 else ("neutral", "灰阶")
    if h < 9 or h >= 169:
        return "red", "红色"
    if h < 22:
        return "orange", "橙色"
    if h < 40:
        return "gold", "金黄"
    if h < 90:
        return "green", "青绿"
    if h < 119:
        return "skyblue", "天蓝"
    if h < 144:
        return "indigo", "靛蓝"
    return "pink", "紫红"


def _layer(key, name, paths):
    return dict(id=key, name=name, paths=paths)


def _title(frame):
    letters = wordmark.detect(frame[None])
    if not letters:
        return None
    h, w = frame.shape[:2]
    masks = np.maximum.reduce([a["mask"] for a in letters])
    glow = halo.fit(frame, masks, 270000)
    if glow:
        bg, shine, dots = glow
        layers = [_layer("plate", "底色", bg), _layer("glow", "字标光晕", shine)]
        if dots:
            layers.append(_layer("stars", "亮点", dots))
    else:
        # A single flat underpaint is appropriate only on a truly uniform field.
        tone = np.median(frame[::6, ::6], axis=(0, 1))
        deviation = cv.absdiff(frame, tuple(map(float, tone))).max(2)
        if np.mean((deviation > 16) & (cv.dilate(masks, None, iterations=4) == 0)) > 0.001:
            return None
        layers = [_layer("plate", "底色", [vectors.rect(w, h, vectors.color(tone))])]
    for i, letter in enumerate(letters, 1):
        d = vectors.glyph(wordmark.coverage(frame, letter))
        if not d:
            return None
        layers.append(_layer(f"glyph{i}", f"字形 {i}", [dict(d=d, color=letter["color"])]))
    return layers


def _path(m, offset, small=False):
    x, y, w, h = cv.boundingRect(m)
    if not w:
        return ""
    a = m[y : y + h, x : x + w]
    cut = cv.resize(a, (w * 2, h * 2), interpolation=cv.INTER_LINEAR)
    cut = cv.compare(cut, 95, cv.CMP_GT)
    edges, tree = cv.findContours(
        cut, cv.RETR_TREE, cv.CHAIN_APPROX_SIMPLE, offset=(2 * (x + offset[0]), 2 * (y + offset[1]))
    )
    if tree is None:
        return ""
    parts = []
    keep = set()
    for i, c in enumerate(edges):
        parent = tree[0, i, 3]
        if parent >= 0 and parent not in keep:
            continue
        area = cv.contourArea(c)
        if area < (3 if small else 8):
            continue
        p = cv.approxPolyDP(c, 1.12 if small else 1.45, True)
        if len(p) < 3 or cv.contourArea(p) < 1:
            continue
        keep.add(i)
        xy = p[:, 0, :].tolist()
        parts.append(
            "M"
            + "L".join(
                f"{x // 2}{'.5' if x % 2 else ''} {y // 2}{'.5' if y % 2 else ''}" for x, y in xy
            )
            + "Z"
        )
    return "".join(parts)


def _paint(field, palette, region, role, name):
    h, w = field.shape
    if region is not None:
        x, y, rw, rh = cv.boundingRect(region)
        if rw == 0:
            return []
        region = region[y : y + rh, x : x + rw]
        field = field[y : y + rh, x : x + rw].copy()
        field[region == 0] = 255
    else:
        x = y = 0
    counts = np.bincount(field.ravel(), minlength=256)[: len(palette)]
    primary = int(counts.argmax())
    paints = {}
    for k in np.argsort(-counts, kind="stable").tolist():
        if counts[k] < 3 or k == primary:
            continue
        group = (role, name) if region is not None else _family(palette[k])
        paints.setdefault(group, []).append(k)
    if region is None:
        groups = sorted(paints, key=lambda g: -int(counts[paints[g]].sum()))
        base = vectors.rect(w, h, vectors.color(palette[primary]))
        layers = [_layer("plate", "底色", [base])]
    else:
        groups = list(paints)
        d = _path(region, (x, y), True)
        if not d:
            return []
        base = dict(d=d, color=vectors.color(palette[primary]))
        layers = [_layer(role, name, [base])]
    # Paint across a shared edge only where a later fill will cover it.
    order = [k for g in groups for k in paints[g]]
    priority = np.zeros(256, np.uint8)
    priority[order] = np.arange(1, len(order) + 1)
    ranks = priority[field]
    for key, label in groups:
        paths = []
        for k in paints[(key, label)]:
            m = cv.compare(field, k, cv.CMP_EQ)
            above = cv.compare(ranks, int(priority[k]), cv.CMP_GT)
            m |= cv.dilate(m, None) & above
            d = _path(m, (x, y), region is not None or counts[k] < 900)
            if d:
                paths.append(dict(d=d, color=vectors.color(palette[k])))
        if region is not None:
            layers[0]["paths"].extend(paths)
        elif paths:
            layers.append(_layer(key, label + "色区", paths))
    return layers


def trace(frame: np.ndarray, palette: np.ndarray, lut: np.ndarray) -> dict:
    layers = _title(frame)
    if layers:
        return dict(layers=layers, method="lettering")
    import reel_regions

    return paint_frame(frame, palette, lut, reel_regions.detect(frame), [])


def paint_frame(
    frame: np.ndarray, palette: np.ndarray, lut: np.ndarray, regions: list, neighbors: list
) -> dict:
    smooth = cv.bilateralFilter(frame, 5, 24, 2)
    contrast = cv.morphologyEx(smooth, cv.MORPH_GRADIENT, np.ones((5, 5), np.uint8))
    broad = cv.GaussianBlur(smooth, (9, 9), 2.1)
    cv.copyTo(broad, cv.inRange(contrast, (0, 0, 0), (24, 24, 24)), smooth)
    field = reel_palette.index(smooth, lut)
    if regions:
        import reel_plate

        plate, surfaces, counts = reel_plate.complete(frame, regions, neighbors)
        # Only replace areas actually covered by a foreground surface.
        cover = np.maximum.reduce([m for _, _, m, _ in surfaces])
        clean = field.copy()
        cv.copyTo(reel_palette.index(plate, lut), cover, clean)
        layers = _paint(clean, palette, None, None, None)
        for role, name, mask, backing in surfaces:
            foreground = field
            if backing is not None:
                pixels, holes = backing
                foreground = field.copy()
                cv.copyTo(reel_palette.index(pixels, lut), holes, foreground)
            layers.extend(_paint(foreground, palette, mask, role, name))
        return dict(layers=layers, method="regions", completion=counts)
    return dict(layers=_paint(field, palette, None, None, None), method="palette")

"""Recover off-canvas strips only where later frames support the same planar fill."""

from __future__ import annotations

import cv2 as cv
import numpy as np
import vectors


def _strip(frames, poses, region, edge, palette):
    h, w = frames.shape[1:3]
    x0, y0, wide, high = region
    y, x = np.indices((high, wide), dtype=np.float32)
    x += x0
    y += y0
    by_row = wide == w
    anchor = np.broadcast_to(edge if by_row else edge[:, None], (high, wide))
    if np.count_nonzero(edge) < 64:
        return None
    first = np.zeros((high, wide, 3), np.uint8)
    seen = np.zeros((high, wide), np.uint8)
    count = seen.copy()
    for frame, (a, b, tx, ty) in zip(frames[1:], poses[1:], strict=True):
        u, v = a * x - b * y + tx, b * x + a * y + ty
        visible = (u >= 0) & (v >= 0) & (u <= w - 1) & (v <= h - 1) & (anchor > 0)
        if not visible.any():
            continue
        sample = cv.remap(frame, u, v, cv.INTER_LINEAR)
        fresh = visible & (seen == 0)
        first[fresh] = sample[fresh]
        count += visible & (cv.absdiff(sample, first).max(2) < 20)
        seen += visible
    supported = (count >= 2) & (count >= 0.7 * seen)
    if not supported.any():
        return None
    # Neighbouring pixels at the crop boundary constrain the extent of the object.
    # Reject a new background, even one that is stable in the sampled frames.
    ref = frames[0][y.astype(int).clip(0, h - 1), x.astype(int).clip(0, w - 1)]
    same = cv.absdiff(ref, first).max(2) < 35
    if np.count_nonzero(supported & same) < 0.78 * np.count_nonzero(supported):
        return None
    # A small icon at the cut can occlude just one column of the plate.
    # Permit a path around it through supported neighbours, never through
    # unsupported pixels. Only components touching the cut can contribute.
    _, labels = cv.connectedComponents(supported.astype(np.uint8), connectivity=4)
    start = -1 if min(x0, y0) < 0 else 0
    contact = labels[start] if by_row else labels[:, start]
    matches = same[start] if by_row else same[:, start]
    roots = np.unique(contact[matches & (contact > 0)])
    use = np.isin(labels, roots)
    pixels = first[use].astype(np.int32)
    if len(pixels) < 100:
        return None
    d = ((pixels[:, None, :] - palette) ** 2).sum(2)
    field = np.full((high, wide), -1, np.int16)
    field[use] = np.where(d.min(1) < 50**2, d.argmin(1), -1)
    return field


def recover(frames, mask, motion, paths, budget):
    """Append subpaths of existing paints. No invented colour or additional track."""
    if not motion or motion.get("method") != "planar-edges-v1" or budget < 128:
        return paths, {}
    h, w = mask.shape
    margin = min(96, min(h, w) // 10)
    if margin < 3:
        return paths, {}
    palette = np.array([list(bytes.fromhex(p["color"][1:]))[::-1] for p in paths], np.int32)
    regions = [
        ("top", (0, -margin, w, margin), mask[:3].min(0)),
        ("bottom", (0, h, w, margin), mask[-3:].min(0)),
        ("left", (-margin, 0, margin, h), mask[:, :3].min(1)),
        ("right", (w, 0, margin, h), mask[:, -3:].min(1)),
    ]
    result = [dict(p) for p in paths]
    measured = {}
    for side, box, edge in regions:
        field = _strip(frames, motion["values"], box, edge, palette)
        if field is None:
            continue
        for i, item in enumerate(result):
            shape = cv.compare(field, i, cv.CMP_EQ)
            d = vectors.trace(shape, 0.8, 8, offset=box[:2])
            if not d:
                continue
            budget -= len(d)
            if budget < 0:
                return paths, {}
            item["d"] += d
            measured[side] = measured.get(side, 0) + cv.countNonZero(shape)
    return result, measured

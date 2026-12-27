"""First-frame candidates for stationary, single-line lettering on a uniform field.

No OCR or identity. Sparse specks may remain on the plate. The short initial
temporal check is local evidence only, not a claim of whole-shot persistence.
"""

import cv2 as cv
import numpy as np


def _distance(frame, base):
    b, g, r = cv.split(cv.absdiff(frame, base))
    return cv.max(cv.max(b, g), r)


def _ink(frames):
    frame = frames[0]
    h, w = frame.shape[:2]
    step = max(1, min(h, w) // 160)
    sample = frame[::step, ::step]
    base = tuple(map(float, np.median(sample.reshape(-1, 3), axis=0)))
    if np.mean(_distance(sample, base) <= 18) < 0.85:
        return None
    distance = _distance(frame, base)
    peaks = distance[distance >= 64]
    if peaks.size < 0.002 * h * w:
        return None
    # A half-contrast boundary excludes both the glow and the antialias fringe.
    contrast = float(np.percentile(peaks, 90))
    if contrast < 105:
        return None
    threshold = contrast * 0.5
    mask = distance >= threshold
    if len(frames) > 1:
        # A later transition need not be part of the same composition. Keep only
        # supported pixels of the first exposure; do not invent the missing ones.
        prefix = frames[: min(len(frames), 5)]
        votes = mask.astype(np.uint8)
        reference = votes.copy()
        margin = max(2, round(0.015 * min(h, w)))
        for image in prefix[1:]:
            support = (_distance(image, base) >= threshold).astype(np.uint8)
            # Align small rigid jitter before intersecting the votes. No track
            # or position after the prefix is emitted.
            if np.count_nonzero(support != reference) > 0.02 * np.count_nonzero(reference):
                scores = cv.matchTemplate(np.pad(support, margin), reference, cv.TM_CCORR_NORMED)
                _, score, _, (x, y) = cv.minMaxLoc(scores)
                if score < 0.80:
                    return None
                transform = np.float32([[1, 0, margin - x], [0, 1, margin - y]])
                support = cv.warpAffine(support, transform, (w, h), flags=cv.INTER_NEAREST)
            votes += support
        mask &= votes >= 0.6 * len(prefix)
    return mask.astype(np.uint8)


def _line(stats, pixels):
    """Resolve aligned main components and unambiguous detached accents."""
    largest = int(stats[1:, 4].max())
    significant = np.flatnonzero(stats[1:, 4] >= max(12, 0.02 * largest)) + 1
    if not 3 <= len(significant) <= 64:
        return []
    height = float(np.percentile(stats[significant, 3], 75))
    main = [i for i in significant if stats[i, 3] >= 0.63 * height]
    if not 3 <= len(main) <= 32:
        return []
    main.sort(key=lambda i: stats[i, 0])
    if stats[main, 4].sum() < 0.002 * pixels or np.ptp(stats[main, 1]) > 0.24 * height:
        return []
    if np.ptp(stats[main, 1] + stats[main, 3]) > 0.2 * height:
        return []
    groups = {i: [i] for i in main}
    end = None
    for i in main:
        x, _, w, h, area = stats[i]
        if not 0.13 <= w / h <= 1.65 or not 0.12 < area / (w * h) <= 1:
            return []
        if end is not None and not -0.13 * height <= x - end <= 1.3 * height:
            return []
        end = x + w
    for index in significant:
        if index in groups:
            continue
        x, y, w, h, area = stats[index]
        owners = []
        for i in main:
            left, top, bw, bh, size = stats[i]
            if left < x + w / 2 < left + bw and top - 0.5 * height <= y <= top + bh:
                if area < 0.28 * size and w <= bw:
                    owners.append(i)
        if len(owners) != 1:
            return []
        groups[owners[0]].append(index)
    return list(groups.values())


def coverage(image: np.ndarray, item: dict) -> np.ndarray:
    """Estimate subpixel coverage only on the narrow rim of an observed glyph."""
    mask = item["mask"]
    x, y, w, h = cv.boundingRect(mask)
    roi = np.s_[max(y - 4, 0) : y + h + 4, max(x - 4, 0) : x + w + 4]
    m = mask[roi]
    tone = cv.cvtColor(image[roi], cv.COLOR_BGR2GRAY)
    rim = cv.dilate(m, None, iterations=3) > cv.dilate(m, None)
    if not rim.any():
        return mask
    paper = float(np.median(tone[rim]))
    ink = float(np.median(tone[m != 0]))
    if abs(ink - paper) < 70:
        return mask
    alpha = np.clip((tone.astype(float) - paper) * 255 / (ink - paper), 0, 255)
    alpha[cv.dilate(m, None) == 0] = 0
    alpha[cv.erode(m, None) != 0] = 255
    result = mask.copy()
    result[roi] = np.rint(alpha).astype(np.uint8)
    return result


def detect(frames: np.ndarray) -> list[dict]:
    """Return disjoint, left-to-right glyph masks in frames[0] or abstain."""
    if not isinstance(frames, np.ndarray) or frames.dtype != np.uint8 or frames.ndim != 4:
        raise ValueError("expected uint8 N x H x W x 3 BGR input")
    n, h, w, c = frames.shape
    if c != 3 or not 1 <= n <= 24 or min(h, w) < 1:
        raise ValueError("expected 1..24 non-empty BGR frames")
    mask = _ink(frames)
    if mask is None or not mask.any():
        return []
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    groups = _line(stats, mask.size)
    if not groups:
        return []
    owned = sum(int(stats[g, 4].sum()) for g in groups)
    if owned < 0.93 * cv.countNonZero(mask):
        return []
    results = []
    inks = []
    nontrivial = 0
    for group in groups:
        x, y, bw, bh, _ = stats[group[0]]
        if x == 0 or y == 0 or x + bw >= w or y + bh >= h:
            return []
        local = np.isin(labels, group).astype(np.uint8)
        core = cv.erode(local, np.ones((3, 3), np.uint8), iterations=max(1, int(0.035 * bh)))
        if cv.countNonZero(core) < max(10, 0.18 * cv.countNonZero(local)):
            return []
        colors = frames[0][core > 0].astype(np.int16)
        color = np.median(colors, axis=0)
        purity = np.mean(np.max(abs(colors - color), axis=1) < 25)
        if purity < 0.9:
            return []
        hull = cv.convexHull(cv.findNonZero(local))
        nontrivial += cv.countNonZero(local) < 0.90 * cv.contourArea(hull)
        inks.append(color)
        results.append(
            {
                "mask": local * 255,
                "kind": "glyph",
                "confidence": round(float(0.6 + 0.31 * purity), 3),
                "shadow": None,
            }
        )
    if nontrivial < 2:
        return []
    # Merge small compression-induced variations of a common fill.
    if np.ptp(inks, axis=0).max() <= 6:
        inks = [np.median(inks, axis=0)] * len(inks)
    for result, bgr in zip(results, inks, strict=True):
        result["color"] = "#" + "".join(f"{int(ch):02x}" for ch in bgr[::-1])
    return results

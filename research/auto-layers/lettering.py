"""Conservative screen-space overlay candidates. No recognition or identity claims.

Inputs are one shot, unchanged camera raster, fixed light or dark ink. There are
two independent shadow estimates: a consensus translation of a changing or
static reverse-polarity rim, and a single-shape contrast fit. The former records
the visible rim color as opaque. The latter assumes a neutral effect and uses
a nearby ring as a brightness proxy. Neither identifies original authoring
parameters. Confidence is a ranking heuristic, not a probability.
"""

import math

import cv2 as cv
import numpy as np


def _summarize(frames: np.ndarray, ref: int):
    """Streaming temporal votes. Keep moving foreground out of the static ink."""
    h, w = frames.shape[1:3]
    white = np.zeros((h, w), np.uint8)
    black = np.zeros_like(white)
    gray = np.zeros((h, w), np.float32)
    bright_flash = np.zeros_like(white)
    dim_flash = np.zeros_like(white)
    for i, frame in enumerate(frames):
        b, g, r = cv.split(frame)
        lo = cv.min(cv.min(b, g), r)
        hi = cv.max(cv.max(b, g), r)
        white += lo >= 179
        bright_flash += lo > 120
        dim_flash += hi < 135
        black += hi < 64
        gray += cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        if i == ref:
            light, dark = lo > 148, hi < 107
    n = len(frames)
    return [
        (
            (white >= 0.8 * n) & light,
            (black > 0.54 * n) & (bright_flash >= max(2, 0.07 * n)),
            gray / n,
        ),
        (
            (black >= 0.8 * n) & dark,
            (white > 0.54 * n) & (dim_flash >= max(2, 0.07 * n)),
            255 - gray / n,
        ),
    ]


def _hex(bgr):
    return "#" + "".join(f"{int(c):02x}" for c in bgr[::-1])


def _shift(mask, dx, dy):
    h, w = mask.shape
    return cv.warpAffine(mask.astype(np.uint8), np.float32([[1, 0, dx], [0, 1, dy]]), (w, h)) != 0


def _dilate(mask, radius):
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * radius + 1,) * 2)
    return cv.dilate(mask.astype(np.uint8), kernel) != 0


def _offset(mask, score, radius):
    """Maximize overlap of translated foreground with signed exterior evidence."""
    cost = cv.matchTemplate(
        np.pad(score.astype(np.float32), radius), mask.astype(np.float32), cv.TM_CCORR
    )
    _, strength, _, (x, y) = cv.minMaxLoc(cost)
    return x - radius, y - radius, strength


def _result(frame, mask, shadow, confidence, kind):
    return {
        "mask": mask.astype(np.uint8) * 255,
        "color": _hex(np.median(frame[mask], axis=0)),
        "confidence": float(confidence),
        "shadow": shadow,
        "kind": kind,
    }


def _clean(mask, minimum):
    _, lab, stats, _ = cv.connectedComponentsWithStats(mask.astype(np.uint8))
    return (lab != 0) & (stats[lab, 4] >= minimum)


def _aligned(candidates):
    """Require an axis-aligned peer of similar scale. Suppress off-line fragments."""
    bounds = [cv.boundingRect(q["mask"]) for q in candidates]
    keep = []
    for i, (x, y, w, h) in enumerate(bounds):
        for j, (a, b, u, v) in enumerate(bounds):
            if j == i or not 0.64 < max(w, h) / max(u, v) < 1.58:
                continue
            ex, ey = abs(x + w / 2 - a - u / 2), abs(y + h / 2 - b - v / 2)
            if (ex <= 0.28 * max(w, u) and ey < 2.9 * max(h, v)) or (
                ey <= 0.28 * max(h, v) and ex < 2.9 * max(w, u)
            ):
                keep.append(candidates[i])
                break
    return keep


def _shared_shadow(frame, ink, flash, temporal=True):
    """Use shadow as a second outline where a similarly colored object touches ink."""
    h, w = ink.shape
    count = int(flash.sum())
    if ink.mean() > 0.5 or count < max(40, 0.0004 * h * w) or count > 0.2 * h * w:
        return []
    dx, dy, _ = _offset(
        ink,
        flash * 1.0 - (0.10 if temporal else 0.34) * (~ink),
        max(4, min(48, min(h, w) // 24)),
    )
    length = math.hypot(dx, dy)
    if length < 2:
        return []
    seeds = _clean(ink & _shift(flash, -dx, -dy), max(4, round(length**2 * 0.22)))
    if seeds.sum() < (0.26 if temporal else 0.16) * count:
        return []
    radius = max(2, round(length * 0.92))
    _, ids, stats, _ = cv.connectedComponentsWithStats(_dilate(seeds, radius).astype(np.uint8))
    order = np.argsort(-stats[1:, 4])[:64] + 1
    candidates = []
    for cid in order:
        x, y, bw, bh, area = map(int, stats[cid])
        if area < 10 * length**2 or min(bw, bh) < 2.8 * length:
            continue
        pad = 2 * radius
        roi = np.s_[max(0, y - pad) : y + bh + pad, max(0, x - pad) : x + bw + pad]
        local = seeds[roi] & (ids[roi] == cid)
        if local.sum() < max(20, 0.065 * area):
            continue
        sx, sy, sw, sh = cv.boundingRect(local.astype(np.uint8))
        if not 0.22 < sw / sh < 4 or max(sw, sh) > 18 * length:
            continue
        # Expand away from the shadow, limiting leakage into adjacent flat whites.
        margin = max(1, round(length * 0.10))
        bound = np.zeros_like(local)
        bound[
            max(0, sy - margin - max(0, dy // 3)) : sy + sh + margin + max(0, -dy // 3),
            max(0, sx - margin - max(0, dx // 3)) : sx + sw + margin + max(0, -dx // 3),
        ] = True
        fill = ink[roi] & bound & _dilate(local, round(1.5 * length))
        # Discard disconnected fragments lacking a matching shadow witness.
        _, components = cv.connectedComponents(fill.astype(np.uint8))
        supported = np.bincount(components[local], minlength=components.max() + 1)
        fill &= supported[components] >= max(2, int(0.04 * length**2))
        # Recover clipped stroke tips only when the full component fits tightly.
        _, tracks, sizes, _ = cv.connectedComponentsWithStats(ink[roi].astype(np.uint8))
        fraction = np.bincount(tracks[fill], minlength=len(sizes)) / np.maximum(1, sizes[:, 4])
        whole = (fraction > 0.77) & (sizes[:, 4] < 1.15 * sw * sh)
        whole[np.unique(np.r_[tracks[0], tracks[-1], tracks[:, 0], tracks[:, -1], 0])] = False
        fill |= whole[tracks]
        if not 0.12 < fill.sum() / (sw * sh) < 1.3:
            continue
        exposed = _shift(fill, dx, dy) & ~ink[roi]
        witness = exposed & flash[roi]
        ratio = witness.sum() / max(1, exposed.sum())
        if ratio < (0.55 if temporal else 0.73):
            continue
        shadow = {
            "dx": dx,
            "dy": dy,
            "color": _hex(np.median(frame[roi][witness], axis=0)),
            "opacity": 1.0,
        }
        mask = np.zeros_like(ink)
        mask[roi] = fill
        candidates.append(_result(frame, mask, shadow, 0.5 + 0.42 * ratio, "glyph"))
        if len(candidates) == 32:
            break
    return _aligned(candidates)


def _colored_row(frame: np.ndarray, ink: np.ndarray) -> list[dict] | None:
    """Group stable light strokes by baseline, allowing gaps across the subject.

    Dilation joins disconnected stroke components only for grouping. The returned
    pixels stay strictly inside the original ink mask. None requests an alternate
    detector. An empty list explicitly rejects a weak row during a cut. The rim separates
    colored backdrops from bright flat areas bordered by line art.
    """
    height, width = ink.shape
    gap = max(1, round(min(height, width) / 240))
    _, labels, stats, _ = cv.connectedComponentsWithStats(_dilate(ink, gap).astype(np.uint8))
    candidates = []
    for cid in np.argsort(-stats[1:, 4])[:128] + 1:
        x, y, w, h, area = map(int, stats[cid])
        if area < max(48, 0.00025 * height * width):
            break
        if x == 0 or y == 0 or x + w >= width or y + h >= height or not 0.25 < w / h < 1.65:
            continue
        if h > 0.40 * height or h < 6 * gap:
            continue
        radius = max(3, round(h * 0.08))
        roi = np.s_[max(0, y - radius) : y + h + radius, max(0, x - radius) : x + w + radius]
        local = ink[roi] & (labels[roi] == cid)
        if not 0.13 < local.sum() / ((w - 2 * gap) * (h - 2 * gap)) < 0.85:
            continue
        fg = frame[roi][local]
        if fg.min(axis=1).mean() < 228 or fg.mean() < 235:
            continue
        rim = _dilate(local, radius) & ~_dilate(local, max(1, radius // 3))
        bg = frame[roi][rim]
        if not len(bg) or fg.mean() - bg.mean() < 45:
            continue
        # Weak temporal support along a bright edge is typical during a caption cut.
        adjacent = (frame[roi].min(axis=2) > 178) & _dilate(local, max(2, radius // 2))
        coverage = local.sum() / max(1, adjacent.sum())
        chromatic = (bg.max(axis=1) - bg.min(axis=1) > 55).mean()
        if chromatic < 0.76:
            continue
        candidates.append((cid, x + w / 2, y + h / 2, h, chromatic, coverage))
    keep = set()
    for cid, x, y, h, _, _ in candidates:
        aligned = [
            i
            for i, u, v, t, _, _ in candidates
            if abs(v - y) < 0.15 * h and 0.70 < t / h < 1.42 and abs(u - x) > 0.35 * h
        ]
        if len(aligned) >= 2:
            keep.add(cid)
    if len(keep) < 3:
        return None
    result = []
    for cid, _, _, _, chroma, coverage in candidates:
        if cid in keep and coverage >= 0.94:
            result.append(
                _result(frame, ink & (labels == cid), None, 0.54 + 0.29 * chroma, "glyph")
            )
            if len(result) == 32:
                break
    return result if len(result) >= 3 else []


def _static_shadow(mask, gray, inverted):
    """Compare the visible translated rim with nearby background, abstain on flat fields."""
    x, y, w, h = cv.boundingRect(mask.astype(np.uint8))
    radius = max(3, min(40, round(max(w, h) * 0.22)))
    pad = 2 * radius + 2
    roi = np.s_[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]
    fg, tone = mask[roi], gray[roi]
    distance = cv.distanceTransform((~fg).astype(np.uint8), cv.DIST_L2, 5)
    outside = tone[(distance >= radius * 0.6) & (distance <= radius * 1.5)]
    if outside.size < 20:
        return None
    base = float(np.mean(outside))
    if base < 15:
        return None
    score = np.clip(1 - tone / (0.69 * base), -1, 1)
    score[fg] = 0
    dx, dy, strength = _offset(fg, score, radius)
    if max(abs(dx), abs(dy)) in (0, radius):
        return None
    exposed = _shift(fg, dx, dy) & ~fg
    count = int(exposed.sum())
    if count < max(8, 0.03 * fg.sum()) or strength < 0.105 * count:
        return None
    shade = float(np.mean(tone[exposed]))
    if base - shade < 12 or shade > base * 0.72:
        return None
    return {
        "dx": dx,
        "dy": dy,
        "color": "#ffffff" if inverted else "#000000",
        "opacity": round(min(1.0, max(0.0, 1 - shade / base)), 3),
    }


def _static(frame, ink, gray, inverted):
    """Require an isolated large mark or a line of similarly sized high-contrast strokes."""
    h, w = ink.shape
    _, labels, stats, _ = cv.connectedComponentsWithStats(ink.astype(np.uint8))
    blobs = []
    for cid in np.argsort(-stats[1:, 4])[:160] + 1:
        x, y, bw, bh, area = map(int, stats[cid])
        if area < max(20, 0.00012 * h * w):
            break
        if x <= 0 or y <= 0 or x + bw >= w or y + bh >= h:
            continue
        if not 0.12 < area / (bw * bh) < 0.94 or not 0.12 < bw / bh < 5:
            continue
        if max(bw, bh) > 0.86 * min(h, w) or min(bw, bh) < 3:
            continue
        radius = max(2, min(16, round(max(bw, bh) * 0.055)))
        roi = np.s_[max(0, y - radius) : y + bh + radius, max(0, x - radius) : x + bw + radius]
        m = labels[roi] == cid
        edge = _dilate(m, radius) & ~m
        contrast = gray[roi][m].mean() - gray[roi][edge].mean()
        if contrast < 83 or np.mean(gray[roi][m] > 200) < 0.88:
            continue
        # A broad, cluttered rim is common along a silhouette or a garment.
        if area > 0.009 * h * w and gray[roi][edge].std() > 50:
            continue
        blobs.append((cid, x + bw / 2, y + bh / 2, bw, bh, area, float(contrast)))
    result = []
    for cid, x, y, bw, bh, area, contrast in blobs:
        near = 0
        for oid, u, v, ow, oh, *_ in blobs:
            if oid == cid:
                continue
            horizontal = abs(v - y) < 0.24 * bh and abs(u - x) < 3.1 * bh and 0.66 < oh / bh < 1.5
            vertical = abs(u - x) < 0.24 * bw and abs(v - y) < 3.1 * bw and 0.66 < ow / bw < 1.5
            near += int(horizontal or vertical)
        large = area > 0.009 * h * w and contrast >= 155 and area < 0.4 * h * w
        if near < 1 and not large:
            continue
        mask = labels == cid
        shadow = _static_shadow(mask, gray, inverted)
        result.append(
            _result(
                frame,
                mask,
                shadow,
                0.56 + min(0.25, contrast / 1000) + 0.09 * (shadow is not None),
                "mark" if large else "glyph",
            )
        )
        if len(result) == 32:
            break
    return _aligned(result) if len(result) > 1 else result


def _disjoint(candidates):
    """An ambiguous overlap never grants two owners to a visible pixel."""
    if not candidates:
        return []
    taken = np.zeros_like(candidates[0]["mask"])
    kept = []
    for q in sorted(candidates, key=lambda item: -item["confidence"]):
        if cv.countNonZero(cv.bitwise_and(taken, q["mask"])):
            continue
        kept.append(q)
        cv.bitwise_or(taken, q["mask"], dst=taken)
        if len(kept) >= 32:
            break
    return kept


def detect(frames: np.ndarray, ref: int) -> list[dict]:
    """Return screen-fixed overlay hypotheses in the reference frame only."""
    if not isinstance(frames, np.ndarray) or frames.ndim != 4 or frames.dtype != np.uint8:
        raise ValueError("frames must be a uint8 N x H x W x 3 BGR array")
    n, h, w, c = frames.shape
    if (
        isinstance(ref, (bool, np.bool_))
        or not 1 <= n <= 24
        or c != 3
        or min(h, w) < 1
        or not isinstance(ref, (int, np.integer))
        or not 0 <= ref < n
    ):
        raise ValueError("expected 1..24 non-empty BGR frames and a valid reference index")
    maps = _summarize(frames, ref)
    for ink, flash, _ in maps:
        strong = _shared_shadow(frames[ref], ink, flash)
        if strong:
            return _disjoint(strong)
    for ink, _, gray in maps:
        strong = _shared_shadow(frames[ref], ink, (gray < 40) & ~ink, False)
        if len(strong) >= 3:
            return _disjoint(strong)
    row = _colored_row(frames[ref], maps[0][0])
    if row is not None:
        return row
    hits = []
    for polarity, (ink, _, gray) in enumerate(maps):
        hits.extend(_static(frames[ref], ink, gray, bool(polarity)))
    return _disjoint(hits)

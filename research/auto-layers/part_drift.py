"""Reversible local deformation in a tracked coordinate system."""

from __future__ import annotations

import cv2 as cv
import numpy as np
from part_follow import _crop, project

STEP = 3


def _field(ref, g, coords):
    def calc(a, b):
        return cv.calcOpticalFlowFarneback(a, b, None, 0.5, 2, 13, 3, 5, 1.1, 0)

    f = calc(ref, g)
    back = calc(g, ref)
    p = coords + f
    inv = cv.remap(back, p, None, cv.INTER_LINEAR)
    err = cv.magnitude(*cv.split(inv + f))
    aligned = cv.remap(g, p, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101)
    photo = cv.blur(cv.absdiff(aligned, ref), (7, 7))
    ok = (photo < 17) & (err < 0.68) & (cv.magnitude(*cv.split(f)) < 6)
    return f[::STEP, ::STEP].copy(), ok[::STEP, ::STEP].copy()


def _prepare(gs, p, track, margin=9):
    x, y, w, h = p.box
    rect = x - margin, y - margin, w + 2 * margin, h + 2 * margin
    ref = _crop(gs[0], np.eye(2, 3), rect)
    coords = np.indices(ref.shape, dtype="f")[::-1].transpose(1, 2, 0).copy()
    island = cv.copyMakeBorder(p.mask, margin, margin, margin, margin, cv.BORDER_CONSTANT)
    area = cv.dilate(island, None, iterations=4)
    near = cv.dilate(ref, None, iterations=2) - cv.erode(ref, None, iterations=2)
    seeds = (area > 0) & (near > 38)
    shape = (len(gs), *seeds[::STEP, ::STEP].shape)
    motion = np.zeros((*shape, 2), "f")
    valid = np.zeros(shape, bool)
    crops = []
    for i, obs in enumerate(track["observations"]):
        if obs is None:
            crops.append(None)
            continue
        tile = _crop(gs[i], np.array(obs["motion"]), rect)
        crops.append(tile)
        motion[i], valid[i] = _field(ref, tile, coords)
    return motion, valid, seeds[::STEP, ::STEP], rect, crops, area


def _norm(a):
    return np.sqrt((a * a).sum(axis=-1))


def _drift(motion, valid, seeds, d):
    # The two anchor pairs must independently see the same local shape.
    # No interpolation past a lost part.
    c = motion[d:-d]
    left, right = motion[: -2 * d], motion[2 * d :]
    earlier, later = motion[2 : 2 - 2 * d], motion[2 * d - 2 : -2]
    baseline = (left + right + earlier + later) * 0.25
    offset = c - baseline
    amp = _norm(offset)
    stable = (
        (_norm(left - right) < 0.63)
        & (_norm(earlier - left) < 0.42)
        & (_norm(later - right) < 0.42)
    )
    stable &= (
        valid[d:-d]
        & valid[: -2 * d]
        & valid[2 * d :]
        & valid[2 : 2 - 2 * d]
        & valid[2 * d - 2 : -2]
    )
    good = valid.any(axis=(1, 2))
    skip = np.convolve(np.int32(~good), np.ones(2 * d + 1, int), "valid") > 0
    stable[skip] = False
    drift = np.zeros_like(motion)
    drift[d:-d] = offset
    score = np.zeros(valid.shape, "f")
    score[d:-d] = amp * (stable & seeds[None] & (amp > 0.47) & (amp < 4.2))
    return score, drift


def _runs(score, drift, d):
    # A spatially supported excursion in the same direction for >=4 frames.
    size = score.shape
    count = np.stack(
        [
            cv.boxFilter(
                (s > 0).astype("f"), -1, (5, 5), normalize=False, borderType=cv.BORDER_CONSTANT
            )
            for s in score
        ]
    )
    score[count < 4] = 0
    good = score > 0
    turns = (drift[:-1] * drift[1:]).sum(axis=-1) > 0
    same = good[:-1] & good[1:] & turns
    seeds = same[:-2] & same[1:-1] & same[2:]
    if not seeds.any():
        return []
    selected = np.zeros_like(good)
    for phase in range(4):
        selected[phase : phase + len(seeds)] |= seeds
    candidates = []
    for y, x in zip(*np.where(selected.any(axis=0)), strict=True):
        edges = np.diff(np.r_[0, selected[:, y, x], 0])
        for start, stop in zip(
            np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True
        ):
            if stop - start > 2 * d:
                continue
            seq = score[start:stop, y, x]
            peak = int(start + seq.argmax())
            if seq.max() < 0.68:
                continue
            weight = float(np.mean(seq) * np.sqrt(stop - start))
            candidates.append((weight, int(start), int(stop), peak, int(x), int(y)))
    out = []
    for c in sorted(candidates, reverse=True):
        _, lo, hi, _, x, y = c
        if any(
            min(hi, end + 2) > max(lo, begin - 2) and np.hypot(x - u, y - v) < 10
            for _, begin, end, _, u, v in out
        ):
            continue
        out.append(c)
        if len(out) >= max(3, size[0] // 10):
            break
    return out


def _patch(c, score, drift, motion, rect, crops, area, track, d, references=None):
    # A displacement is applied to the current exposure, never by painting
    # the reference frame over the current highlights and texture.
    _, start, stop, peak, u, v = c
    # Strong broad excursions need room to taper across the full bend.
    span = 12 if score[peak, v, u] > 2.2 else 6
    radius = span * STEP + 2
    x0, y0 = max(0, u - span), max(0, v - span)
    x1, y1 = min(score.shape[2], u + span + 1), min(score.shape[1], v + span + 1)
    grid = np.s_[y0:y1, x0:x1]
    y, x = v * STEP, u * STEP
    t, left = max(0, y - radius), max(0, x - radius)
    b, r = min(y + radius + 1, area.shape[0]), min(x + radius + 1, area.shape[1])
    win = np.s_[t:b, left:r]
    cy, cx = np.ogrid[t:b, left:r]
    radial = np.clip((radius - 1 - np.hypot(cx - x, cy - y)) / (span + 2), 0, 1).astype("f")
    radial *= cv.GaussianBlur(area.astype("f"), (7, 7), 1.5)[win]
    axes = np.indices((b - t, r - left), dtype="f")[::-1].transpose(1, 2, 0) + np.float32([left, t])
    lookup = axes / STEP - [x0, y0]
    lookup = lookup.astype("f")
    patches = []
    for i in range(start, stop):
        axis = drift[i, v, u]
        # Require locally moving ink surrounded by a largely stable part.
        valid = (score[i][grid] > 0) & ((drift[i][grid] @ axis) > 0)
        if valid.sum() < 4 or valid.sum() > valid.size * 0.65:
            continue
        shift = drift[i][grid]
        norm = _norm(shift)
        a = motion[i][grid]
        predicted = a - shift
        # displacement in reference coordinates -> current coordinates
        warped = (
            lookup
            - cv.remap(predicted, lookup, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
            / STEP
        )
        dense = cv.remap(shift * valid[:, :, None], warped, None, cv.INTER_LINEAR)
        dense = cv.GaussianBlur(dense, (5, 5), 1)
        fade = min(1, (i - start + 1) * 0.5, (stop - i) * 0.5)
        current = crops[i][win]
        if references is None:
            donor_a, donor_b = crops[i - d][win], crops[i + d][win]
        else:
            donor_a, donor_b = (ref[win] for ref in references)
        mean = cv.addWeighted(donor_a, 0.5, donor_b, 0.5, 0)
        # Allow a coherent bent edge to move as a whole. The second flow
        # sees the two bracketing exposures instead of the first exposure.
        fine = cv.calcOpticalFlowFarneback(mean, current, None, 0.5, 2, 11, 3, 5, 1.1, 0)
        amp = _norm(fine)
        strength = _norm(dense)
        coherent = (fine @ axis > 0) & (amp < 4.2) & (amp > 0.27)
        adjacent = cv.dilate(np.uint8(strength > 0.19), None, iterations=5) > 0
        weight = (0.72 * coherent * adjacent).astype("f")[:, :, None]
        dense = dense * (1 - weight) + fine * weight
        dense *= radial[:, :, None] * (0.86 * fade)
        # Occlusion guard including unsaturated lights.
        diff = cv.blur(cv.absdiff(donor_a, donor_b), (5, 5))
        dense[diff > 16] = 0
        mask = cv.magnitude(*cv.split(dense)) > 0.09
        if mask.sum() < 10:
            continue
        candidate = cv.remap(
            crops[i], axes + dense, None, cv.INTER_CUBIC, borderMode=cv.BORDER_REFLECT_101
        )
        before = float(cv.absdiff(current, mean)[mask].mean())
        after = float(cv.absdiff(candidate, mean)[mask].mean())
        if after > before * 0.92 or before < 4:
            continue
        obs = track["observations"][i]
        m = np.array(obs["motion"])
        centre = np.rint(project(m, np.array([rect[0] + x, rect[1] + y]))).astype(int)
        patches.append(
            (
                i,
                centre.tolist(),
                dense,
                m,
                (rect[0] + left, rect[1] + t),
                before,
                after,
                float(norm[v - y0, u - x0]),
            )
        )
    return patches


def detect(gs, p, track):
    d = min(13, (len(gs) - 1) // 4)
    if d < 6:
        return []
    motion, valid, seeds, rect, crops, area = _prepare(gs, p, track)
    score, drift = _drift(motion, valid, seeds, d)
    runs = _runs(score, drift, d)
    events = []
    for c in runs:
        patches = _patch(c, score, drift, motion, rect, crops, area, track, d)
        # Split on any rejected frame. Never imply a fix inside a gap.
        groups = []
        for item in patches:
            if not groups or item[0] != groups[-1][-1][0] + 1:
                groups.append([])
            groups[-1].append(item)
        for group in groups:
            if len(group) < 4:
                continue
            peak = max(group, key=lambda t: t[5] - t[6])
            i, (x, y) = peak[:2]
            rad = 38 if max(peak[2].shape[:2]) > 41 else 20
            x0, y0 = max(0, x - rad), max(0, y - rad)
            event = dict(
                start=group[0][0],
                end=group[-1][0],
                frame=i,
                kind="warp",
                action="repair",
                box=[
                    x0,
                    y0,
                    min(2 * rad + 1, gs[0].shape[1] - x0),
                    min(2 * rad + 1, gs[0].shape[0] - y0),
                ],
                track=track["id"],
                pixels=0,
                donors=[i - d, i - d + 2, i + d - 2, i + d],
                peakOffset=round(max(t[7] for t in group), 3),
                reason="部件整体运动已扣除，局部轮廓持续偏离，前后两侧形状一致",
            )
            events.append((event, group))
    return events

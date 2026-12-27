"""Shot-local, observation-only structural references and long excursions."""

from __future__ import annotations

import base64
from dataclasses import dataclass

import cv2 as cv
import numpy as np
import part_drift as pd


@dataclass
class Bank:
    ids: list[int]
    ref: np.ndarray
    stable: np.ndarray
    visible: np.ndarray


def gallery(crops, area, visible):
    # Equal time bins prevent a long freeze from claiming every support.
    # Keep a representative exposure with real edges, not the sharpest noise.
    ids = []
    for chunk in np.array_split(np.arange(len(crops)), min(len(crops), 18)):
        choices = chunk[visible[chunk]]
        if not len(choices):
            continue
        tiles = crops[choices, ::3, ::3]
        good = area[::3, ::3] > 0
        typical = np.median(tiles, 0)
        distances = np.mean(np.abs(tiles - typical)[:, good], 1)
        ids.append(int(choices[np.argmin(distances)]))
    values = crops[ids]
    ref = np.median(values, 0).astype("B")
    confidence = (np.abs(values.astype("i2") - ref) <= 20).mean(0)
    stable = (confidence >= 0.6) & (area > 0)
    return Bank(ids, ref, stable, visible)


def preview(bank, track, rect, frames, area):
    if len(bank.ids) < 4:
        return None
    w, h = rect[2:]
    scale = min(1, 192 / max(w, h))
    size = max(1, round(scale * w)), max(1, round(scale * h))
    colors = []
    for i in bank.ids:
        # A numerical border for optical flow is not an observation.
        # Render out-of-frame context as dark matte, never reflected ink.
        pose = np.array(track["observations"][i]["motion"])
        pose[:, 2] += pose[:, :2] @ rect[:2]
        tile = cv.warpAffine(
            frames[i],
            pose,
            (w, h),
            flags=cv.INTER_LINEAR | cv.WARP_INVERSE_MAP,
            borderMode=cv.BORDER_CONSTANT,
            borderValue=(33, 24, 17),
        )
        colors.append(cv.resize(tile, size, interpolation=cv.INTER_AREA))
    med = np.median(colors, 0).astype("B")
    stable = cv.resize(bank.stable.astype("B"), size, interpolation=cv.INTER_NEAREST)
    # The dimmed portion is context, not a guess at a hidden surface.
    med[stable == 0] //= 4
    ok, encoded = cv.imencode(".png", np.hstack((colors[0], med, colors[-1])))
    if not ok:
        raise ValueError("不能写入结构参考图")
    return dict(
        early=bank.ids[0],
        late=bank.ids[-1],
        seen=len(bank.ids),
        anchors=bank.ids,
        coverage=round(float(bank.stable.sum() / np.count_nonzero(area)), 4),
        png=base64.b64encode(encoded).decode("ascii"),
    )


def spans(mask):
    edges = np.diff(np.r_[0, mask.astype(int), 0])
    return zip(
        np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist(), strict=True
    )


def fields(bank, motion, valid, seeds):
    ids = bank.ids
    # Match only material coordinates whose reference is seen on at
    # least half the visits. Missing LK or flow is never zero motion.
    values = motion[ids]
    use = valid[ids]
    count = use.sum(0)
    centre = use.shape[0] // 2
    active = (count > centre) & seeds
    ordered = np.sort(np.where(use[:, :, :, None], values, np.inf), axis=0)
    y, x = np.indices(seeds.shape)
    baseline = ordered[count // 2, y, x].copy()
    baseline[~active] = 0
    diff = motion - baseline
    amp = pd._norm(diff)
    calm = (amp[ids] < 0.45) & use
    supported = (calm.sum(0) >= max(4, len(ids) // 3)) & active
    score = amp * (supported[None] & valid & (amp < 4.4))
    return score, diff


def excursions(score, diff, valid, bank):
    # Collect persistent offset episodes, then check for a localized
    # displacement, a quiet interval on both sides and absence of repeats.
    candidates = []
    n = len(score)
    on = score > 0.51
    for v, u in zip(*np.where(on.sum(0) >= 17), strict=True):
        u, v = int(u), int(v)
        raw = score[:, v, u]
        active = cv.morphologyEx(
            on[:, v, u].astype("B")[:, None], cv.MORPH_CLOSE, np.ones((3, 1), "B")
        )[:, 0]
        for a, b in spans(active):
            if (
                b - a < 18
                or b - a > 0.57 * n
                or a < 7
                or b > n - 7
                or not bank.visible[a - 6 : b + 6].all()
            ):
                continue
            axis = np.median(diff[a:b, v, u], axis=0)
            mag = float(np.linalg.norm(axis))
            if mag < 0.68 or (raw[a:b] > 0.48).mean() < 0.86:
                continue
            unit = axis / mag
            along = diff[:, v, u] @ unit
            if (along[a:b] > 0.4).mean() < 0.9:
                continue
            left = np.arange(max(0, a - 20), a - 2)
            right = np.arange(b + 2, min(n, b + 20))

            def quiet(idx, raw=raw, v=v, u=u):
                return idx[(raw[idx] < 0.4) & valid[idx, v, u]]

            lo, hi = quiet(left), quiet(right)
            if min(len(lo), len(hi)) < 4:
                continue
            # Strong repeated oscillations or an independently sliding
            # silhouette are not evidence of a structural violation.
            outside = np.r_[along[:a], along[b:]]
            if (np.abs(outside) > 0.68 * mag).mean() > 0.16:
                continue
            win = np.s_[max(0, v - 4) : v + 5, max(0, u - 4) : u + 5]
            around = score[:, win[0], win[1]]
            aligned = diff[:, win[0], win[1]] @ unit
            support = (aligned[a:b] > 0.39) & (around[a:b] > 0)
            if (support.sum((1, 2)) >= 4).mean() < 0.8:
                continue
            weight = mag * np.sqrt(b - a)
            peak = a + int(np.argmax(raw[a:b]))
            donors = [
                int(lo[0]),
                int(lo[len(lo) // 2]),
                int(lo[-1]),
                int(hi[0]),
                int(hi[len(hi) // 2]),
                int(hi[-1]),
            ]
            candidates.append(((float(weight), a, b, peak, u, v), donors))
    selected = []
    for candidate, donors in sorted(candidates, reverse=True):
        _, a, b, _, x, y = candidate
        if any(
            a < e + 3 and b > s - 3 and np.hypot(x - u, y - v) < 9
            for (_, s, e, _, u, v), _ in selected
        ):
            continue
        selected.append((candidate, donors))
        if len(selected) == 10:
            break
    return selected


def _regularize(group):
    # The patch grid is fixed in material coordinates. Smooth the
    # displacement, never the video or its texture. Leave holes masked.
    shifts = np.stack([item[2] for item in group])
    norm = pd._norm(shifts)
    mean = np.zeros_like(shifts)
    padded = np.pad(shifts, ((2, 2), (0, 0), (0, 0), (0, 0)))
    for i, w in enumerate((1, 4, 6, 4, 1)):
        mean += w * padded[i : i + len(group)] / 16
    mean[(shifts * mean).sum(3) <= 0] = 0
    # Do not extrapolate a weak displacement onto a neighboring feature.
    support = np.clip((norm - 0.1) / 0.4, 0, 1)
    out = []
    for i, row in enumerate(group):
        dense = mean[i] * support[i, :, :, None]
        out.append((*row[:2], dense, *row[3:]))
    return out


def bends(track, bank, prepared):
    motion, valid, seeds, rect, crops, area = prepared
    score, diff = fields(bank, motion, valid, seeds)
    score[score < 0.31] = 0
    for key, donors in excursions(score, diff, valid, bank):
        _, a, b, peak, x, y = key
        # Use independent before and after stacks. The track must be
        # genuinely observed throughout, including the reference poses.
        if not bank.visible[donors[0] : donors[-1] + 1].all():
            continue
        refs = [np.median(crops[idx], axis=0).astype("B") for idx in (donors[:3], donors[3:])]
        patches = pd._patch(key, score, diff, motion, rect, crops, area, track, None, refs)
        if len(patches) < max(18, (b - a) * 0.75):
            continue
        groups = []
        for item in patches:
            if not groups or item[0] != groups[-1][-1][0] + 1:
                groups.append([])
            groups[-1].append(item)
        group = max(groups, key=len)
        if len(group) < max(18, (b - a) * 0.7):
            continue
        yield _regularize(group), donors

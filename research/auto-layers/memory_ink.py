"""Recover a stationary, short stroke or gap revealed on both sides of a long interval."""

from __future__ import annotations

import cv2 as cv
import numpy as np
from auto_anomaly import _topology
from ink_motion import gray
from structure_memory import spans


def seeds(bank, crops, area):
    # Search for persistent signed changes anchored to material coordinates.
    # Local maxima are temporal lower bounds, not single-frame noise peaks.
    n, h, w = crops.shape
    if n < 35 or min(h, w) < 25:
        return
    ids = np.flatnonzero(bank.visible)
    step = 3
    tiles = crops[::step].astype("i2")
    delta = tiles - bank.ref
    delta[~bank.visible[::step]] = 0
    texture = cv.dilate(bank.ref, None, iterations=5) - cv.erode(bank.ref, None, iterations=5)
    ok = bank.stable & (texture >= 45) & (area > 0)
    for sign in (1, -1):
        score = sign * delta
        persistent = np.zeros((h, w), "i2")
        for t in range(2, len(score) - 7, 2):
            np.maximum(persistent, score[t : t + 5].min(0), out=persistent)
        persistent[~ok] = 0
        img = np.maximum(0, persistent).astype("B")
        yy, xx = np.where((img >= 40) & (img == cv.dilate(img, None, iterations=3)))
        chosen = []
        for k in np.argsort(-img[yy, xx].astype(int), kind="stable")[:70]:
            x, y = int(xx[k]), int(yy[k])
            if min(x, y, w - 1 - x, h - 1 - y) < 11 or any(
                np.hypot(x - u, y - v) < 6 for u, v in chosen
            ):
                continue
            raw = (crops[:, y, x].astype("i2") - int(bank.ref[y, x])) * sign
            active = (raw > max(28, int(img[y, x]) * 0.4)) & bank.visible
            active = cv.morphologyEx(
                active.astype("B")[:, None], cv.MORPH_CLOSE, np.ones((3, 1), "B")
            )[:, 0]
            for a, b in spans(active):
                if (
                    not 18 <= b - a <= n * 0.55
                    or a < 6
                    or b > n - 6
                    or not bank.visible[a - 6 : b + 6].all()
                ):
                    continue
                prior = ids[(ids < a - 1) & (ids >= a - 18)]
                later = ids[(ids > b) & (ids <= b + 17)]

                def matching(arr, raw=raw):
                    v = arr[np.abs(raw[arr]) < 22]
                    return (
                        v[np.linspace(0, len(v) - 1, 3, dtype=int)].tolist() if len(v) >= 4 else []
                    )

                donors = matching(prior) + matching(later)
                if len(donors) == 6:
                    chosen.append((x, y))
                    yield x, y, a, b, sign, donors


def check(crops, x, y, a, b, sign, donors):
    r = min(18, x, y, crops.shape[2] - x - 1, crops.shape[1] - y - 1)
    tile = crops[:, y - r : y + r + 1, x - r : x + r + 1]
    ref = np.median(tile[donors], 0).astype("B")
    bad = np.median(tile[a:b:2], 0).astype("B")
    gap = sign * (bad.astype("i2") - ref)
    _, labels = cv.connectedComponents(np.uint8(gap >= 28))
    if not labels[r, r]:
        return None
    core = labels == labels[r, r]
    ys, xs = np.where(core)
    if not 6 <= len(xs) <= 136 or max(np.ptp(xs), np.ptp(ys)) > 19:
        return None
    # A change of topology, not just a shifted line or a diffuse light.
    centre = np.array([xs.mean(), ys.mean()])
    k = np.argmin((xs - centre[0]) ** 2 + (ys - centre[1]) ** 2)
    u, v = int(xs[k]), int(ys[k])
    if min(u, v, 2 * r - u, 2 * r - v) < 6:
        return None
    boundary = cv.dilate(core.astype("B"), None, iterations=2) > 0
    outer = ~boundary
    if (gap[boundary] < -34).sum() > max(3, len(xs) * 0.2):
        return None
    if cv.absdiff(ref, bad)[outer].mean() > 8:
        return None
    start, end = (ref, bad) if sign > 0 else (bad, ref)
    if int(end[v, u]) - int(start[v, u]) < 42:
        return None

    def topology(i, j, level):
        for rad in (8, 11, 15):
            box = np.s_[max(0, v - rad) : v + rad + 1, max(0, u - rad) : u + rad + 1]
            if _topology(i[box], j[box], min(v, rad), min(u, rad), level):
                return True
        return False

    for weight in (0.5, 0.35, 0.65):
        cut = int(start[v, u] + weight * int(gap[v, u]))
        if not topology(start, end, cut):
            continue
        if not all(
            topology(tile[i], bad, cut) if sign > 0 else topology(bad, tile[i], cut) for i in donors
        ):
            continue
        # A traveling occluder causes a changing silhouette, often with
        # different contrast. Refuse to paste over even one such exposure.
        current = tile[a:b]
        # Allow contrast and subpixel phase observed on the same material.
        # Compare to the observed range, not the single median exposure.
        samples = tile[donors]
        surface = np.abs(current.astype("i2") - np.clip(current, samples.min(0), samples.max(0)))
        if surface[:, outer].mean(1).max() > 11 or (surface[:, outer] > 50).mean(1).max() > 0.06:
            return None
        if np.max(np.abs(current[:, core].astype("i2") - bad[core]).mean(1)) > 26:
            return None
        connected = [topology(ref, t, cut) if sign > 0 else topology(t, ref, cut) for t in current]
        if np.mean(connected) < 0.9:
            continue
        return dict(
            cx=x + u - r,
            cy=y + v - r,
            x=x - r,
            y=y - r,
            core=core,
            cut=cut,
            sign=sign,
            donors=donors,
            start=a,
            stop=b,
        )
    return None


def restore(frames, rect, track, case):
    """Transport only the supported ink pixels. Require a connected result."""
    sign, donors = case["sign"], case["donors"]

    def pose(k):
        return np.vstack((track["observations"][k]["motion"], [0, 0, 1]))

    anchor = np.array([case["cx"] + rect[0], case["cy"] + rect[1], 1.0])
    origin = [case["x"] + rect[0], case["y"] + rect[1]]
    full = cv.dilate(case["core"].astype("B"), None)
    radius = 16
    grid = np.indices((2 * radius + 1, 2 * radius + 1), dtype="f")[::-1].transpose(1, 2, 0) - radius
    samples = []
    for i in range(case["start"], case["stop"]):
        m = pose(i)
        u, v = np.rint(m[:2] @ anchor).astype(int).tolist()
        if min(u, v, frames[i].shape[0] - v - 1, frames[i].shape[1] - u - 1) < radius:
            return None
        region = np.s_[v - radius : v + radius + 1, u - radius : u + radius + 1]
        patch = frames[i][region]
        inv = cv.invertAffineTransform(m[:2])
        local = (grid + [u, v]) @ inv[:, :2].T + inv[:, 2]
        inside = cv.remap(full, (local - origin).astype("f"), None, cv.INTER_NEAREST) > 0

        def sample(j, local=local):
            p = pose(j)
            xy = local @ p[:2, :2].T + p[:2, 2]
            if (xy.min((0, 1)) < 2).any() or (
                xy.max((0, 1)) > np.array(frames[j].shape[1::-1]) - 3
            ).any():
                return None
            return cv.remap(
                frames[j],
                xy.astype("f"),
                None,
                cv.INTER_LINEAR if sign > 0 else cv.INTER_CUBIC,
                borderMode=cv.BORDER_CONSTANT,
            )

        available = [sample(j) for j in donors]
        if any(value is None for value in available):
            return None
        donor = np.stack(available)
        ref = np.median(donor, axis=0).astype("B")
        obs = gray(patch)
        change = sign * (obs.astype("i2") - gray(ref))
        strong = np.stack([sign * (obs.astype("i2") - gray(d)) > 17 for d in donor])
        supported = (strong[:3].sum(0) >= 2) & (strong[3:].sum(0) >= 2)
        _, cc = cv.connectedComponents(np.uint8((change > 22) & inside & supported))
        active = cc[radius, radius]
        if not active:
            return None
        mask = cc == active
        if mask.sum() < 4 or np.ptp(patch[mask], axis=1).mean() > 85:
            return None
        result = patch.copy()
        result[mask] = ref[mask]
        a, b = (gray(result), obs) if sign > 0 else (obs, gray(result))

        # Verify the local connection on the *rendered* native pixels.
        def check(rad, a=a, b=b):
            box = np.s_[radius - rad : radius + rad + 1, radius - rad : radius + rad + 1]
            return _topology(a[box], b[box], rad, rad, case["cut"])

        if not any(check(r) for r in (8, 11, 15)):
            return None
        samples.append((i, [u, v], region, result, mask))
    return samples

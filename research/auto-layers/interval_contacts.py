"""Temporal contact hypotheses for illustrated shots, from original pixels only."""

from __future__ import annotations

import cv2 as cv
import numpy as np
from auto_anomaly import _topology
from ink_motion import gray

_RADIUS = 15


def _discover(images, t):
    """Propose thin new dark paths with lighter flanks and two opposite dark arms."""
    now = images[t]
    h, w = now.shape
    radius = min(8, t, len(images) - 1 - t)
    if radius < 2:
        return []
    fx, fy = np.meshgrid(np.arange(w, dtype="f"), np.arange(h, dtype="f"))
    scale = 3 if min(h, w) > 300 else 2
    reduced = (w // scale, h // scale)
    coarse = cv.resize(now, reduced, interpolation=cv.INTER_AREA)
    dis = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
    aligned = []
    for k in (t - radius, t + radius):
        donor = cv.resize(images[k], reduced, interpolation=cv.INTER_AREA)
        flow = cv.resize(dis.calc(coarse, donor, None), (w, h))
        dx, dy = cv.split(flow)
        aligned.append(cv.remap(images[k], fx + scale * dx, fy + scale * dy, cv.INTER_LINEAR))
    limit = cv.min(*aligned)
    diff = cv.subtract(limit, now)
    low = cv.erode(now, None)
    thin = np.zeros_like(now)

    # Sample sparse orientations without wrapping image boundaries.
    def shift(source, x, y):
        return source[6 + y : h - 6 + y, 6 + x : w - 6 + x]

    center = shift(now, 0, 0)
    for u, v in ((6, 0), (6, 2), (4, 4), (2, 6), (0, 6), (-2, 6), (-4, 4), (-6, 2)):
        ends = cv.max(shift(low, u, v), shift(low, -u, -v))
        sides = cv.min(shift(now, -v, u), shift(now, v, -u))
        ridge = cv.min(cv.subtract(sides, center), cv.subtract(sides, ends))
        thin[6:-6, 6:-6] = cv.max(thin[6:-6, 6:-6], ridge)
    value = cv.min(thin, diff)
    yy, xx = np.where(
        (value >= 27) & (now < 166) & (value == cv.dilate(value, np.ones((9, 9), np.uint8)))
    )
    found = []
    for j in np.argsort(-value[yy, xx].astype(int), kind="stable")[:180]:
        x, y = int(xx[j]), int(yy[j])
        if min(x, y, w - x, h - y) < 24:
            continue
        r = np.s_[y - 15 : y + 16, x - 15 : x + 16]
        for fraction in (0.46, 0.20):
            level = int(now[y, x] + fraction * diff[y, x])
            if all(_topology(now[r], d[r], 15, 15, level) for d in aligned):
                found.append((int(value[y, x]), t, x, y, level, radius))
                break
    return found


def _window(image, x, y, r=_RADIUS):
    return image[y - r : y + r + 1, x - r : x + r + 1]


def _match(template, image, x, y, pad):
    r = len(template) // 2
    h, w = image.shape
    pad = min(pad, x - r, y - r, w - 1 - x - r, h - 1 - y - r)
    if pad < 1 or template.std() < 5:
        return x, y, 0.0
    area = _window(image, x, y, r + pad)
    score = cv.matchTemplate(area, template, cv.TM_CCOEFF_NORMED)
    costs = np.amax(score) - score
    # Break aperture ties in favour of the existing motion estimate.
    yy, xx = np.ogrid[-pad : pad + 1, -pad : pad + 1]
    penalty = (xx * xx + yy * yy) * (0.0015 if r < 8 else 0.00015)
    _, _, (u, v), _ = cv.minMaxLoc(costs + penalty)
    return x + u - pad, y + v - pad, float(score[v, u])


def _arms(tile, level):
    """Two opposite supports in the same observed connected component."""
    _, label = cv.connectedComponents(np.uint8(tile <= level))
    y, x = np.where(label == label[15, 15])
    u = x - 15
    v = y - 15
    d = np.hypot(u, v)
    valid = (d > 6) & (d < 9)
    if valid.sum() < 2:
        return None
    points = np.column_stack((u[valid], v[valid]))
    directions = points / d[valid, None]
    opposed = directions @ directions.T
    if opposed.min() > -0.65:
        return None
    weight = tile[y[valid], x[valid]].astype(float)
    cost = opposed + (weight[:, None] + weight[None, :]) / 500
    a, b = np.unravel_index(cost.argmin(), cost.shape)
    return points[[a, b]].tolist()


def _register(images, seed, offsets):
    _, t, x, y, level, r = seed
    template = _window(images[t], x, y)
    outer = _window(images[t], x, y, 20)
    aligned = {}
    for j in offsets:
        if j == t:
            aligned[j] = (x, y, 1.0, template)
            continue
        u, v, score = _match(outer, images[j], x, y, 3 + abs(t - j) * 2)
        aligned[j] = (u, v, score, _window(images[j], u, v))
    return aligned


def _independent(images, seed, tile, arms):
    """A single alignment may fail if two separate strokes slide past."""
    _, t, x, y, level, r = seed
    motions = []
    confidence = []
    for k in (t - r, t + r):
        shifts = []
        for a, b in arms:
            ref = _window(images[t], x + a, y + b, 5)
            u, v, q = _match(ref, images[k], x + a, y + b, 12)
            if q < 0.71:
                return None
            shifts.append(np.array([u - a - x, v - b - y]))
            confidence.append(q)
        motion = shifts[0] - shifts[1]
        if not 2 < np.linalg.norm(motion) < 12:
            return None
        dx, dy = np.rint((shifts[0] + shifts[1]) / 2).astype(int)
        if min(x + dx, y + dy, images[t].shape[1] - x - dx, images[t].shape[0] - y - dy) < 16:
            return None
        obs = _window(images[k], x + dx, y + dy)
        if not _topology(tile, obs, 15, 15, level):
            return None
        motions.append(motion)
    d1, d2 = (float(np.linalg.norm(m)) for m in motions)
    if motions[0] @ motions[1] > -0.6 * d1 * d2:
        return None
    near = _register(images, seed, [t - 1, t, t + 1])
    if min(a[2] for a in near.values()) < 0.8:
        return None
    return dict(
        start=t - 1,
        end=t + 1,
        frame=t,
        kind="occlusion",
        action="keep",
        box=[x - 15, y - 15, 31, 31],
        track=None,
        donors=[t - r, t + r],
        pixels=0,
        path=[[k, *near[k][:2]] for k in sorted(near)],
        armMotionPx=[round(d1, 2), round(d2, 2)],
        armMatch=[round(q, 3) for q in confidence],
        reason="两端分开后相对位移方向反转，疑似自然交叠，保留原画",
    ), None


def _class(images, seed):
    _, t, x, y, level, r = seed
    tile = _window(images[t], x, y)
    arms = _arms(tile, level)
    if arms is None:
        return None
    donor_ids = [t - r, t + r]
    aligned = _register(images, seed, donor_ids)
    if min(a[2] for a in aligned.values()) < 0.58:
        return _independent(images, seed, tile, arms)
    if not all(_topology(tile, f[3], 15, 15, level) for f in aligned.values()):
        # A moving silhouette can cover a gap and expose both sides again.
        # The same ink core should travel through the contact, not vanish.
        left, right = aligned.values()
        a, b = (np.array([u - x, v - y]) for u, v, q, patch in (left, right))
        speed = float(np.linalg.norm(a - b) / (2 * r))
        if speed < 1 or min(left[2], right[2]) < 0.76 or np.linalg.norm(a + b) > speed * r * 0.5:
            return None
        if max(left[3][15, 15], right[3][15, 15]) > level:
            return None
        near = _register(images, seed, [t - 1, t, t + 1])
        if min(j[2] for j in near.values()) < 0.93:
            return None
        return dict(
            start=t - 1,
            end=t + 1,
            frame=t,
            kind="occlusion",
            action="keep",
            box=[x - 15, y - 15, 31, 31],
            track=None,
            donors=donor_ids,
            pixels=0,
            path=[[k, *near[k][:2]] for k in sorted(near)],
            reason="接触处笔画可连续跟踪穿过，保留前景",
        ), None
    # Check opposing arms independently: a moving crossing can expose the
    # background without the underlying strokes being damaged.
    motions = []
    for k, (u, v, _, _) in aligned.items():
        arm_shift = []
        for a, b in arms:
            ref = _window(images[t], x + a, y + b, 4)
            xx, yy, q = _match(ref, images[k], u + a, v + b, 6)
            arm_shift.append([xx - u - a, yy - v - b, q])
        a, b = arm_shift
        motions.append((np.hypot(a[0] - b[0], a[1] - b[1]), min(a[2], b[2])))
    ordered = [k for k in range(t - r + 1, t + r)]
    aligned.update(_register(images, seed, ordered))

    def joined(k):
        u, v, score, other = aligned[k]
        if score < 0.67:
            return False
        _, labels = cv.connectedComponents(np.uint8(other <= level))
        lhs, rhs = (labels[15 + b, 15 + a] for a, b in arms)
        return lhs > 0 and lhs == rhs and labels[15, 15] == lhs

    start = end = t
    while start > t - r + 1 and joined(start - 1):
        start -= 1
    while end < t + r - 1 and joined(end + 1):
        end += 1
    if end == start:
        return None
    path = [[k, *aligned[k][:2]] for k in range(start, end + 1)]
    event = dict(
        start=start,
        end=end,
        frame=t,
        kind="uncertain",
        action="review",
        box=[x - 15, y - 15, 31, 31],
        track=None,
        donors=donor_ids,
        pixels=0,
        path=path,
        reason="两侧笔画先分后合再分，无法判定遮挡次序",
        armMotionPx=[round(float(d), 2) for d, q in motions],
        armMatch=[round(q, 3) for d, q in motions],
    )
    outer = np.ones_like(tile, bool)
    outer[8:23, 8:23] = False
    exterior = max(float(cv.absdiff(tile, aligned[j][3])[outer].mean()) for j in donor_ids)
    event["outerMAE"] = round(exterior, 3)
    # A new link can move the peak of both small templates. If an
    # independently fitted rigid surround still agrees, require all four
    # witnesses instead of trusting apparent motion of the contaminated tips.
    if exterior > 4 and max(d for d, _ in motions) > 1.5:
        registered = _register_arms(images, t, x, y, aligned, donor_ids)
        if registered is not None:
            error = max(float(cv.absdiff(tile, a)[outer].mean()) for a in registered)
            event["rigidOuterMAE"] = round(error, 3)
    if (
        all(d > 1.5 and q > 0.78 for d, q in motions)
        and exterior > 4
        and event.get("rigidOuterMAE", 256) > 5
    ):
        event.update(
            kind="occlusion", action="keep", reason="两侧笔画能分别跟踪，存在相对运动，保留接触"
        )
        return event, None
    # Require two more independent separated witnesses, one on either side.
    before = start - 2
    after = end + 2
    extra = [before if before != t - r else before - 1, after if after != t + r else after + 1]
    if min(extra) < 0 or max(extra) >= len(images):
        return event, None
    aligned.update(_register(images, seed, extra))
    if not all(_topology(tile, aligned[k][3], 15, 15, level) for k in extra):
        return event, None
    all_ids = sorted(donor_ids + extra)
    event["donors"] = all_ids
    return event, aligned


def _register_arms(frames, t, x, y, offsets, donors):
    # Fit a small rigid residual outside the suspect centre. Leave a
    # five-pixel guard band for interpolation, never mirror the patch edge.
    ref = _window(frames[t], x, y, 20)
    g = gray(ref) if ref.ndim == 3 else ref
    ring = np.ones(g.shape, np.uint8)
    ring[12:29, 12:29] = 0
    aligned = []
    for k in donors:
        sample = _window(frames[k], *offsets[k][:2], 20)
        plane = gray(sample) if sample.ndim == 3 else sample
        if np.array_equal(plane[ring > 0], g[ring > 0]):
            aligned.append(sample)
            continue
        try:
            _, m = cv.findTransformECC(
                g, plane, np.eye(2, 3, dtype="f"), cv.MOTION_EUCLIDEAN, (3, 40, 0.001), ring, 3
            )
        except cv.error:
            return None
        shift = m @ np.array([20, 20, 1]) - 20
        if not np.isfinite(m).all() or np.linalg.norm(shift) > 1.5 or m[0, 0] < 0.999:
            return None
        aligned.append(
            cv.warpAffine(
                sample,
                m,
                (41, 41),
                flags=cv.INTER_CUBIC | cv.WARP_INVERSE_MAP,
            )
        )
    return np.stack(aligned)[:, 5:-5, 5:-5]


def _edit(frames, event, aligned):
    """Restore only a compact, dark link. Require both original arms to remain intact."""
    if aligned is None or (
        event["outerMAE"] > 5
        and max(event["armMotionPx"]) > 1.5
        and event.get("rigidOuterMAE", 256) > 5
    ):
        return None
    donors = event["donors"]
    if donors[0] >= donors[1] or donors[2] >= donors[3]:
        return None
    if min(k[2] for k in aligned.values()) < 0.70:
        return None
    y, x = np.ogrid[-15:16, -15:16]
    center = x * x + y * y <= 8**2
    raw = np.stack([_window(frames[k], *aligned[k][:2]) for k in donors])
    proposed = {}
    measured = []
    for k, u, v in event["path"]:
        patch = _window(frames[k], u, v)
        g = gray(patch)
        samples = (
            _register_arms(frames, k, u, v, aligned, donors)
            if event["outerMAE"] > 5 or "rigidOuterMAE" in event
            else raw
        )
        if samples is None:
            return None
        agreement = np.ptp(samples, axis=0).max(axis=2) < 38
        expected = np.rint(samples.mean(0)).astype(np.uint8)
        ref = gray(expected)
        outer = np.ones_like(g, bool)
        outer[8:23, 8:23] = False
        measured.extend(float(cv.absdiff(g, gray(a))[outer].mean()) for a in samples)
        if max(measured) > 5:
            return None
        if np.mean(cv.absdiff(g, ref)[~center]) > 5:
            return None
        delta = cv.subtract(ref, g)
        dark = cv.subtract(g, ref)
        if dark[center].max() > 64:
            return None
        _, labels = cv.connectedComponents(np.uint8((delta >= 30) & agreement & center))
        component = labels[15, 15]
        if not component:
            return None
        mask = labels == component
        if not 3 <= mask.sum() <= 68:
            return None
        if np.ptp(patch[mask], axis=1).max() > 48:
            return None
        level = int((int(g[15, 15]) + int(ref[15, 15])) * 0.5)
        if not all(_topology(g, gray(d), 15, 15, level) for d in samples):
            return None
        result = patch.copy()
        result[mask] = expected[mask]
        if not _topology(g, gray(result), 15, 15, level):
            return None
        proposed[k] = (u, v, mask, result)
    event["alignedOuterMAE"] = round(max(measured), 3)
    return proposed


def analyze(frames: list[np.ndarray]) -> tuple[list[dict], dict[int, np.ndarray]]:
    """One continuous shot. Contacts shorter than two exposures are outside this pass."""
    if len(frames) < 5:
        return [], {}
    images = [gray(f) for f in frames]
    seeds = [s for t in range(2, len(frames) - 2, 2) for s in _discover(images, t)]
    choices = []
    for s in seeds:
        candidate = _class(images, s)
        if not candidate:
            continue
        event, aligned = candidate
        edit = _edit(frames, event, aligned)
        if edit:
            event.update(
                kind="bridge",
                action="repair",
                pixels=sum(int(mask.sum()) for u, v, mask, result in edit.values()),
                reason="前后各两帧均分离，周围稳定，逐帧复查分离结果",
            )
        choices.append((event, edit))
    # Do not publish overlapping hypotheses. Explicitly abstain when a
    # coherent moving silhouette contradicts an apparent false connection.
    chosen = []
    out = {}
    order = {"keep": 0, "repair": 1, "review": 2}
    for event, edit in sorted(
        choices, key=lambda item: (order[item[0]["action"]], item[0]["start"] - item[0]["end"])
    ):
        x, y = event["box"][:2]
        if any(
            not (e["start"] > event["end"] + 1 or e["end"] < event["start"] - 1)
            and abs(e["box"][0] - x) < 26
            and abs(e["box"][1] - y) < 26
            for e in chosen
        ):
            continue
        if edit:
            if any(
                k in out and np.any(_window(out[k], u, v)[mask] != _window(frames[k], u, v)[mask])
                for k, (u, v, mask, _) in edit.items()
            ):
                continue
            for k, (u, v, mask, result) in edit.items():
                if k not in out:
                    out[k] = frames[k].copy()
                _window(out[k], u, v)[mask] = result[mask]
        chosen.append(event)
    return sorted(chosen, key=lambda e: e["frame"]), out

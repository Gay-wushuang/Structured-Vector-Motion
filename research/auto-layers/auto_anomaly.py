"""Full-frame, shot-local anomaly proposals from original exposures only."""

from __future__ import annotations

import cv2 as cv
import numpy as np
from ink_motion import gray

# Two bracketing pairs for edits. The longer baseline also reveals sustained contacts.
RADII = (1, 3, 8)


def _pair(current, other, grid, radius):
    h, w = current.shape
    half = (w // 2, h // 2)
    a, b = (cv.resize(f, half, interpolation=cv.INTER_AREA) for f in (current, gray(other)))
    dis = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
    flow = dis.calc(a, b, None)
    back = dis.calc(b, a, None)
    # Use the surrounding motion field. Aligning solely on the damaged line
    # can make a missing stroke look consistent by importing a different edge.
    flow = cv.GaussianBlur(flow, (11, 11), 2.4)
    field = cv.resize(flow, (w, h)) * 2
    sample = grid + field
    inv = cv.remap(
        back, (sample - 0.5) * 0.5, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE
    )
    error = field + inv * 2
    ok = (cv.magnitude(*cv.split(error)) < 0.85) & (
        cv.magnitude(*cv.split(field)) < 4 + 1.75 * radius
    )
    x, y = cv.split(sample)
    ok &= (x >= 2) & (y >= 2) & (x < w - 3) & (y < h - 3)
    aligned = cv.remap(other, sample, None, cv.INTER_CUBIC, borderMode=cv.BORDER_REPLICATE)
    return aligned, ok


def _bracket(images, index, now, grid, radius):
    (a, ok_a), (b, ok_b) = (_pair(now, images[index + s * radius], grid, radius) for s in (-1, 1))
    left, r = gray(a), gray(b)
    mean = cv.addWeighted(left, 0.5, r, 0.5, 0)
    signed = mean.astype(np.int16) - now
    spread = cv.absdiff(left, r)
    strength = np.maximum(0, np.abs(signed) - spread.astype(np.int16) // 2).astype(np.uint8)
    return dict(
        a=a, b=b, ok=ok_a & ok_b, mean=mean, signed=signed, spread=spread, strength=strength
    )


def _observations(images, index):
    now = gray(images[index])
    grid = np.indices(now.shape, dtype=np.float32)[::-1].transpose(1, 2, 0).copy()
    radii = sorted(set(min(d, index - min(images), max(images) - index) for d in RADII))
    return now, {d: _bracket(images, index, now, grid, d) for d in radii}


def _components(score, threshold, count=50):
    mask = cv.dilate(np.uint8(score >= threshold), np.ones((5, 5), np.uint8))
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    found = []
    for k, (x, y, w, h, area) in enumerate(stats[1:].tolist(), 1):
        if area < 30:
            continue
        roi = np.s_[y : y + h, x : x + w]
        active = (labels[roi] == k) & (score[roi] >= threshold)
        sel = score[roi][active]
        if len(sel) < 3:
            continue
        weight = float(np.mean(sel)) * min(50, len(sel)) ** 0.35
        found.append((weight, (x, y, w, h), active))
    return sorted(found, key=lambda it: -it[0])[:count]


def _shared(first, second):
    value = cv.min(first["strength"], second["strength"])
    value[(first["signed"] > 0) != (second["signed"] > 0)] = 0
    return value


def _topology(stroke, broken, y, x, level):
    # One dark path must connect two separated, persistent arms on opposite
    # sides of this change. Local windows prevent a distant loop closing it.
    a = (stroke <= level).astype("B")
    b = (broken <= level).astype("B")
    if not a[y, x] or b[y, x]:
        return False
    _, full = cv.connectedComponents(a, connectivity=8)
    _, parts = cv.connectedComponents(b, connectivity=8)
    v, u = np.where((full == full[y, x]) & (parts != 0))
    if len(v) < 6:
        return False
    labels = parts[v, u]
    if np.ptp(labels) == 0:
        return False
    vectors = []
    for k in np.unique(labels):
        m = labels == k
        if m.sum() < 3:
            continue
        vec = np.array([np.mean(u[m]) - x, np.mean(v[m]) - y])
        length = float(np.linalg.norm(vec))
        if length >= 2:
            vectors.append(vec / length)
    return any(float(v @ u) < -0.25 for i, v in enumerate(vectors) for u in vectors[:i])


def _kind(now, first, second, mask):
    # Topology is checked in both directions independently. Luminance change
    # alone cannot imply a cut or join.
    change = first["signed"]
    pos = mask & (change > 0)
    neg = mask & (change < 0)
    mass = min(int(pos.sum()), int(neg.sum()))
    bipolar = mass >= max(3, int(mask.sum() * 0.14))
    g = first["mean"]
    for support, name in ((neg, "gap"), (pos, "bridge")):
        if support.sum() < 3:
            continue
        strength = np.where(support, np.abs(change), 0)
        y, x = np.unravel_index(strength.argmax(), strength.shape)
        r = np.s_[max(0, y - 12) : y + 13, max(0, x - 12) : x + 13]
        u, v = min(12, x), min(12, y)
        patch = now[r]
        lo, hi = sorted([int(now[y, x]), int(g[y, x])])
        if hi - lo < 14:
            continue
        for level in ((hi + lo) // 2, (hi + lo * 3) // 4, (hi * 3 + lo) // 4):
            if level > 200:
                continue
            ok = True
            for donor in (first["a"], first["b"], second["a"], second["b"]):
                other = gray(donor[r])
                left, right = (other, patch) if name == "gap" else (patch, other)
                if not _topology(left, right, v, u, level):
                    ok = False
                    break
            if ok:
                return name, (int(y), int(x), level)
    if bipolar:
        # Nearby opposite-signed lobes and a contour in both exposures.
        edges = (cv.dilate(now, None) - cv.erode(now, None) > 32) & (
            cv.dilate(g, None) - cv.erode(g, None) > 32
        )
        near = cv.dilate(neg.astype("B"), np.ones((13, 13), np.uint8))
        if np.any(pos & (near > 0)) and (edges & mask).sum() >= 2:
            return "warp", None
    return "artifact", None


def _passing(images, i, box):
    # A compact feature that can be followed through the image is likely a
    # moving foreground object rather than missing background.
    x, y, w, h = box

    if max(w, h) > 76:
        return False
    pad = 18
    x0, y0 = max(0, x - pad), max(0, y - pad)
    template = gray(images[i][y : y + h, x : x + w])
    if template.std() < 7:
        return False
    hits = []
    for t in (i - 1, i + 1):
        other = gray(images[t][y0 : y + h + pad, x0 : x + w + pad])
        _, peak, _, (u, v) = cv.minMaxLoc(cv.matchTemplate(other, template, cv.TM_CCOEFF_NORMED))
        if peak < 0.72:
            return False
        hits.append(np.array([u + x0 - x, v + y0 - y]))
    a, b = hits
    travel = np.linalg.norm(b - a)
    return bool(travel >= 3 and np.linalg.norm(a + b) < max(2, 0.32 * travel))


def _explainable(images, index, origin, template, support, radii, delta):
    # Try a second, independent local registration without imposing smooth
    # flow. Even a single matching witness contradicts a missing-feature claim.
    x, y = origin
    h, w = template.shape
    reference = template.astype("f")
    residual = float(np.mean(np.abs(delta[support])))
    for d in radii:
        for sign in (-1, 1):
            margin = 8 + d * 2
            left, t = max(0, x - margin), max(0, y - margin)
            search = gray(images[index + sign * d][t : y + h + margin, left : x + w + margin])
            score = cv.matchTemplate(search, template, cv.TM_CCOEFF_NORMED)
            _, peak, _, (u, v) = cv.minMaxLoc(score)
            if peak < 0.65:
                continue
            tile = search[v : v + h, u : u + w]
            error = reference - tile
            if np.mean(np.abs(error[support])) < max(8.0, 0.52 * residual):
                return True
            dx, dy = cv.spatialGradient(tile)
            grad = np.column_stack((dx.ravel(), dy.ravel())).astype("f") / 8
            # Refine by a single subpixel step using only surrounding support.
            ok = (~support).ravel()
            shift = np.linalg.lstsq(grad[ok], error.ravel()[ok], rcond=None)[0]
            sx, sy = np.clip(shift, -0.65, 0.65)
            matrix = np.float32([[1, 0, u + sx], [0, 1, v + sy]])
            fine = cv.warpAffine(
                search,
                matrix,
                (w, h),
                flags=cv.INTER_CUBIC | cv.WARP_INVERSE_MAP,
                borderMode=cv.BORDER_REPLICATE,
            )
            if np.mean(cv.absdiff(fine, template)[support]) < max(9.0, 0.55 * residual):
                return True
    return False


def _travelling_patch(images, i, origin, active):
    # Test a small foreground core independently from the surrounding
    # surface. A fast, uncoloured speck can be legitimate motion too.
    x, y = origin
    x1, y1, w, h = cv.boundingRect(active.astype("B"))
    if min(w, h) < 2 or max(w, h) > 18:
        return False
    x += x1 - 1
    y += y1 - 1
    w += 2
    h += 2
    cy, cx = (int(round(c.mean())) for c in np.where(active))
    return _motion_peak(images, i, x, y, w, h) or _motion_peak(
        images, i, origin[0] + cx - 3, origin[1] + cy - 3, 7, 7
    )


def _motion_peak(images, i, x, y, w, h):
    span = min(16, x, y, images[i].shape[1] - x - w, images[i].shape[0] - y - h)
    if span < 3:
        return True
    tile = gray(images[i][y : y + h, x : x + w])
    if tile.std() < 4:
        return False
    scores = []
    for t in (i - 1, i + 1):
        search = gray(images[t][y - span : y + h + span, x - span : x + w + span])
        response = cv.matchTemplate(search, tile, cv.TM_CCOEFF_NORMED)
        scores.append(cv.dilate(response, None))
    score = np.minimum(scores[0], scores[1][::-1, ::-1])
    score[span - 2 : span + 3, span - 2 : span + 3] = 0
    return bool(np.max(score) > 0.72)


def _classify(images, i, now, obs, radii, box, active):
    x, y, w, h = box
    hh, ww = now.shape
    top, left = max(0, y - 6), max(0, x - 6)
    region = np.s_[top : y + h + 6, left : x + w + 6]
    current = images[i][region]
    g = now[region]
    support = np.zeros(g.shape, bool)
    support[y - top : y - top + h, x - left : x - left + w] = active
    one, two = ({k: v[region] for k, v in obs[d].items()} for d in radii)
    witnesses = [p[s] for p in (one, two) for s in ("a", "b")]
    delta = one["signed"]
    valid = one["ok"] & two["ok"]
    diff = cv.absdiff(one["mean"], two["mean"])
    spread = cv.max(cv.max(one["spread"], two["spread"]), diff)
    agrees = valid & (spread <= 14 + np.abs(delta) * 0.18)
    ratio = float(np.mean(agrees[support]))
    peak = int(np.abs(delta[support]).max())
    strength = float(np.mean(np.abs(delta[support])))
    kind, proof = _kind(g, one, two, support)
    event = dict(
        frame=i,
        kind=kind,
        action="review",
        box=[left, top, g.shape[1], g.shape[0]],
        donors=sorted(i + s * d for d in radii for s in (-1, 1)),
        pixels=0,
        score=round(min(1, (peak + strength) / 200), 3),
        support=round(ratio, 3),
        reason="前后结构证据不足",
    )

    def refuse(reason, cover=False):
        event["reason"] = reason
        if cover:
            event.update(action="keep")
            if "遮挡" in reason or "移动" in reason or "穿行" in reason:
                event.update(kind="occlusion", hypothesis=kind)
        return event, None

    if x < 3 or y < 3 or x + w > ww - 3 or y + h > hh - 3:
        return refuse("画面边缘缺少上下文")
    if max(w, h) > 64 or int(active.sum()) > 310:
        return refuse("大范围变化，保留遮挡或运动", True)
    if _passing(images, i, box):
        return refuse("纹样能连续移动，保留前景", True)
    if np.mean(valid[support]) < 0.55:
        return refuse("往返位置不一致，可能遮挡", True)
    if ratio < 0.50:
        return refuse("前后外观不一致，可能遮挡", True)
    # Reject saturated changing colour, highlights, moving sparks. A
    # low-saturation repair cannot overwrite a chromatic effect.
    samples = [current, *witnesses]
    rgb = [a[support].astype(np.int16) for a in samples]
    if any(np.mean((v.max(1) - v.min(1) > 65) & (v.max(1) > 155)) > 0.12 for v in rgb):
        return refuse("彩色高光或前景，保留原貌", True)
    if any(np.mean((v[:, 2] > v[:, 1] + 45) & (v[:, 2] > v[:, 0] + 30)) > 0.12 for v in rgb):
        return refuse("局部光效，保留原貌", True)
    if kind == "artifact" and np.mean(delta[support]) < 0 and np.mean(one["mean"][support]) < 90:
        return refuse("亮点可能属于运动粒子", True)
    if (
        kind == "artifact"
        and peak < 50
        and np.mean((cv.dilate(g, None) - cv.erode(g, None))[support]) > 80
    ):
        return refuse("强边缘可能有亚像素错位")
    if np.mean((one["mean"][support] < 160) & (g[support] > 222)) > 0.15:
        return refuse("孤立亮部或闪光", True)
    # Demand a stable neighbourhood outside the anomaly. The gate uses
    # current-vs-donor differences only outside the proposed repair mask.
    ring = (cv.dilate(support.astype("B"), np.ones((9, 9), np.uint8)) > 0) & ~support
    background = ring & valid & (spread < 22) & (np.abs(delta) < 20)
    if background.sum() < 0.60 * ring.sum():
        return refuse("周围结构也在变化")
    if kind == "artifact" and _travelling_patch(images, i, (left, top), support):
        return refuse("小物体连续穿行", True)
    if _explainable(images, i, (left, top), g, support, radii, delta):
        return refuse("局部重配准能解释差异", True)
    if kind == "artifact" and (active.sum() > 55 or max(w, h) > 21):
        return refuse("未确认孤立伪影")
    if radii[0] > 1:
        if kind not in ("bridge", "gap"):
            return refuse("较长时间间隔仅复核")
        near = obs[1]
        # At a boundary of a multi-frame hole one neighbour may already be intact.
        matching = []
        for side in ("a", "b"):
            sample = gray(near[side][region])
            matching.append(
                np.mean(
                    np.minimum(cv.absdiff(sample, g), cv.absdiff(sample, one["mean"]))[support] < 22
                )
            )
        if np.min(matching) < 0.70:
            return refuse("近邻在变化，保留可能遮挡", True)
    # An edit is written only where BOTH temporal pairs agree with the
    # direction of the change, at pixel level. No propagation from outputs.
    eligible = cv.dilate(support.astype("B"), None) > 0
    eligible &= agrees & (_shared(one, two) >= (14 if kind == "warp" else 7))
    before = current.astype(np.float32)
    expected = sum(v.astype(np.float32) for v in witnesses) * 0.25
    errors = np.maximum.reduce([cv.absdiff(v, expected.astype("B")).max(axis=2) for v in witnesses])
    eligible &= errors < 15 + np.abs(delta) * 0.14
    if (eligible & support).sum() < max(3, support.sum() * 0.40):
        return refuse("颜色或几何证据不足")
    if proof:
        yy, xx, level = proof
        event["threshold"] = level
        event["witness"] = [xx + left, yy + top]
        # Permit one extra antialiased boundary ring only where all four
        # donor colours vote for the same side of the detected ink threshold.
        ink = np.stack([gray(v) for v in witnesses])
        confidence = (ink.max(0) <= level - 3) if kind == "gap" else (ink.min(0) > level + 3)
        border = cv.dilate(eligible.astype("B"), None) > 0
        eligible |= (
            border
            & valid
            & confidence
            & (diff < 10)
            & (spread < 44)
            & (errors <= 28)
            & (_shared(one, two) >= 14)
            & ((g > level) if kind == "gap" else (g <= level))
        )
    weight = np.clip((np.abs(delta).astype("f") - 6) / 22, 0, 1) * eligible
    # Leave more of the original where displacement or texture is ambiguous.
    amount = {"bridge": 0.91, "gap": 0.91, "warp": 0.64, "artifact": 0.70}[kind]
    weight *= amount
    result = np.clip(np.rint(before + (expected - before) * weight[:, :, None]), 0, 255).astype("B")
    event.update(action="repair", reason="两侧各两帧支持，周围结构匹配")
    if proof:
        yy, xx, level = proof
        tile = np.s_[max(0, yy - 12) : yy + 13, max(0, xx - 12) : xx + 13]
        repaired = gray(result)[tile]
        orig = g[tile]
        left, right = (repaired, orig) if kind == "gap" else (orig, repaired)
        if not _topology(left, right, min(yy, 12), min(xx, 12), level):
            event["action"] = "review"
            return refuse("试补后连通状态未通过复查")
        event["reason"] = "前后四帧支持，编码前局部连通变化已复查"
    return event, (region, result, eligible)


def _contacts(now, obs, i, used):
    # Independently scan for narrow necks. Opposing dark arms, lighter
    # flanks, and a local connectivity change in longer-range witnesses.
    choices = {d: tuple(gray(obs[d][key]) for key in ("a", "b")) for d in obs if d >= 3}
    scores = {d: cv.subtract(cv.min(a, b), now) for d, (a, b) in choices.items()}
    low = cv.erode(now, None)
    strength = np.zeros_like(now)

    def offset(arr, dx, dy):
        return np.roll(arr, (-dy, -dx), axis=(0, 1))

    for u, v in ((5, 0), (5, 2), (4, 4), (2, 5), (0, 5), (-2, 5), (-4, 4), (-5, 2)):
        ends = cv.max(offset(low, u, v), offset(low, -u, -v))
        sides = cv.min(offset(now, -v, u), offset(now, v, -u))
        contrast = cv.min(cv.subtract(now, ends), cv.subtract(sides, now))
        strength = cv.max(strength, contrast)
    events = []
    taken = np.zeros_like(now)
    for d in sorted(scores, reverse=True):
        possible = scores[d]
        score = cv.min(strength, possible)
        mask = (score >= 22) & (score == cv.dilate(score, np.ones((7, 7), np.uint8))) & (used == 0)
        yy, xx = np.where(mask)
        for k in np.argsort(-score[yy, xx].astype(int), kind="stable")[:125]:
            y, x = int(yy[k]), int(xx[k])
            if min(y, x, now.shape[0] - y, now.shape[1] - x) < 14:
                continue
            region = np.s_[y - 12 : y + 13, x - 12 : x + 13]
            if used[region].any() or taken[y, x]:
                continue
            level = int(now[y, x]) + 6
            if all(_topology(now[region], f[region], 12, 12, level) for f in choices[d]):
                taken[region] = 1
                events.append(
                    dict(
                        frame=i,
                        kind="bridge",
                        action="review",
                        box=[x - 12, y - 12, 25, 25],
                        donors=[i - d, i + d],
                        pixels=0,
                        score=round(min(1, float(score[y, x]) / 90), 3),
                        reason="两端出现细连接，远帧分离，无法排除自然接触",
                    )
                )
    return events


def _boundary(images, i):
    # At shot ends there may be only one side. Locate changes but never fill.
    others = sorted((j for j in images if i != j), key=lambda j: (abs(i - j), j))[:2]
    if not others:
        return []
    now = gray(images[i])
    grid = np.indices(now.shape, dtype=np.float32)[::-1].transpose(1, 2, 0).copy()
    diffs = []
    for j in others:
        registered, _ = _pair(now, images[j], grid, abs(j - i))
        diffs.append(cv.absdiff(gray(registered), now))
    score = np.minimum.reduce(diffs)
    return [
        dict(
            frame=i,
            kind="artifact",
            action="review",
            box=list(box),
            donors=others,
            pixels=0,
            score=round(min(1, w / 300), 3),
            reason="镜头边界缺少双侧参考，只记录变化",
        )
        for w, box, _ in _components(score, 40, 4)
    ]


def inspect_frame(images: dict[int, np.ndarray], index: int) -> tuple[np.ndarray, list[dict]]:
    """Inspect one source frame, using only unmodified neighbours in this shot."""
    result = images[index].copy()
    if not all(index + s * d in images for s in (-1, 1) for d in (1, 3)):
        return result, _boundary(images, index)
    now, obs = _observations(images, index)
    used = np.zeros(now.shape, np.uint8)
    events = []
    for radii, level, budget in [((1, 3), 21, 100), ((3, 8), 34, 80)]:
        a, b = radii
        if b not in obs:
            continue
        score = _shared(obs[a], obs[b])
        if a != 1:
            score[~(obs[a]["ok"] & obs[b]["ok"])] = 0
            score[cv.max(obs[a]["spread"], obs[b]["spread"]) > 22] = 0
        for _, box, active in _components(score, level, budget):
            x, y, w, h = box
            if used[max(0, y - 2) : y + h + 2, max(0, x - 2) : x + w + 2].any():
                continue
            event, patch = _classify(images, index, now, obs, radii, box, active)
            if patch:
                region, pixels, mask = patch
                result[region][mask] = pixels[mask]
                event["pixels"] = int(
                    np.sum(mask & np.any(pixels != images[index][region], axis=2))
                )
                used[region] = 1
            if a == 1 or event["kind"] in ("bridge", "gap"):
                events.append(event)
    events.extend(_contacts(now, obs, index, used))
    return result, events

"""Cross-frame inspection using shot-local part proposals only."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import cv2 as cv
import interval_contacts
import numpy as np
import part_drift
import part_follow


def _binding(e, tracks):
    # Attach only to a nearby observed silhouette. A skipped frame cannot own
    # a contact and the object association is only a viewing aid.
    i = e["frame"]
    x, y, w, h = e["box"]
    matches = []
    for t in tracks:
        obs = t["observations"][i]
        if obs:
            line = part_follow.project(np.array(obs["motion"]), np.array(t["outline"]))
            dist = cv.pointPolygonTest(line.astype("f"), (x + w / 2, y + h / 2), True)
            if dist >= -4:
                matches.append((dist, t["id"]))
    if matches:
        matches.sort(reverse=True)
        if len(matches) == 1 or matches[0][0] - matches[1][0] > 3:
            e["track"] = matches[0][1]


def _guard(event, group, contacts):
    for c in contacts:
        if c["start"] > event["end"] or c["end"] < event["start"]:
            continue
        for i, (x, y), *_ in group:
            rx, ry = (max(35, n // 2 + max(20, event["box"][2] // 2)) for n in c["box"][2:])
            if any(t == i and abs(x - u) < rx and abs(y - v) < ry for t, u, v in c["path"]):
                return True
    return False


def _sample(raw, item):
    _, (x, y), dense, m, offset, *_ = item
    # Inverse sample the original BGR exposure in floating-point. The
    # displacement field was estimated in stabilized part coordinates.
    margin = 46 if max(dense.shape[:2]) > 41 else 24
    left, top = max(0, x - margin), max(0, y - margin)
    right, bottom = min(raw.shape[1], x + margin + 1), min(raw.shape[0], y + margin + 1)
    region = np.s_[top:bottom, left:right]
    tile = raw[region]
    point = np.indices(tile.shape[:2], dtype="f")[::-1].transpose(1, 2, 0) + np.float32([left, top])
    coords = part_follow.project(cv.invertAffineTransform(m), point) - offset
    step = cv.remap(dense, coords.astype("f"), None, cv.INTER_LINEAR) @ m[:, :2].T
    # Preserve bright saturated glints and fine sparks.
    red = tile[:, :, 2].astype(int)
    keep = (red > tile[:, :, 0] + np.int16(36)) & (red > tile[:, :, 1] + np.int16(45))
    keep |= (red >= 230) & (np.ptp(tile, axis=2) > 42)
    keep = cv.dilate(keep.astype("B"), None) > 0
    step[keep] = 0
    step[np.linalg.norm(step, axis=-1) < 0.075] = 0
    res = cv.remap(
        raw, (point + step).astype("f"), None, cv.INTER_LANCZOS4, borderMode=cv.BORDER_REFLECT_101
    )
    return region, res, np.any(tile != res, axis=2)


def _near_check(gs, track, event, proposals, *, witnesses=None):
    """Veto corrections that only agree with distant supports.

    Compare the actual resampled pixels to two nearer poses outside the
    excursion. A side with no independent observations cannot vote yes.
    """
    lo, hi = witnesses or (event["start"] - 2, event["end"] + 2)
    d = min(13, (len(gs) - 1) // 4)
    event["donors"] = sorted(set(event["donors"] + [lo, hi]))

    def pose(k):
        return np.vstack((track["observations"][k]["motion"], [0, 0, 1]))

    data = []
    total = 0
    for i, (ys, xs), res, mask in proposals:
        total += int(mask.sum())
        if not event.get("long") and {lo, hi}.intersection((i - d, i - d + 2, i + d - 2, i + d)):
            continue
        y, x = np.where(mask)
        now = gs[i][ys, xs][mask].astype("f")
        trial = cv.cvtColor(res, cv.COLOR_BGR2GRAY)[mask].astype("f")
        points = np.column_stack((x + xs.start, y + ys.start, np.ones(len(y))))
        points = points @ np.linalg.inv(pose(i)).T
        a, b = (
            cv.remap(
                gs[k],
                (points @ pose(k)[:2].T).astype("f").reshape(-1, 1, 2),
                None,
                cv.INTER_LINEAR,
                borderMode=cv.BORDER_REFLECT_101,
            )[:, 0].astype("f")
            for k in (lo, hi)
        )
        ok = np.abs(a - b) < 20
        data.append(
            np.column_stack([np.abs(ref - sample)[ok] for ref in (a, b) for sample in (now, trial)])
        )
    if not data or sum(map(len, data)) < total * 0.5:
        return False
    err = np.concatenate(data).mean(0).reshape(2, 2)
    event["secondMAE" if witnesses else "nearMAE"] = err.astype(float).round(3).tolist()
    return bool(np.all(err[:, 1] < 0.97 * err[:, 0]))


def _apply(frames, out, event, group, used, gs, track):
    proposals = []
    for item in group:
        i = item[0]
        region, res, mask = _sample(frames[i], item)
        if mask.sum() < 7 or (i in used and np.any(used[i][region] & mask)):
            return False
        proposals.append((i, region, res, mask))
    event["path"] = [[i, *centre] for i, centre, *_ in group]
    if not _near_check(gs, track, event, proposals):
        event.update(action="review", reason="近处参考不足或前后两侧未同时改善，保留原画")
        return True
    if event.get("long"):
        # One transition may itself be distorted. Require another pair
        # outside the run, independent of the six synthesis frames.
        witnesses = []
        for boundary, direction in ((event["start"], -1), (event["end"], 1)):
            for d in (6, 5, 7, 3):
                k = boundary + direction * d
                if 0 <= k < len(gs) and k not in event["donors"] and track["observations"][k]:
                    witnesses.append(k)
                    break
        if len(witnesses) < 2 or not _near_check(gs, track, event, proposals, witnesses=witnesses):
            event.update(action="review", reason="另外两帧未能独立支持长时形变修补，保留原画")
            return True
    for i, region, res, mask in proposals:
        if i not in used:
            used[i] = np.zeros(frames[i].shape[:2], bool)
        used[i][region] |= mask
        if out[i] is frames[i]:
            out[i] = frames[i].copy()
        out[i][region][mask] = res[mask]
        event["pixels"] += int(mask.sum())
    event["before"] = round(float(np.mean([item[5] for item in group])), 3)
    event["after"] = round(float(np.mean([item[6] for item in group])), 3)
    return True


def _gaps(t):
    missing = np.array([v is None for v in t["observations"]])
    for lo, hi in np.flatnonzero(np.diff(np.r_[0, missing, 0])).reshape(-1, 2).tolist():
        if not lo or hi == len(missing) or hi - lo < 3:
            continue
        yield dict(
            start=lo - 1,
            end=hi,
            frame=hi,
            track=t["id"],
            box=t["boxes"][hi],
            kind="uncertain",
            action="review",
            donors=[lo - 1],
            pixels=0,
            reason=f"{hi - lo} 帧匹配不足，重新匹配到首帧特征，期间未插值",
        )


def _inside(part, others):
    # A flexible internal motif can bias its own motion estimate. Use
    # the larger enclosing reference for corrections, keep both tracks.
    x, y, w, h = part.box
    for other, _tr in others:
        a, b, u, v = other.box
        if x >= a and y >= b and x + w <= a + u and y + h <= b + v and u * v > 1.4 * w * h:
            covered = other.mask[y - b : y - b + h, x - a : x - a + w] & part.mask
            if covered.sum() > 0.9 * part.mask.sum():
                return True
    return False


def process(
    frames: list[np.ndarray], workers: int = 1
) -> tuple[list[np.ndarray], list[dict], list[dict]]:
    """Take just the original exposures of one shot. Returned data may share read-only input."""
    if not frames or not 1 <= workers <= 8:
        raise ValueError("需要原始画面和 1–8 个工作线程")
    gs, parts = part_follow.follow(frames, workers)
    return inspect_shot(frames, workers, gs, parts)


def inspect_shot(frames, workers, gs, parts, *, memory_pass=None):
    """Share contact protection and the per-pixel conflict map between passes."""
    tracks = [t for p, t in parts]
    contacts, patches = interval_contacts.analyze(frames)
    crossing = [e for part, tr in parts for e in part_follow.passages(gs, part, tr)]
    for c in contacts:
        _binding(c, tracks)
        if c["pixels"] and _guard(c, [(i, (x, y)) for i, x, y in c["path"]], crossing):
            for i, x, y in c["path"]:
                roi = np.s_[y - 8 : y + 9, x - 8 : x + 9]
                patches[i][roi] = frames[i][roi]
            c.update(
                action="keep", kind="occlusion", pixels=0, reason="前景运动与疑似粘连重叠，保留原画"
            )
    contacts.extend(crossing)
    out = [patches.get(i, f) for i, f in enumerate(frames)]
    used = {i: np.any(p != frames[i], axis=2) for i, p in patches.items()}
    events = [*contacts, *(e for t in tracks for e in _gaps(t))]
    if memory_pass is not None:
        events.extend(memory_pass(frames, workers, gs, parts, contacts, out, used))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        runs = [
            item
            for group in pool.map(
                lambda pair: part_drift.detect(gs, *pair),
                [pair for pair in parts if not _inside(pair[0], parts)],
            )
            for item in group
        ]
    by_id = {t["id"]: t for t in tracks}
    for event, group in sorted(runs, key=lambda a: -len(a[1])):
        if _guard(event, group, contacts):
            event.update(action="review", reason="与笔画接触重叠，保留形状")
        elif not _apply(frames, out, event, group, used, gs, by_id[event["track"]]):
            continue
        events.append(event)
    return out, tracks, sorted(events, key=lambda e: e["frame"])

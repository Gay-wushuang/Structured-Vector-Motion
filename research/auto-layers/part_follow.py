"""Shot-local visual part tracks. These labels have no Core identity authority."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import cv2 as cv
import numpy as np
from ink_motion import gray, similarity


@dataclass
class Part:
    box: tuple[int, int, int, int]
    mask: np.ndarray
    indices: np.ndarray
    outline: np.ndarray


def _parts(g: np.ndarray, pts: np.ndarray) -> list[Part]:
    height, width = g.shape
    edge = cv.Canny(g, 45, 100, L2gradient=True)
    closed = cv.morphologyEx(edge, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, labels, stats, _ = cv.connectedComponentsWithStats(np.uint8(closed == 0))
    # Also consider outer silhouettes of detailed multi-region objects.
    outer, _ = cv.findContours(
        cv.dilate(closed, None, iterations=2), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE
    )
    shapes = []
    for k, (x, y, w, h, area) in enumerate(stats[1:].tolist(), 1):
        if min(w, h) < 19 or area < 390 or area < 0.13 * w * h:
            continue
        shapes.append(((x, y, w, h), np.uint8(labels[y : y + h, x : x + w] == k)))
    for contour in outer:
        x, y, w, h = cv.boundingRect(contour)
        if min(w, h) < 35 or w * h > 0.6 * g.size:
            continue
        shapes.append(
            (
                (x, y, w, h),
                cv.drawContours(np.zeros((h, w), "B"), [contour], -1, 1, -1, offset=(-x, -y)),
            )
        )
    result = []
    cap = min(0.68 * g.size, 90000)
    for (x, y, w, h), mask in sorted(shapes, key=lambda p: -int(p[1].sum())):
        if w * h > cap or max(w, h) > 340:
            continue
        if sum((x < 2, y < 2, x + w >= width - 2, y + h >= height - 2)) >= 2:
            continue
        if any(
            np.hypot(x + w / 2 - p.box[0] - p.box[2] / 2, y + h / 2 - p.box[1] - p.box[3] / 2) < 14
            for p in result
        ):
            continue
        # Keep the silhouette with a margin for its outline and orientation.
        pad = 10
        region = cv.dilate(
            cv.copyMakeBorder(mask, pad, pad, pad, pad, cv.BORDER_CONSTANT), None, iterations=7
        )
        xx, yy = pts.astype(int).T
        u, v = xx - x + pad, yy - y + pad
        loc = np.flatnonzero((u >= 0) & (v >= 0) & (u < w + pad * 2) & (v < h + pad * 2))
        ids = loc[region[v[loc], u[loc]] > 0]
        if len(ids) < 12:
            continue
        loops, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        line = cv.approxPolyDP(max(loops, key=cv.contourArea), 1.7, True)[:, 0] + [x, y]
        if len(line) < 3:
            continue
        result.append(Part((x, y, w, h), mask, ids, line))
        if len(result) >= 42:
            break
    return result


def _pose(a, b, good):
    keep = good.copy()
    for threshold in (4, 2.6, 1.85):
        if keep.sum() < max(9, 0.47 * len(a)):
            return None
        if np.min(np.linalg.eigvalsh(np.cov(a[keep].T))) < 16:
            return None
        m = similarity(a[keep], b[keep])
        distance = np.linalg.norm(a @ m[:, :2].T + m[:, 2] - b, axis=1)
        keep = good & (distance < threshold)
    if keep.sum() < max(9, 0.49 * len(a)):
        return None
    m = similarity(a[keep], b[keep])
    if not 0.82 < np.linalg.norm(m[0, :2]) < 1.20 or abs(m[1, 0]) > 0.28:
        return None
    return m, int(keep.sum()), round(float(np.median(distance[keep])), 3)


def project(m, p):
    return p @ m[:, :2].T + m[:, 2]


def _crop(g, m, rect):
    x, y, w, h = rect
    mat = m.copy()
    mat[:, 2] += mat[:, :2] @ [x, y]
    return cv.warpAffine(
        g,
        mat,
        (w, h),
        flags=cv.INTER_LINEAR | cv.WARP_INVERSE_MAP,
        borderMode=cv.BORDER_REFLECT_101,
    )


def _match(g, ref, pts, parts):
    opt = dict(winSize=(19, 19), maxLevel=3, criteria=(3, 24, 0.01))
    f, s, err = cv.calcOpticalFlowPyrLK(ref, g, pts, None, **opt)
    b, t, _ = cv.calcOpticalFlowPyrLK(g, ref, f, None, **opt)
    ok = (
        (s * t).ravel().astype(bool) & (err.ravel() < 23) & (np.linalg.norm(b - pts, axis=1) < 0.78)
    )
    obs = []
    for p in parts:
        ids = p.indices
        fit = _pose(pts[ids].astype(float), f[ids].astype(float), ok[ids])
        obs.append(None)
        if fit is None:
            continue
        m, n, r = fit
        xy = project(m, p.outline)
        if (xy.min(0) < -3).any() or (xy.max(0) > np.array(g.shape[::-1]) + 2).any():
            continue
        x, y, w, h = p.box
        a = ref[y : y + h, x : x + w]
        tile = _crop(g, m, p.box)
        # Direct anchor check after every gap. Reject disagreement on the
        # interior even if the same nearby corners still match the frame.
        diff = cv.absdiff(a, tile)
        coverage = cv.mean(np.uint8(diff <= 26), mask=p.mask)[0]
        if coverage < 0.65:
            continue
        bbox = cv.boundingRect(xy.astype("f"))
        obs[-1] = dict(
            box=list(bbox),
            motion=m.round(7).tolist(),
            matched=n,
            medianFitPx=r,
            appearance=round(coverage, 3),
        )
    return obs


def follow(
    frames: list[np.ndarray], workers: int
) -> tuple[list[np.ndarray], list[tuple[Part, dict]]]:
    gs = [gray(f) for f in frames]
    ref = gs[0]
    pts = cv.goodFeaturesToTrack(ref, 5500, 0.0025, 4)
    if pts is None:
        return gs, []
    pts = pts[:, 0].copy()
    parts = _parts(ref, pts)
    if not parts:
        return gs, []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda g: _match(g, ref, pts, parts), gs))
    tracks = []
    for k, p in enumerate(parts):
        obs = [row[k] for row in rows]
        count = sum(v is not None for v in obs)
        if not obs[0] or count < max(4, len(gs) * 0.4):
            continue
        track = dict(
            id=f"P{len(tracks) + 1:02d}",
            points=len(p.indices),
            outline=p.outline.tolist(),
            observations=obs,
            boxes=[v["box"] if v else None for v in obs],
            visible=count,
        )
        tracks.append((p, track))
    return gs, tracks


def passages(gs, part, track):
    """A coherent silhouette crosses a surface which becomes visible again."""
    if part.mask.sum() < 1500 or len(gs) < 17:
        return []
    d = 6
    tiles = [
        None if not obs else _crop(g, np.array(obs["motion"]), part.box)
        for g, obs in zip(gs, track["observations"], strict=True)
    ]
    paths = []
    for i in range(d, len(gs) - d):
        a, b, c = tiles[i - d], tiles[i], tiles[i + d]
        if a is None or b is None or c is None:
            continue
        delta = cv.min(cv.subtract(a, b), cv.subtract(c, b))
        hot = np.uint8((delta > 42) & (cv.absdiff(a, c) < 23) & (part.mask > 0))
        blob = cv.morphologyEx(hot, cv.MORPH_CLOSE, np.ones((5, 5), "B"))
        _, _, stats, centres = cv.connectedComponentsWithStats(blob)
        if len(stats) < 2:
            continue
        k = 1 + stats[1:, 4].argmax()
        x, y, w, h, area = stats[k].tolist()
        if area < max(65, 0.004 * part.mask.sum()) or min(w, h) < 4:
            continue
        centre = centres[k]
        if not paths or paths[-1][-1][0] + 1 != i or np.linalg.norm(paths[-1][-1][1] - centre) > 32:
            paths.append([])
        paths[-1].append((i, centre, (x, y, w, h), area))
    found = []
    for path in paths:
        if len(path) < 5:
            continue
        pts = np.array([row[1] for row in path])
        distance = np.linalg.norm(pts[-1] - pts[0])
        travel = np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()
        if distance < 17 or distance < 0.45 * travel:
            continue
        idx = max(path, key=lambda v: v[3])[0]
        rows = []
        for i, point, (x, y, w, h), _ in path:
            pose = np.array(track["observations"][i]["motion"])
            origin = np.array(part.box[:2])
            centre = project(pose, origin + point)
            rows.append([i, *np.rint(centre).astype(int).tolist()])
            if i == idx:
                corners = origin + np.float32([[x, y], [x + w, y], [x, y + h], [x + w, y + h]])
                xy = project(pose, corners)
                xy = np.clip(xy, [0, 0], np.array(gs[0].shape[::-1]) - 1)
                box = list(cv.boundingRect(xy.astype("f")))
        found.append(
            dict(
                start=path[0][0],
                end=path[-1][0],
                frame=idx,
                kind="occlusion",
                track=track["id"],
                donors=[idx - d, idx + d],
                path=rows,
                box=box,
                pixels=0,
                action="keep",
                travelPx=round(float(distance), 2),
                reason="扣除部件运动后仍有前景横穿，前后显露的底层一致",
            )
        )
    return found

"""Local visible silhouettes and conservative background plates for small figures.

All coordinates and distances are working pixels. A copied donor is evidence of
another view only, never ground truth about the covered scene.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np


def _bounds(mask, margin):
    x, y, w, h = cv.boundingRect(mask)
    return np.s_[max(0, y - margin) : y + h + margin, max(0, x - margin) : x + w + margin]


def _shoes(b, g, r, mask):
    # A white flare can disconnect two pink shoes from the legs. Recover
    # only two plausible components below the leg ends in the same view.
    x, y, w, h = cv.boundingRect(mask)
    if not (w >= 50 and 1.15 < h / w < 2.55 and len(mask) > y + h + 0.2 * h):
        return
    foot = (r > g + 24) & (b > g + 6) & (r > 175)
    foot[: y + h] = False
    foot[y + h + int(0.40 * h) :] = False
    margin = int(h * 0.16)
    foot[:, : max(0, x - margin)] = False
    foot[:, x + w + margin :] = False
    joined = cv.morphologyEx(foot.astype(np.uint8), cv.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    _, label, stats, _ = cv.connectedComponentsWithStats(joined)
    ends = np.where(mask[y + h - h // 9 : y + h] > 0)[1]
    # When a passing graphic cuts one ankle, require a pair higher up.
    if len(ends) < 30 or np.ptp(ends) < h * 0.12:
        ends = np.where(mask[y + int(h * 0.74) : y + int(h * 0.87)] > 0)[1]
        if len(ends) < 30 or np.ptp(ends) < h * 0.12:
            return
    found = []
    for sign, edge in [(-1, ends.min()), (1, ends.max())]:
        for i, (u, v, d, e, n) in enumerate(stats[1:], 1):
            middle = u + d * 0.5
            if not (h * 0.08 < d < h * 0.31 and h * 0.06 < e < h * 0.27 and n >= h * h * 0.002):
                continue
            if not (
                -0.03 * h < (middle - edge) * sign < 0.14 * h
                and abs(middle - (ends.min() + ends.max()) * 0.5) < 0.33 * h
            ):
                continue
            found.append((i, middle, v + e))
    if (
        len(found) == 2
        and found[0][1] + 0.13 * h < found[1][1]
        and abs(found[0][2] - found[1][2]) < 0.07 * h
    ):
        for k, _, _ in found:
            part = (label == k).astype(np.uint8)
            loops, _ = cv.findContours(part, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
            cv.drawContours(mask, loops, -1, 255, -1)


def _refine(image, role, mask):
    """Bound growth by proximity and observed colour. Never move a frame."""
    out = mask.copy()
    h = cv.boundingRect(mask)[3]
    rect = _bounds(mask, max(8, int(0.42 * h)) if role == "runner" else 6)
    local = out[rect]
    b, g, r = cv.split(image[rect].astype(np.int16))
    if role == "runner":
        _shoes(b, g, r, local)
        # Strongly red or dark boundary pixels may be missed by a tight
        # silhouette, especially when a leg crosses the horizon.
        near = cv.dilate(local, None, iterations=4)
        warm = (r > g + 40) & (r > b + 5) & ((g - b < 78) | (r < 243)) & (r > 135)
        dark = (r < 111) & (g < 111) & (b < 106) & (r + 10 > b)
        local[((warm & (near > 0)) | (dark & (cv.dilate(local, None, iterations=2) > 0)))] = 255
    else:
        # Restore thin white / skin contours against a cyan field, without
        # claiming the similarly coloured streaks elsewhere in the shot.
        near = cv.dilate(local, None, iterations=3)
        support = ((r > b - 46) & (r > g - 45)) | ((r < 100) & (b < 145))
        if ((b > r + 46) & (g > r + 6)).mean() > 0.3:
            local[(near > 0) & support] = 255
    local[:] = cv.morphologyEx(local, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    return out


def _translation(src, dest, hidden, other):
    """Median of mutually consistent background LK anchor displacements."""
    a = cv.cvtColor(src, cv.COLOR_BGR2GRAY)
    b = cv.cvtColor(dest, cv.COLOR_BGR2GRAY)
    p = cv.goodFeaturesToTrack(
        a, 80, 0.015, 8, mask=cv.bitwise_not(cv.dilate(hidden, None, iterations=6))
    )
    if p is None or len(p) < 5:
        return None
    args = dict(winSize=(19, 19), maxLevel=2)
    q, s, _ = cv.calcOpticalFlowPyrLK(a, b, p, None, **args)
    back, v, _ = cv.calcOpticalFlowPyrLK(b, a, q, None, **args)
    u, w = np.rint(q[:, 0]).astype(int).T
    H, W = a.shape
    clear = cv.dilate(other, None, iterations=5) == 0
    valid = (s[:, 0] > 0) & (v[:, 0] > 0) & (np.linalg.norm((back - p)[:, 0], axis=1) < 1.25)
    valid &= (u >= 0) & (w >= 0) & (u < W) & (w < H) & clear[w.clip(0, H - 1), u.clip(0, W - 1)]
    d = (q - p)[valid, 0]
    if len(d) < 5:
        return None
    agree = np.linalg.norm(d[:, None] - d[None, :], axis=2) < 2.0
    support = agree[np.argmax(agree.sum(1))]
    if support.sum() < max(5, 0.35 * len(d)):
        return None
    delta = np.median(d[support], axis=0)
    if 0.75 < np.linalg.norm(delta) < min(H, W) * 0.38:
        return delta
    return None


def _transfer(src, hidden, neighbors):
    """Pick donors by reprojection onto unoccluded neighbourhoods on both frames."""

    def box(plane):
        return cv.boxFilter(plane, cv.CV_32F, (45, 45), normalize=False)

    best = np.full(hidden.shape, 16.0, np.float32)
    pixels = np.zeros_like(src)
    visible = cv.dilate(hidden, None, iterations=3) == 0
    for t, ref, other in neighbors:
        offset = _translation(src, ref, hidden, other)
        avoid = cv.dilate(other, None, iterations=5)
        for shift in [None, offset] if offset is not None else [None]:
            if shift is not None:
                m = np.array([[1, 0, shift[0]], [0, 1, shift[1]]], np.float32)
                wh = hidden.shape[::-1]
                view = cv.warpAffine(ref, m, wh, flags=cv.WARP_INVERSE_MAP | cv.INTER_LINEAR)
                missing = cv.warpAffine(
                    avoid, m, wh, flags=cv.WARP_INVERSE_MAP | cv.INTER_NEAREST, borderValue=255
                )
            else:
                view, missing = ref, avoid
            overlap = visible & (missing == 0)
            count = box(overlap.astype(np.uint8))
            err = cv.absdiff(view, src)
            cost = box(cv.cvtColor(err, cv.COLOR_BGR2GRAY) * overlap) / np.maximum(count, 1)
            valid = (hidden > 0) & (missing == 0) & (count >= 320)
            # Reject colours unlike any visible local support, even in a
            # photometrically stable neighbourhood with a new occluder.
            lo = cv.erode(np.where(overlap[..., None], src, 255), np.ones((45, 45), np.uint8))
            hi = cv.dilate(np.where(overlap[..., None], src, 0), np.ones((45, 45), np.uint8))
            check = cv.add(cv.subtract(lo, view), cv.subtract(view, hi))
            valid &= cv.inRange(check, (0, 0, 0), (24, 24, 24)) > 0
            score = cost + 650 / np.maximum(count, 1) + 0.08 * abs(t)
            take = valid & (score < best)
            best[take] = score[take]
            cv.copyTo(view, take.astype(np.uint8), pixels)
    return pixels, best < 16


def _arc(src, cover, plate):
    """Continue a narrow rising or falling stroke only between agreeing banks."""
    x, y, w, h = cv.boundingRect(cover)
    if x < 50 or x + w + 50 >= src.shape[1] or y < 50 or h < 100:
        return
    # Detect a two-tone arc. On a dark field the upper (white) band is
    # visible, whereas the lower (dark) one shows up on a light field.
    luma = cv.cvtColor(src, cv.COLOR_BGR2GRAY)
    area = luma[y - 50 : y + int(0.7 * h)]
    scans = []
    for band in [range(x - 50, x), range(x + w, x + w + 50)]:
        points = []
        for j in band:
            col = area[:, j]
            cuts = np.flatnonzero(np.diff((col < 180).astype(np.int8)))
            for a, b in zip(cuts[:-1], cuts[1:], strict=True):
                if 3 <= b - a <= 15 and a > 1 and b + 2 < len(col):
                    values = col[a + 1 : b + 1]
                    if j < x and values.mean() > 200 and max(col[a - 1], col[b + 2]) < 165:
                        points.append((j, y - 50 + 0.5 * (a + b + 1) + b - a + 1, b - a))
                    if j >= x and values.mean() < 142 and min(col[a - 1], col[b + 2]) > 187:
                        points.append((j, y - 50 + 0.5 * (a + b + 1), b - a))
        if len(points) < 20:
            return
        cloud = np.array(points)
        mid = np.median(cloud[:, 1])
        filtered = cloud[np.abs(cloud[:, 1] - mid) < 24]
        if len(filtered) < 20:
            return
        scans.append(filtered)
    data = np.concatenate(scans)
    xx, yy, width = data.T
    for _ in range(2):
        curve = np.polyfit(xx, yy, 2)
        good = np.abs(np.polyval(curve, xx) - yy) < 1.8
        if np.mean(good) < 0.84 or good.sum() < 45:
            return
        xx, yy, width = xx[good], yy[good], width[good]
    if abs(curve[0]) * w > 0.22 or np.std(width) > 2.5:
        return
    centers = np.polyval(curve, np.arange(x, x + w))
    if np.any(np.abs(np.diff(centers)) > 1.15):
        return
    if min((xx < x).sum(), (xx > x + w - 1).sum()) < 12:
        return
    # Interpolate two endpoint palettes. This is entirely synthetic.
    colors = src[np.rint(yy).astype(int), xx.astype(int)]
    banks = [np.median(colors[sign * (xx - x - w / 2) > 0], axis=0) for sign in (-1, 1)]
    if not np.isfinite(banks).all() or np.linalg.norm(banks[0] - banks[1]) > 100:
        return
    delta = np.abs(np.arange(len(src))[:, None] - centers)
    region = (delta <= np.median(width) * 0.5) & (
        cv.dilate(cover, None, iterations=5)[:, x : x + w] > 0
    )
    tones = np.linspace(*banks, w).astype(np.uint8)
    rows, cols = np.where(region)
    plate[rows, cols + x] = tones[cols]


def complete(
    image: np.ndarray, role: str, mask: np.ndarray, neighbors: list
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return visible foreground, underpainted image and actual temporal donor mask."""
    if role not in ("sky", "runner") or mask.shape != image.shape[:2] or mask.dtype != np.uint8:
        raise ValueError("Expected a sky or runner silhouette")
    result = image.copy()
    observed = np.zeros_like(mask)
    if not cv.countNonZero(mask) or np.all(mask):
        return mask.copy(), result, observed
    improved = _refine(image, role, mask)
    rect = _bounds(improved, 56)
    src = image[rect]
    target = improved[rect]
    refs = [
        (t, f[rect], _refine(f, role, m)[rect])
        for t, f, m in neighbors[:6]
        if t and cv.countNonZero(m)
    ]
    pixels, accepted = _transfer(src, target, refs)
    # Avoid bleeding a fringe of the foreground into the spatial estimate.
    expanded = cv.dilate(target, None, iterations=5)
    if role == "runner":
        _, y, _, h = cv.boundingRect(target)
        head = expanded[: y + max(1, int(0.18 * h))]
        head[:] = cv.dilate(head, None, iterations=3)
    base = src.copy()
    base[accepted] = pixels[accepted]
    expanded[accepted] = 0
    plate = cv.inpaint(base, expanded, 4, cv.INPAINT_TELEA)
    if role == "runner":
        _arc(src, target, plate)
        accepted &= np.all(pixels == plate, axis=2)
    # Include anti-aliased fringes still visible against the restored plate.
    border = cv.dilate(target, None, iterations=3 if role == "runner" else 2)
    if role == "runner":
        margin = border[: y + max(1, int(0.18 * h))]
        margin[:] = cv.dilate(margin, None, iterations=4)
    delta = cv.inRange(cv.absdiff(src, plate), (0, 0, 0), (14, 14, 14))
    more = (border > 0) & (delta == 0)
    if role == "runner":
        # Hair is dark and sits close to a bright, moving graphic.
        more[: len(margin)] &= src[: len(margin)].min(2) < 196
    target[more] = 255
    target[:] = cv.morphologyEx(target, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    cv.copyTo(plate, target, result[rect])
    observed[rect][accepted] = 255
    return improved, result, observed

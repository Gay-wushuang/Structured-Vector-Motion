"""Research-only planar similarity candidate, using independent dense checks.

Sparse first-frame flow proposes a pose; it cannot authorize one. Validate four
regions with textured interiors plus a separate boundary band on every frame.
No temporal filling, propagated masks or semantic assignments.
"""

import cv2 as cv
import numpy as np


def _pose(ref, gray, pts):
    dst, st, photo = cv.calcOpticalFlowPyrLK(ref, gray, pts, None)
    if dst is None:
        return None
    back, rev, _ = cv.calcOpticalFlowPyrLK(gray, ref, dst, None)
    if back is None:
        return None
    good = (st & rev).ravel().astype(bool)
    good &= (np.linalg.norm(back - pts, axis=2).ravel() < 0.85) & (photo.ravel() < 24)
    if good.sum() < 40:
        return None
    m, _ = cv.estimateAffinePartial2D(pts[good], dst[good], ransacReprojThreshold=1.6)
    if m is None or not np.isfinite(m).all():
        return None
    error = np.linalg.norm(cv.transform(pts, m) - dst, axis=2).ravel()
    agree = good & (error < 1.6)
    if agree.sum() < 40 or np.median(error[agree]) > 0.7:
        return None
    return m, pts[agree, 0]


def _validate(gray, m, xy, levels, regions):
    h, w = gray.shape
    p = cv.transform(xy[:, None, :], m)[:, 0]
    visible = (p[:, 0] >= 0) & (p[:, 0] < w - 1) & (p[:, 1] >= 0) & (p[:, 1] < h - 1)
    if visible.mean() < 0.89:
        return False
    x, y = p[:, 0].copy(), p[:, 1].copy()
    edge = cv.Canny(gray, 45, 100)
    distance = cv.distanceTransform(255 - edge, cv.DIST_L2, 3)

    def sample(img):
        return cv.remap(img, x[:, None], y[:, None], cv.INTER_LINEAR).ravel()

    near = sample(distance) < 2
    tone = np.abs(sample(cv.GaussianBlur(gray, (5, 5), 1)).astype(float) - levels) < 32
    n = np.bincount(regions[visible], minlength=5)
    if min(n) < 36:
        return False

    def rates(ok):
        return np.bincount(regions[visible & ok], minlength=5) / n

    a, b = rates(near), rates(tone)
    return (
        min(a[:4]) > 0.65
        and min(b[:4]) > 0.64
        and a[4] > 0.60
        and b[4] > 0.60
        and np.average(a[:4], weights=n[:4]) > 0.74
        and np.average(b[:4], weights=n[:4]) > 0.7
    )


def estimate(frames: np.ndarray, mask: np.ndarray) -> dict | None:
    """Fit a whole-window planar candidate or abstain if any sample is unsupported."""
    if (
        frames.ndim != 4
        or frames.shape[-1] != 3
        or frames.dtype != np.uint8
        or not 3 <= len(frames) <= 24
        or mask.shape != frames.shape[1:3]
        or mask.dtype != np.uint8
    ):
        return None
    ref = cv.cvtColor(frames[0], cv.COLOR_BGR2GRAY)
    x, y, w, h = cv.boundingRect(mask)
    if min(w, h) < 80:
        return None
    pts = cv.goodFeaturesToTrack(ref, 520, 0.004, 7, mask=cv.erode(mask, np.ones((9, 9), np.uint8)))
    if pts is None or len(pts) < 48:
        return None
    edge = cv.Canny(ref, 45, 100)
    inside = cv.erode(mask, np.ones((19, 19), np.uint8))
    band = cv.morphologyEx(mask, cv.MORPH_GRADIENT, np.ones((19, 19), np.uint8))
    # Exclude the actual fitting points from the dense witness set.
    for px, py in pts[:, 0].astype(int):
        cv.circle(edge, (int(px), int(py)), 3, 0, -1)
    iy, ix = np.where((edge > 0) & ((inside > 0) | (band > 0)))
    step = max(1, len(ix) // 12000)
    iy, ix = iy[::step], ix[::step]
    if len(ix) < 400:
        return None
    regions = np.where(band[iy, ix] > 0, 4, (ix >= x + w / 2).astype(int) + 2 * (iy >= y + h / 2))
    xy = np.column_stack([ix, iy]).astype(np.float32)
    levels = cv.GaussianBlur(ref, (5, 5), 1)[iy, ix].astype(float)
    values = [[1.0, 0.0, 0.0, 0.0]]
    minimum = len(pts)
    prev = 1.0
    last = pts
    gain = 0.0
    for frame in frames[1:]:
        gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        result = _pose(ref, gray, pts)
        if result is None:
            return None
        m, inliers = result
        z = complex(m[0, 0], m[1, 0])
        pose = cv.transform(pts, m)
        if (
            not 0.78 <= abs(z) <= 1.3
            or abs(np.angle(z)) > 0.56
            or abs(np.angle(z / prev)) > 0.14
            or abs(abs(z / prev) - 1) > 0.095
            or np.max(np.linalg.norm(pose - last, axis=2)) > 0.09 * min(ref.shape)
        ):
            return None
        hull = cv.convexHull(inliers)
        if cv.contourArea(hull) < 0.12 * w * h or not _validate(gray, m, xy, levels, regions):
            return None
        values.append([round(float(v), 8) for v in (z.real, z.imag, m[0, 2], m[1, 2])])
        minimum = min(minimum, len(inliers))
        gain = max(gain, abs(z - 1) * min(w, h) / 3)
        prev, last = z, pose
    if gain < 1.25:
        return None
    return dict(
        type="similarity",
        values=values,
        minInliers=minimum,
        tested=len(pts),
        method="planar-edges-v1",
    )

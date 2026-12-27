"""Research-only similarity hypotheses from a single supplied reference mask.

All tracks link to the first frame, never to a propagated object identity.
A weak frame rejects the whole window. No gaps or extrapolated transforms.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np


def _fit(src, dst, good, span):
    # Hold out corners across the detector's quality ranking for validation.
    witness = np.arange(len(src)) % 4 == 0
    train = good & ~witness
    if train.sum() < 10 or (good & witness).sum() < 3:
        return None
    a, b = src[train], dst[train]
    i, j = np.triu_indices(len(a), 1)
    wide = np.abs(a[i] - a[j]) > max(12, 0.18 * span)
    if wide.sum() < 10:
        return None
    i, j = i[wide], j[wide]
    # Complex multiplication encodes scale and orientation without a reflection.
    slopes = (b[i] - b[j]) / (a[i] - a[j])
    z = np.median(slopes.real) + 1j * np.median(slopes.imag)
    shift = b - z * a
    t = np.median(shift.real) + 1j * np.median(shift.imag)
    keep = train & (np.abs(dst - z * src - t) < 1.6)
    if keep.sum() < max(10, 0.7 * (~witness).sum()):
        return None
    a, b = src[keep], dst[keep]
    centered = a - a.mean()
    axes = np.linalg.svd(np.column_stack([centered.real, centered.imag]), compute_uv=False)
    if axes[-1] < max(3, 0.045 * span) * np.sqrt(len(a)):
        return None
    z = np.vdot(centered, b - b.mean()) / np.vdot(centered, centered).real
    t = b.mean() - z * a.mean()
    error = np.abs(z * src + t - dst)
    inliers = good & (error < 1.6)
    if (
        (inliers & witness).sum() < max(3, 0.7 * witness.sum())
        or inliers.sum() < 0.74 * len(src)
        or np.median(error[inliers]) > 0.7
    ):
        return None
    return z, t, int(inliers.sum())


def estimate(frames: np.ndarray, mask: np.ndarray) -> dict | None:
    """Return a restricted, independently checked candidate or abstain."""
    if (
        frames.dtype != np.uint8
        or frames.ndim != 4
        or frames.shape[-1] != 3
        or not 3 <= len(frames) <= 24
        or mask.shape != frames.shape[1:3]
    ):
        return None
    ref = cv.cvtColor(frames[0], cv.COLOR_BGR2GRAY)
    inside = cv.erode((mask != 0).astype(np.uint8), np.ones((7, 7), np.uint8))
    _, _, w, h = cv.boundingRect(inside)
    if min(w, h) < 20:
        return None
    pts = cv.goodFeaturesToTrack(ref, 128, 0.012, 6, mask=inside)
    if pts is None or len(pts) < 16:
        return None
    span = float(np.hypot(w, h))
    src = pts[:, 0, 0].astype(float) + 1j * pts[:, 0, 1]
    values = [[1.0, 0.0, 0.0, 0.0]]
    minimum = len(pts)
    prev = src
    prev_z = 1.0
    gain = 0.0
    for frame in frames[1:]:
        gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        nxt, forward, photo = cv.calcOpticalFlowPyrLK(ref, gray, pts, None)
        if nxt is None:
            return None
        back, reverse, _ = cv.calcOpticalFlowPyrLK(gray, ref, nxt, None)
        if back is None:
            return None
        # LK's patch error is photometric. The round trip and fit residual use pixels.
        good = (forward & reverse).ravel().astype(bool)
        good &= (photo.ravel() < 24) & (np.linalg.norm(back - pts, axis=2).ravel() < 0.85)
        good &= (nxt[:, 0, :] >= 0).all(1) & (nxt[:, 0, :] < ref.shape[::-1]).all(1)
        dst = nxt[:, 0, 0].astype(float) + 1j * nxt[:, 0, 1]
        fitted = _fit(src, dst, good, span)
        if fitted is None:
            return None
        z, t, count = fitted
        pose = z * src + t
        if (
            not 0.78 <= abs(z) <= 1.3
            or abs(np.angle(z)) > 0.56
            or abs(np.angle(z / prev_z)) > 0.14
            or abs(abs(z / prev_z) - 1) > 0.095
            or np.max(abs(pose - prev)) > 0.09 * min(ref.shape)
        ):
            return None
        # A pure translation belongs to the existing simpler estimator.
        gain = max(gain, abs(z - 1) * float(np.median(abs(src - src.mean()))))
        values.append([round(float(x), 8) for x in (z.real, z.imag, t.real, t.imag)])
        minimum = min(minimum, count)
        prev, prev_z = pose, z
    if gain < 1.25:
        return None
    return dict(type="similarity", values=values, minInliers=minimum, tested=len(pts))

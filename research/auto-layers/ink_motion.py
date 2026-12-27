"""Local research filters for illustrated shots. No SVM identity or edit authority."""

from __future__ import annotations

import cv2 as cv
import numpy as np


def gray(frame: np.ndarray) -> np.ndarray:
    return cv.cvtColor(frame, cv.COLOR_BGR2GRAY)


def sharpness(frame: np.ndarray) -> float:
    """Normalized high-band power. A proxy for cadence, not a quality score."""
    g = gray(frame)
    x, y = cv.spatialGradient(g)
    energy = cv.norm(x) ** 2 + cv.norm(y) ** 2
    return cv.norm(cv.Laplacian(g, cv.CV_32F)) / max(1.0, energy**0.5)


def _grid(h: int, w: int) -> np.ndarray:
    return np.mgrid[:h, :w][::-1].transpose(1, 2, 0).astype(np.float32)


def _aligned(
    anchor: np.ndarray, other: np.ndarray, grid: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    h, w = anchor.shape[:2]
    a, b = (
        cv.resize(gray(f), (w // 2, h // 2), interpolation=cv.INTER_AREA) for f in (anchor, other)
    )
    dis = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
    forward = dis.calc(a, b, None)
    reverse = dis.calc(b, a, None)
    field = cv.resize(forward, (w, h)) * 2
    sample = grid + field
    back = cv.remap(
        reverse, (sample - 0.5) * 0.5, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE
    )
    error = field + back * 2
    valid = (np.sum(error**2, axis=2) < 0.65**2) & (np.sum(field**2, axis=2) < 6**2)
    valid &= (
        (sample[:, :, 0] >= 1)
        & (sample[:, :, 0] < w - 2)
        & (sample[:, :, 1] >= 1)
        & (sample[:, :, 1] < h - 2)
    )
    aligned = cv.remap(other, sample, None, cv.INTER_CUBIC, borderMode=cv.BORDER_REFLECT_101)
    return aligned, valid


def temporal(previous: np.ndarray, current: np.ndarray, following: np.ndarray) -> np.ndarray:
    """Require two consistent neighbours. Leave disocclusions and sparks alone."""
    grid = _grid(*current.shape[:2])
    a, ok_a = _aligned(current, previous, grid)
    b, ok_b = _aligned(current, following, grid)
    residual = np.maximum(cv.absdiff(a, current), cv.absdiff(b, current)).max(axis=2)
    spread = cv.absdiff(a, b).max(axis=2)
    delta = a.astype(np.int16) + b.astype(np.int16) - 2 * current.astype(np.int16)
    # Bounded correction in flat or low contrast areas. Do not erase fine ink.
    g = gray(current)
    contrast = cv.dilate(g, None) - cv.erode(g, None)
    weight = np.clip((19.0 - residual.astype(np.float32)) / 12, 0, 1) * np.clip(
        (18.0 - spread.astype(np.float32)) / 10, 0, 1
    )
    weight *= np.clip((95.0 - contrast.astype(np.float32)) / 85, 0, 1)
    weight *= ok_a & ok_b
    out = current.astype(np.int16) + np.rint(delta * (0.28 * weight[:, :, None])).astype(np.int16)
    return np.clip(out, 0, 255).astype(np.uint8)


def balance(frame: np.ndarray, target: float) -> tuple[np.ndarray, float]:
    """Recover soft exposures only, with a cap on overshoot and no grain boost."""
    level = sharpness(frame)
    if level < 0.08 or level >= target:
        return frame, 0.0
    g = gray(frame)
    gate = np.clip(((cv.dilate(g, None) - cv.erode(g, None)).astype("f") - 12) / 36, 0, 1)
    delta = (g.astype("f") - cv.GaussianBlur(g.astype("f"), (5, 5), 0.85)) * gate

    def correct(amount):
        effect = np.clip(np.rint(amount * delta), -7, 7).astype(np.int16)
        return np.clip(frame.astype(np.int16) + effect[:, :, None], 0, 255).astype(np.uint8)

    trial = correct(0.12)
    gain = (sharpness(trial) - level) / 0.12
    if gain < 0.02:
        return frame, 0.0
    amount = min(0.18, (target - level) / gain)
    return correct(amount), amount


def similarity(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Least squares similarity about the measured centroid, without reflection."""
    p, q = a.mean(axis=0), b.mean(axis=0)
    left, right = a - p, b - q
    denom = float((left**2).sum())
    if denom < 1:
        raise ValueError("退化的轮廓支点")
    c = float(np.sum(left * right)) / denom
    s = float(np.sum(left[:, 0] * right[:, 1] - left[:, 1] * right[:, 0])) / denom
    linear = np.float64([[c, -s], [s, c]])
    return np.column_stack((linear, q - linear @ p))


def observe(
    reference: np.ndarray, current: np.ndarray, points: np.ndarray
) -> tuple[np.ndarray | None, dict]:
    """Direct first-frame matches only. Never extrapolate missing support."""
    if points is None or len(points) < 16:
        return None, dict(reason="few-corners")
    options = dict(winSize=(19, 19), maxLevel=3, criteria=(3, 18, 0.01))
    f, s, photo = cv.calcOpticalFlowPyrLK(reference, current, points, None, **options)
    back, t, _ = cv.calcOpticalFlowPyrLK(current, reference, f, None, **options)
    # OpenCV's default error is patch intensity discrepancy. Pixel distance
    # comes from round-trip coordinates and similarity residuals separately.
    valid = (
        (s * t).ravel().astype(bool)
        & (photo.ravel() < 22)
        & (np.linalg.norm(points - back, axis=2).ravel() < 0.65)
    )
    a, b = points[:, 0].astype(float), f[:, 0].astype(float)
    keep = valid.copy()
    for radius in (3.0, 2.0, 1.65):
        if keep.sum() < max(13, len(a) * 0.34):
            return None, dict(reason="low-support")
        transform = similarity(a[keep], b[keep])
        err = np.linalg.norm(a @ transform[:, :2].T + transform[:, 2] - b, axis=1)
        keep = valid & (err < radius)
    if keep.sum() < max(13, len(a) * 0.34) or np.min(np.linalg.eigvalsh(np.cov(a[keep].T))) < 80:
        return None, dict(reason="concentrated-support")
    transform = similarity(a[keep], b[keep])
    if (
        abs(np.linalg.norm(transform[0, :2]) - 1) > 0.025
        or abs(transform[0, 1]) > 0.04
        or np.linalg.norm((a[keep] - b[keep]).mean(axis=0)) > 22
    ):
        return None, dict(reason="large-motion")
    return transform, dict(
        points=len(a),
        accepted=int(keep.sum()),
        medianResidualPx=round(float(np.median(err[keep])), 4),
    )


def _red(frame: np.ndarray) -> np.ndarray:
    b, g, r = cv.split(frame.astype(np.int16))
    return ((r > g + 24) & (r > b + 14)).astype(np.uint8)


def restore(
    reference: np.ndarray,
    current: np.ndarray,
    mask: np.ndarray,
    transform: np.ndarray,
    strength: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Return one fitted, light-aware rigid detail candidate and its influence."""
    if not 0 <= strength <= 1:
        raise ValueError("参考强度需位于 0 到 1")
    h, w = mask.shape
    expected = cv.warpAffine(
        reference, transform, (w, h), flags=cv.INTER_LANCZOS4, borderMode=cv.BORDER_REFLECT_101
    )
    area = cv.warpAffine(mask, transform, (w, h))
    # Keep the original moving red lights and avoid printing reference sparks.
    glow = cv.dilate(_red(expected) | _red(current), np.ones((5, 5), np.uint8))
    a, b = gray(expected), gray(current)
    error = cv.GaussianBlur(cv.absdiff(a, b), (0, 0), 4)
    # Reject local occlusion, lost registration and changing bright glints.
    local = np.clip((40.0 - error.astype("f")) / 20, 0, 1)
    glint = ((np.maximum(a, b) > 214) & (cv.absdiff(a, b) > 95) & (error > 20)).astype(np.uint8)
    protect = cv.GaussianBlur(np.maximum(glow, glint).astype("f"), (0, 0), 2)
    weight = (area.astype("f") / 255) * local * (1 - protect) * strength
    weight[glow > 0] = 0
    # Keep current diffuse illumination. Avoid a new double outline if the
    # local correspondence is ambiguous by excluding large mismatches above.
    light = cv.GaussianBlur(current.astype("f") - expected.astype("f"), (0, 0), 6)
    detail = expected.astype("f") + np.clip(light, -12, 12)
    candidate = current.astype("f") + weight[:, :, None] * (detail - current)
    return np.clip(np.rint(candidate), 0, 255).astype(np.uint8), np.rint(weight * 255).astype(
        np.uint8
    )

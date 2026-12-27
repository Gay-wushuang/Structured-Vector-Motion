"""Candidate only: estimate concentric bright rings on one or two saturated fields."""

import cv2 as cv
import numpy as np


def _mode(pixels):
    p = pixels[np.ptp(pixels, axis=1) > 38]
    if len(p) < max(48, len(pixels) * 0.12):
        return None
    q = (p.astype(np.int32) // 16) @ np.array([256, 16, 1])
    hist = np.bincount(q)
    if hist.max() < len(pixels) * 0.07:
        return None
    return np.median(p[q == hist.argmax()], axis=0).astype(np.int16)


def _field(f, key):
    delta = f.astype(np.int16) - key
    near = (np.ptp(delta, axis=2) < 24) & (delta.min(2) > -24) & (delta.max(2) < 44)
    return near, delta.mean(axis=2)


def _region(frame, occluded):
    h, w = frame.shape[:2]
    y, x = np.ogrid[:h, :w]
    boundary = (x < 0.05 * w) | (x >= 0.95 * w) | (y < 0.07 * h)
    groups = []
    near = []
    for left in [True, False]:
        side = (x < w / 2) == left
        key = _mode(frame[boundary & side & (occluded == 0)])
        if key is None:
            return None
        m, z = _field(frame, key)
        known = (m & side & (occluded == 0)).astype(np.uint8)
        iy, ix = np.where(cv.erode(known, np.ones((5, 5), np.uint8)))
        if len(ix) < 0.022 * h * w:
            return None
        step = max(1, len(ix) // 18000)
        iy, ix = iy[::step], ix[::step]
        g = z[iy, ix]
        if g.std() < 3:
            return None
        groups.append((key, ix + 0.5, iy + 0.5, g))
        near.append(m)
    return groups, near


def _spectrum(groups, cx, cy, size):
    L = int(8 * size)
    fft = []
    for _, x, y, g in groups:
        r = np.hypot(x - cx, y - cy)
        v = np.bincount(r.round().astype(int), weights=g - g.mean())
        spec = np.fft.rfft(v, L) / (len(r) * g.std())
        fft.append(spec)
    f = np.mean(fft, axis=0)
    i = abs(f[65:330]).argmax() + 65
    return abs(f[i]), i, -np.angle(f[i]), min(abs(v[i]) for v in fft)


def _subjects(near, occluded, salient, split, cx):
    h, w = occluded.shape
    x = np.arange(w)[None, :]
    bg = near[0] | near[1]
    if split:
        bg = (near[0] & (x < cx + 0.035 * w)) | (near[1] & (x > cx - 0.035 * w))
    ink = (~bg) & (occluded == 0)
    subjects = []
    for i in range(2 if split else 1):
        take = ink & (((x < cx) == (i == 0)) if split else True)
        kernel = np.ones((3, 3), np.uint8)
        clean = cv.morphologyEx(take.astype(np.uint8), cv.MORPH_OPEN, kernel)
        contours, _ = cv.findContours(clean, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        mask = np.zeros_like(occluded)
        cv.drawContours(mask, [max(contours, key=cv.contourArea)], 0, 255, -1)
        # Keep fine keys connected to the main component. Never paint over lettering.
        halo = cv.dilate(mask, np.ones((9, 9), np.uint8))
        mask[(halo > 0) & take] = 255
        mask[(salient > 0) & take & (cv.dilate(mask, kernel) > 0)] = 255
        mask[occluded > 0] = 0
        if not 0.05 < (mask > 0).mean() < (0.48 if split else 0.85):
            return None
        subjects.append(mask)
    return subjects


def _hex(color):
    return "#" + bytes(np.clip(np.rint(color[::-1]), 0, 255).astype(np.uint8)).hex()


def _arc(cx, cy, r, side, reverse=False):
    # Two quarter-circle Beziers, explicitly reversed on the inner edge.
    x = side * r
    y = -r if reverse else r
    k = 0.55228475
    cmd = "L" if reverse else "M"
    return (
        f"{cmd}{cx:g} {cy - y:.2f}C{cx + k * x:.2f} {cy - y:.2f} "
        f"{cx + x:.2f} {cy - k * y:.2f} {cx + x:.2f} {cy:g}"
        f"C{cx + x:.2f} {cy + k * y:.2f} {cx + k * x:.2f} {cy + y:.2f} {cx:g} {cy + y:.2f}"
    )


def fit(frame: np.ndarray, occluded: np.ndarray, salient: np.ndarray) -> dict | None:
    """Infer a complete SVG underpaint and disjoint foreground mask candidates."""
    if (
        frame.ndim != 3
        or frame.shape[2] != 3
        or frame.dtype != np.uint8
        or min(frame.shape[:2]) < 120
        or max(frame.shape[:2]) > 4 * min(frame.shape[:2])
        or any(m.shape != frame.shape[:2] or m.dtype != np.uint8 for m in (occluded, salient))
    ):
        return None
    region = _region(frame, occluded)
    if region is None:
        return None
    groups, near = region
    h, w = frame.shape[:2]
    size = min(w, h)
    cx, cy = w / 2, h / 2
    for step in (0.014, 0.004, 0.001):
        offsets = [round(i * size * step) for i in range(-2, 3)]
        score, i, phase, floor, cx, cy = max(
            (*_spectrum(groups, cx + dx, cy + dy, size), cx + dx, cy + dy)
            for dx in offsets
            for dy in offsets
        )
    if score < 0.175 or floor < 0.135:
        return None
    period = 8 * size / i
    if period < 6:
        return None
    split = np.linalg.norm(groups[0][0] - groups[1][0]) > 50
    masks = _subjects(near, occluded, salient, split, cx)
    if not masks:
        return None
    paths = []
    radii = np.arange(
        (phase / (2 * np.pi) % 1) * period, np.hypot(w / 2, h / 2) + 0.1 * size, period
    )
    for side, (key, x, y, g) in zip((-1, 1), groups, strict=True):
        r = np.hypot(x - cx, y - cy)
        angle = np.abs(np.angle(np.exp(1j * (2 * np.pi * r / period - phase))))
        if min((angle < 0.4).sum(), (angle > 1.8).sum()) < 24:
            return None
        delta = g[angle < 0.4].mean() - g[angle > 1.8].mean()
        if not np.isfinite(delta) or delta < 2.5:
            return None
        # Check that distinct radii support the signal, not just one halo.
        bins = np.rint(r / period - phase / (2 * np.pi)).astype(int)
        peaks = 0
        for j in np.unique(bins):
            bright = g[(bins == j) & (angle < 0.5)]
            dark = g[(bins == j) & (angle > 1.8)]
            if min(len(bright), len(dark)) > 14 and bright.mean() - dark.mean() > 2:
                peaks += 1
        if peaks < 5:
            return None
        edge = 0 if side < 0 else w
        if not split:
            key = (groups[0][0] + groups[1][0]) * 0.5
        paths.append(dict(d=f"M{cx:g} 0L{edge} 0L{edge} {h}L{cx:g} {h}Z", color=_hex(key)))
        for fraction, intensity in ((0.105, 0.4), (0.059, 1.0)):
            d = ""
            for rad in radii:
                width = period * fraction * np.clip(rad / (size * 0.6), 0.5, 1.25)
                d += (
                    _arc(cx, cy, rad + width, side)
                    + _arc(cx, cy, max(0, rad - width), side, True)
                    + "Z"
                )
            paths.append(dict(d=d, color=_hex(key + intensity * delta)))
    return dict(paths=paths, masks=masks, confidence=float(min(1, score * np.sqrt(2))))

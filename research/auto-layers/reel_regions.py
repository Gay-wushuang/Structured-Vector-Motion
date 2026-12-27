"""Fast clip-style region candidates. Colours gate geometry, never establish identity."""

import cv2 as cv
import numpy as np


def _stats(m):
    n, labels, stats, _ = cv.connectedComponentsWithStats(m.astype(np.uint8))
    return labels, stats


def _blobs(m, minimum):
    _, stats = _stats(m)
    return sorted(
        [tuple(int(k) for k in row) for row in stats[1:] if row[-1] >= minimum],
        key=lambda k: -k[-1],
    )


def _dark(f):
    return cv.inRange(f, (0, 0, 0), (90, 84, 85))


NAMES = {
    "runner": "跑道人物候选",
    "sky": "空中人物候选",
    "hand": "右侧拇指候选",
    "fingers": "左侧握持手指候选",
    "phone": "手机面板候选",
    "warm": "暖色主体候选",
}


def _item(key, m):
    return key, NAMES[key], (m > 0).astype(np.uint8) * 255


def _rails(b, g, r):
    h, w = b.shape
    rails = (r > g + 100) & (b > g + 56) & (r > b + 42)
    labels, stats = _stats(rails)
    lines = []
    for i, (x, y, W, H, area) in enumerate(stats[1:], 1):
        if H < 0.3 * h or W > 0.6 * H or area < H * 3:
            continue
        ys, xs = np.where(labels[y : y + H, x : x + W] == i)
        # Robust outer edges from parallel trim components.
        a, c = np.polyfit(ys + y, xs + x, 1)
        if abs(a) > 0.5:
            continue
        err = xs + x - (a * (ys + y) + c)
        width = np.percentile(np.abs(err), 95)
        if width > w * 0.026 or width < 2:
            continue
        lines.append((int(area), a, c, width))
    lines = sorted(lines, reverse=True)
    if not lines:
        return None
    _, a, c, radius = lines[0]
    y = np.arange(h)
    left = a * y + c - radius
    right = None
    for _, u, v, d in lines[1:]:
        if abs(u - a) > 0.045 or abs((u - a) * h / 2 + v - c) < 0.22 * w:
            continue
        if (u - a) * h / 2 + v - c > 0:
            right = u * y + v + d
        else:
            right = left + 2 * radius
            left = u * y + v - d
        break
    return left, right, a, radius, rails


def _phone(f):
    h, w = f.shape[:2]
    b, g, r = cv.split(f.astype(np.int16))
    guides = _rails(b, g, r)
    if guides is None:
        return []
    left, right, a, radius, _ = guides
    orange = (r > g + 60) & (g > b + 26) & (g > 57) & (r > 141)
    groups, sizes = _stats(orange)
    large = np.flatnonzero(sizes[:, 4] > w * h * 0.003)
    hand = np.isin(groups, large[large > 0])
    if not 0.012 < hand.mean() < 0.3:
        return []
    # Separate the gripping fingertips from the tapping thumb, including a fingertip
    # that temporarily crosses the screen. Assign whole connected components.
    ids = large[large > 0]
    mid_x = sizes[ids, 0] + sizes[ids, 2] / 2
    mid_y = sizes[ids, 1] + sizes[ids, 3] / 2
    axis = left[mid_y.astype(int)] + radius
    if right is not None:
        axis = (left[mid_y.astype(int)] + right[mid_y.astype(int)]) / 2
    grip = np.isin(groups, ids[mid_x < axis])
    thumb = hand & ~grip
    parts = []
    if grip.any():
        parts.append(_item("fingers", grip))
    if thumb.any():
        # Include the taper of the colour ramp near the wrist.
        ramp = (r > g + 22) & (g > b + 5) & (r > 68)
        ramp_labels, _ = _stats(ramp | thumb)
        keys = np.unique(ramp_labels[thumb])
        wider = np.isin(ramp_labels, keys)
        if wider.sum() < 1.75 * thumb.sum():
            thumb = wider & ~grip
        parts.append(_item("hand", thumb))
    hand = grip | thumb
    if right is None:
        return parts
    x = np.arange(w)[None, :]
    device = (x >= left[:, None]) & (x <= right[:, None]) & ~hand
    if device.mean() < 0.08:
        return []
    white = ((b > 185) & (r > 185) & (g > 185) & device).sum()
    dark = ((b < 75) & (g < 75) & (r < 75) & device).sum()
    if min(white, dark) < 0.08 * device.sum():
        return []
    return [_item("phone", device), *parts]


def _sky(f):
    h, w = f.shape[:2]
    dark = _dark(f)
    candidates = _blobs(dark, 28)
    if len(candidates) != 1:
        return []
    x, y, W, H, n = candidates[0]
    if max(W, H) > h * 0.11 or n < W * H * 0.28:
        return []
    pad = int(max(W, H, np.sqrt(n) * 1.8) * 3.4)
    x0, y0 = max(0, x - pad), max(0, y - pad)
    patch = f[y0 : y + H + pad, x0 : x + W + pad]
    b, g, r = cv.split(patch.astype(np.int16))
    core = ((r > b - 28) & (r > g - 27)) | (r < 85) & (b < 128)
    skin = (r > b + 15) & (r > g + 12)
    if skin.sum() < 12:
        return []
    core = cv.morphologyEx(core.astype(np.uint8), cv.MORPH_OPEN, np.ones((2, 2), np.uint8))
    labels, _ = _stats(cv.dilate(core, np.ones((7, 7), np.uint8)))
    target = labels[y + H // 2 - y0, x + W // 2 - x0]
    if not target:
        return []
    hero = (labels == target) & (core > 0)
    if not 2 * n < hero.sum() < 24 * n or (hero & skin).sum() < 12:
        return []
    out = np.zeros((h, w), np.uint8)
    out[y0 : y0 + len(hero), x0 : x0 + hero.shape[1]] = hero
    return [_item("sky", out)]


def _runner(f):
    h, w = f.shape[:2]
    for x, y, W, H, n in _blobs(_dark(f), int(h * w * 0.0005)):
        if not (0.9 < W / H < 1.65 and 0.034 < H / h < 0.09 and n > W * H * 0.47):
            continue
        mid = x + W // 2
        x0 = mid - 2 * W
        y0 = y - 3 * H
        if x0 < 0 or mid + 2 * W > w or y0 < 0 or y + 4 * H > h:
            continue
        patch = f[y0 : y + 6 * H, x0 : mid + 2 * W]
        b, g, r = cv.split(patch.astype(np.int16))
        warm = (r > g + 21) & (g - b < 74) & (r > b + 8) & (r > 93)
        if warm[H : 3 * H, W : 3 * W].mean() < 0.19:
            continue
        legs = warm[4 * H : 5 * H, W : 3 * W]
        if min(legs[:, :W].mean(), legs[:, W:].mean()) < 0.10:
            continue
        local_dark = (b < 94) & (r < 95) & (g < 90) & (b - r < 32)
        if local_dark[: 2 * H, W : 3 * W].sum() < n * 0.12:
            continue
        # Bound leakage into intersecting graphics by the scale and symmetry of the anchor.
        ry, rx = np.ogrid[: len(r), : r.shape[1]]
        t = (ry - 3 * H) / H
        dist = np.abs(rx - 2 * W) / W
        reach = np.interp(
            t,
            [-2.5, -1.25, -0.25, 1.5, 1.9, 3.9, 4.4, 5.6],
            [0.46, 0.53, 0.95, 1.72, 0.65, 0.76, 1.12, 1.19],
        )
        local_dark &= (t < 1.06) & (dist < 0.59)
        warm &= (t < 2) | (g - b < 50) | (r < 243)
        core = ((warm | local_dark) & (t > -2.5) & (t < 5.65) & (dist < reach)).astype(np.uint8)
        core = cv.morphologyEx(core, cv.MORPH_OPEN, np.ones((3, 3), np.uint8))
        grouped = cv.morphologyEx(core, cv.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        labels, _ = _stats(grouped)
        seed = labels[3 * H + H // 2, 2 * W]
        if seed == 0:
            continue
        subject = labels == seed
        if not 0.08 < subject.mean() < 0.32:
            continue
        out = np.zeros((h, w), np.uint8)
        out[y0 : y0 + len(core), x0 : mid + 2 * W] = subject
        return [_item("runner", out)]
    return []


def _closeup(f):
    h, w = f.shape[:2]
    b, g, r = cv.split(f.astype(np.int16))
    core = (r > g + 22) & (g - b < 75) & (r > b + 11) & (r > 90)
    ratio = core.mean()
    if not 0.04 < ratio < 0.56:
        return []
    if ((b > r + 10) & (g < 95)).mean() > 0.09 and ratio > 0.24:
        return []
    if ratio < 0.24:
        connected = core.astype(np.uint8)
    else:
        neutral = ((b > g - 12) & (b > r - 13) & (b > 219) & (r < 252)) | (
            (r > g - 10) & (g > b - 16) & (g < 84)
        )
        radius = 129 if ratio > 0.28 else 9
        near = cv.dilate(core.astype(np.uint8), np.ones((radius, radius), np.uint8))
        connected = (core | (neutral & (near > 0))).astype(np.uint8)
    connected = cv.morphologyEx(connected, cv.MORPH_OPEN, np.ones((5, 5), np.uint8))
    gap = 17 if ratio > 0.35 else 5
    labels, stats = _stats(
        cv.morphologyEx(connected, cv.MORPH_CLOSE, np.ones((gap, gap), np.uint8))
    )
    if len(stats) < 2:
        return []
    idx = 1 + stats[1:, 4].argmax()
    x, y, W, H, n = stats[idx]
    if not 0.055 < n / (h * w) < 0.6 or H < h * 0.4 or W > w * 0.98:
        return []
    mask = (labels == idx).astype(np.uint8)
    contours, _ = cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        if cv.contourArea(cnt) < 0.004 * w * h:
            cv.drawContours(mask, [cnt], 0, 1, -1)
    return [_item("warm", mask)]


def detect(image: np.ndarray) -> list[tuple[str, str, np.ndarray]]:
    """Return disjoint frame-local region hypotheses. Names never establish identity."""
    if (
        image.dtype != np.uint8
        or image.ndim != 3
        or image.shape[2] != 3
        or min(image.shape[:2]) < 160
    ):
        return []
    b, g, r = cv.split(image[::5, ::5].astype(np.int16))
    blue = ((b > r + 26) & (g > r + 6)).mean()
    if blue > 0.55:
        return _sky(image)
    pink = ((r > g + 82) & (b > g + 37) & (r > b + 46)).mean()
    yellow = ((g > b + 52) & (r > 195)).mean()
    if yellow < 0.12 and pink > 0.023:
        return _phone(image)
    if (
        yellow > 0.13
        and pink > 0.018
        and ((r > g + 60) & (g > b + 26) & (g > 57) & (r > 141)).mean() > 0.055
    ):
        return _runner(image)
    if yellow > 0.20 and blue < 0.025:
        return _closeup(image)
    return []

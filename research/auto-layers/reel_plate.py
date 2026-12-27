"""Complete hidden surfaces *below* the selected layer. Research preview only.

Counts are working pixels on each repaired surface, before palette quantisation.
Only agreement between exposed views counts as temporal support.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np
import reel_regions


def _counts(area, observed):
    n = cv.countNonZero(observed)
    return dict(observed=n, estimated=area - n)


def _spatial(frame, mask):
    h, w = mask.shape
    size = (max(1, w // 4), max(1, h // 4))
    missing = cv.resize(cv.dilate(mask, None, iterations=5), size, interpolation=cv.INTER_NEAREST)
    if missing.all():
        return np.full_like(frame, 32)
    small = cv.resize(frame, size, interpolation=cv.INTER_AREA)
    return cv.resize(cv.inpaint(small, missing, 3, cv.INPAINT_TELEA), (w, h))


def _stationary(image, mask, nearby):
    """Require stable visible context and two agreeing unoccluded samples."""
    support = cv.dilate(mask, None, iterations=6) == 0
    seen = np.zeros_like(mask)
    first = np.zeros_like(image)
    good = np.zeros_like(mask)
    # Preserve the first single-view suggestion separately. It is always
    # classified as an estimate until independently corroborated.
    for delta, other, regions in nearby:
        if not delta or not regions:
            continue
        occ = np.maximum.reduce(list(regions.values()))
        if "fingers" in regions:
            # Also withhold a strip beside the fingers (possible contact shade).
            k = max(3, round(occ.shape[1] * 0.065))
            occ |= cv.dilate(regions["fingers"], np.ones((3, k), np.uint8), anchor=(k - 1, 1))
        free = cv.dilate(occ, None, iterations=9) == 0
        joint = (support & free)[::5, ::5]
        if joint.sum() < 0.045 * joint.size:
            continue
        diff = cv.absdiff(image[::5, ::5], other[::5, ::5])
        if (cv.inRange(diff, (0, 0, 0), (19, 19, 19))[joint] != 0).mean() < 0.84:
            continue
        eligible = (mask > 0) & free
        # Require corroboration before counting any proposed sample as observed.
        agrees = cv.inRange(cv.absdiff(first, other), (0, 0, 0), (12, 12, 12))
        good[eligible & (seen != 0) & (agrees != 0)] = 255
        cv.copyTo(other, (eligible & (seen == 0)).astype(np.uint8), first)
        seen[eligible] = 255
    return first, good, seen


def _rows(image, visible, index):
    """Median colours along projected screen rows, robust to text and icons."""
    valid = visible[:, ::4]
    yy = index[:, ::4][valid]
    if len(yy) < 20:
        return None
    count = np.bincount(yy)
    keep = np.flatnonzero(count >= max(5, 0.13 * count.max()))
    if not len(keep):
        return None
    # Within each projected row, sort by luma and pick a median sample.
    samples = image[:, ::4][valid]
    lum = samples.astype(np.int32).sum(1) // 3
    order = np.argsort(yy * 256 + lum, kind="stable")
    mid = count.cumsum() - 1 - count // 2
    colors = samples[order[mid[keep]]]
    # Visible white highlights on a dark display must not become long
    # horizontal trails. Snap only if both flat tones have substantial support.
    dark = samples[lum < 48]
    light = samples[lum > 222]
    if min(len(dark), len(light)) > len(samples) * 0.06:
        high = np.bincount(yy, weights=lum > 199)[keep] > count[keep] * 0.55
        # Suppress isolated strokes of the logo on a uniform dark band.
        high = (
            cv.morphologyEx(
                high.astype(np.uint8)[:, None], cv.MORPH_OPEN, np.ones((19, 1), np.uint8)
            ).ravel()
            > 0
        )
        colors[~high] = np.median(dark, axis=0)
        colors[high] = np.median(light, axis=0)
    positions = np.arange(index.max() + 1)
    table = np.column_stack([np.interp(positions, keep, c) for c in colors.T]).astype(np.uint8)
    return cv.medianBlur(table[:, None, :], 5)[:, 0, :][index]


def _panel(image, visible):
    """Continue the two rails and robust scanlines behind an occluding hand."""
    phone = visible["phone"]
    guides = reel_regions._rails(*cv.split(image.astype(np.int16)))
    if guides is None or guides[1] is None:
        return None
    left, right, a, radius, trim = guides
    h, w = phone.shape
    x = np.arange(w)[None, :]
    inside = (x >= left[:, None]) & (x <= right[:, None])
    if np.count_nonzero((phone != 0) & ~inside) > 0.01 * cv.countNonZero(phone):
        return None
    span = np.minimum(x - left[:, None], right[:, None] - x)
    border = inside & (span < 2 * radius)
    rails = image[border & trim]
    if len(rails) < 32:
        return None
    holes = inside & (phone == 0)
    # Along the perpendicular to x = a*y+c, y+a*x stays constant.
    offset = np.rint(a * np.arange(w)).astype(np.int32)
    idx = np.arange(h)[:, None] + (offset - offset.min())[None, :]
    paint = _rows(image, (phone > 0) & (span > 2 * radius + 5), idx)
    if paint is None:
        return None
    paint[border] = np.median(rails[::3], axis=0)
    if "fingers" in visible:
        # The black band from the finger tip to the left rail belongs to
        # the grip. Continue only adjacent dark runs, never across the rail.
        fingers = visible["fingers"]
        length = round(6 * radius)
        contact = cv.dilate(fingers, np.ones((1, length), np.uint8), anchor=(length - 1, 0))
        joined = (
            (contact != 0)
            & (x < left[:, None])
            & (x > left[:, None] - length)
            & (image.max(2) < 70)
        )
        fingers[joined] = 255
    if "hand" in visible:
        # Capture a contact shadow only when attached to the thumb on a
        # light screen. No such assumption is made about dark content.
        hand = visible["hand"]
        dark = cv.inRange(image, (0, 0, 0), (58, 58, 58))
        light = cv.inRange(paint, (190, 190, 190), (255, 255, 255))
        depth = max(4, round(4 * radius))
        near = cv.dilate(hand, np.ones((depth, 5), np.uint8), anchor=(2, depth - 1))
        shadow = (near & dark & light & phone) > 0
        shadow = cv.dilate(shadow.astype(np.uint8), None, iterations=2).astype(bool) & inside
        hand[shadow] = 255
        holes |= shadow
    visible["phone"] = inside.astype(np.uint8) * 255
    return paint, holes.astype(np.uint8) * 255


def complete(image: np.ndarray, regions: list, neighbors: list) -> tuple:
    role, name, mask = regions[0]
    if role in ("sky", "runner"):
        import reel_clean

        donors = [(t, f, items[role]) for t, f, items in neighbors if role in items]
        area, plate, seen = reel_clean.complete(image, role, mask, donors)
        return plate, [(role, name, area, None)], _counts(cv.countNonZero(area), seen)
    visible = {k: m.copy() for k, _, m in regions}
    backing = None
    if "fingers" in visible or "hand" in visible:
        for key in ("fingers", "hand"):
            if key in visible:
                m = cv.morphologyEx(visible[key], cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
                visible[key] = cv.dilate(m, None, iterations=2)
                if "phone" in visible:
                    visible["phone"][visible[key] != 0] = 0
        if "phone" in visible:
            backing = _panel(image, visible)
    cover = np.maximum.reduce(list(visible.values()))
    samples, observed, proposed = _stationary(image, cover, neighbors)
    missing = cover & ~observed
    merged = image.copy()
    cv.copyTo(samples, observed, merged)
    plate = _spatial(merged, missing)
    if "phone" in visible:
        # A never-revealed center is only a matte. Prevent broad red/white
        # smears when the exposed surround actually contains a dark field.
        exposed = image[::6, ::6][cover[::6, ::6] == 0]
        dark = exposed[(exposed.max(1) < 62) & (np.ptp(exposed, axis=1) < 26)]
        if len(dark) > max(50, len(exposed) * 0.17):
            phone = visible["phone"]
            uncertain = cv.erode(phone, None, iterations=3)
            # Sample only the local field under the outer wrist. Avoid
            # averaging together the bright screen and the outside plate.
            right = exposed[(exposed.max(1) < 38)]
            if len(right) > 40:
                plate[(missing != 0) & (phone == 0)] = np.median(right, axis=0)
            plate[(uncertain != 0) & (missing != 0)] = np.median(dark, axis=0)
    if "phone" in visible or "fingers" in visible:
        cv.copyTo(samples, proposed, plate)
    else:
        cv.copyTo(samples, observed, plate)
    surfaces = [
        (k, label, visible[k], backing if k == "phone" else None) for k, label, _ in regions
    ]
    area = cv.countNonZero(cover)
    if backing:
        area += cv.countNonZero(backing[1])
    return plate, surfaces, _counts(area, observed)

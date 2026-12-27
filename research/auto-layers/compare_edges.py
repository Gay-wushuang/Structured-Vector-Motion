"""Compare two local CLI previews at native resolution. Diagnostic proxies only."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2 as cv
import numpy as np

TOLERANCE = 1.5


def _load(folder: Path):
    import pymupdf

    hashes = json.loads((folder / "report.json").read_bytes())["hashes"]

    def checked(name):
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[name]:
            raise ValueError(f"SHA-256 mismatch: {name}")
        return data

    evidence = json.loads(checked("evidence.json"))
    source = evidence["source"]
    index = evidence["reference"]
    w, h = source["width"], source["height"]
    if not (0 < w <= 1280 and 0 < h <= 1280 and w * h <= 1280 * 720 and index >= 0):
        raise ValueError("Invalid working size or reference index")
    tb = Fraction(source["time_base"])
    timestamp = source["ptsTicks"][index] * tb
    if (
        not re.fullmatch("[a-f0-9]{64}", source["sha256"])
        or tb <= 0
        or not math.isclose(float(timestamp), source["pts"][index], abs_tol=1e-9, rel_tol=0)
    ):
        raise ValueError("Invalid source digest or PTS")
    identity = dict(
        sha256=source["sha256"],
        referenceSHA256=hashes["reference.png"],
        seconds=float(timestamp),
        timestamp=str(timestamp),
        width=w,
        height=h,
    )
    data = checked("reference.png")
    frame = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR)
    if frame is None or frame.shape[:2] != (h, w):
        raise ValueError("Reference dimensions mismatch")
    svg = checked("preview.svg")
    root = ET.fromstring(svg)
    if (
        float(root.get("width")) != w
        or float(root.get("height")) != h
        or list(map(float, root.get("viewBox", "").split())) != [0, 0, w, h]
    ):
        raise ValueError("Preview dimensions mismatch")
    # Only the self-contained path vocabulary emitted by this CLI.
    if any(node.tag.rsplit("}", 1)[-1] not in {"svg", "g", "path", "rect"} for node in root.iter()):
        raise ValueError("Expected a self-contained layer preview")
    with pymupdf.open(stream=svg, filetype="svg") as pdf:
        pixels = pdf[0].get_pixmap(alpha=False, colorspace=pymupdf.csRGB)
        if (pixels.width, pixels.height) != (w, h):
            raise ValueError("Native rendering size mismatch")
        rgb = np.frombuffer(pixels.samples, np.uint8).reshape(h, w, 3)
    return identity, cv.cvtColor(frame, cv.COLOR_BGR2GRAY), cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)


def _edges(gray, roi):
    # Filter before cropping to avoid introducing artificial edges at the ROI border.
    x, y, w, h = roi
    blur = cv.GaussianBlur(gray, (3, 3), 0.65)
    crop = np.s_[y : y + h, x : x + w]
    edge = cv.Canny(blur, 50, 100, L2gradient=True)[crop] != 0
    dx = cv.Sobel(blur, cv.CV_32F, 1, 0)[crop]
    dy = cv.Sobel(blur, cv.CV_32F, 0, 1)[crop]
    mag = np.maximum(cv.magnitude(dx, dy), 1)
    u, v = dx / mag, dy / mag

    # Local tangent dispersion, modulo 180 degrees. Undefined for sparse support.
    def window(a):
        return cv.boxFilter(
            a.astype(np.float32), -1, (7, 7), normalize=False, borderType=cv.BORDER_CONSTANT
        )

    count = window(edge)
    coherence = cv.magnitude(window(edge * (u * u - v * v)), window(edge * 2 * u * v))
    rough = np.where(count >= 5, np.clip(1 - coherence / np.maximum(count, 1), 0, 1), np.nan)
    return edge, u, v, mag, rough


def _pairs(edge, u, v, y, x):
    # A thin stroke has opposed gradients a few pixels apart along its normal.
    ids = np.full(edge.shape, -1, np.int32)
    ids[y, x] = np.arange(len(y))
    other = np.full(len(y), -1, np.int32)
    for d in (2, -2, 3, -3, 4, -4):
        yy = y + np.rint(d * v[y, x]).astype(int)
        xx = x + np.rint(d * u[y, x]).astype(int)
        k = np.where(
            (other < 0) & (yy >= 0) & (xx >= 0) & (yy < edge.shape[0]) & (xx < edge.shape[1])
        )[0]
        opp = u[y[k], x[k]] * u[yy[k], xx[k]] + v[y[k], x[k]] * v[yy[k], xx[k]]
        k = k[opp < -0.85]
        other[k] = ids[yy[k], xx[k]]
    pairs = np.stack([np.where(other >= 0)[0], other[other >= 0]], axis=1)
    return np.unique(np.sort(pairs, axis=1), axis=0).T


def _match(ref, pred, y, x):
    # One strong, similarly directed gradient per endpoint. Opposite flanks
    # cannot both match a single high-contrast step.
    edge, u, v, mag, _ = pred
    iy, ix = y.copy(), x.copy()
    ok = np.zeros(len(y), bool)
    for dy, dx in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, 1), (1, -1), (-1, 1)):
        yy, xx = y + dy, x + dx
        k = np.where(~ok & (yy >= 0) & (xx >= 0) & (yy < edge.shape[0]) & (xx < edge.shape[1]))[0]
        src = (y[k], x[k])
        dst = (yy[k], xx[k])
        dot = ref[1][src] * u[dst] + ref[2][src] * v[dst]
        k = k[edge[dst] & (dot > 0.85) & (mag[dst] >= 0.65 * ref[3][src])]
        ok[k] = True
        iy[k], ix[k] = yy[k], xx[k]
    return ok, iy, ix


def _mean(arr):
    return float(np.mean(arr, dtype=np.float64)) if len(arr) else None


def _dist(a, b):
    if not b.any():
        return np.full(int(a.sum()), np.inf)
    return cv.distanceTransform((~b).astype(np.uint8), cv.DIST_L2, cv.DIST_MASK_PRECISE)[a]


def _score(ref, pred, y, x, p, q):
    forward = _dist(ref[0], pred[0])
    reverse = _dist(pred[0], ref[0])
    recall = _mean(forward <= TOLERANCE)
    precision = _mean(reverse <= TOLERANCE)
    f1 = None
    if len(forward) + len(reverse):
        f1 = 2 * (precision or 0) * (recall or 0) / ((precision or 0) + (recall or 0) or 1)
    distance = None
    if len(forward) and len(reverse):
        distance = (_mean(forward) + _mean(reverse)) / 2
    matched, iy, ix = _match(ref, pred, y, x)
    widths = np.hypot(y[p] - y[q], x[p] - x[q])
    fitted = np.hypot(iy[p] - iy[q], ix[p] - ix[q])
    retained = matched[p] & matched[q] & (np.abs(widths - fitted) <= 1)
    straight = ref[4][y, x] <= 0.03
    support = matched & np.isfinite(pred[4][iy, ix])
    use = straight & support
    return dict(
        edgePixels=len(reverse),
        precision=precision,
        recall=recall,
        f1=f1,
        symmetricMeanDistancePx=distance,
        strongEdgeRecall=_mean(matched),
        thinPairsKept=int(retained.sum()),
        thinPairRecall=_mean(retained),
        straightCoverage=_mean(support[straight]),
        straightDispersion=_mean(pred[4][iy[use], ix[use]]),
    )


def compare(before: Path, after: Path, roi=None) -> dict:
    identity, reference, old = _load(before)
    other, _, new = _load(after)
    if identity != other:
        raise ValueError("Different source SHA, reference PNG, timestamp or dimensions")
    h, w = reference.shape
    x, y, rw, rh = roi or (0, 0, w, h)
    if min(x, y) < 0 or min(rw, rh) <= 0 or x + rw > w or y + rh > h:
        raise ValueError("ROI exceeds the reference image")
    box = [x, y, rw, rh]
    ref = _edges(reference, box)
    yy, xx = np.where(ref[0])
    p, q = _pairs(*ref[:3], yy, xx)
    a, b = (_score(ref, _edges(frame, box), yy, xx, p, q) for frame in (old, new))
    delta = {k: b[k] - v if v is not None and b[k] is not None else None for k, v in a.items()}
    return dict(
        reference=identity,
        roi=box,
        referenceEdgePixels=len(xx),
        referenceThinPairs=len(p),
        referenceStraightPixels=int((ref[4][yy, xx] <= 0.03).sum()),
        tolerancePx=TOLERANCE,
        before=a,
        after=b,
        afterMinusBefore=delta,
        notes=[
            "Gray reference has no geometric GT. Color-only edges may be missed.",
            "Gaussian sigma 0.65, Canny L2 50/100. Distance is bidirectional nearest edge.",
            "F1 counts nearby edge pixels, with no one-to-one assignment.",
            "Strong matches require gradient cosine >0.85 and >=65% source magnitude.",
            "Thin pairs are opposed edges ~2-4 px apart. Both must match, width +/-1 px.",
            "7x7 tangent dispersion on matched edges with reference dispersion <=0.03. Check "
            "coverage, thin retention and F1 before interpreting smoothing. Null = undefined.",
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    args = parser.parse_args()
    try:
        result = compare(args.before, args.after, args.roi)
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        ImportError,
        ET.ParseError,
    ) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

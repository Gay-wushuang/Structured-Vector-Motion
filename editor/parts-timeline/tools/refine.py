"""Refine polygon masks against a rendered, unedited base. Disjoint ids stay editable.
Usage: python refine.py <source frames> <png dir> <destination frames> [frame ...]
"""

import json
import sys
from pathlib import Path

import cv2 as cv
import numpy as np

cv.setNumThreads(1)


def leaves(node):
    if node[0] == "path":
        yield node
    for child in node[4]:
        yield from leaves(child)


def region(node):
    return [
        np.fromstring(p[1:].replace("L", " "), sep=" ", dtype=np.float32)
        .round()
        .astype("int32")
        .reshape(-1, 2)
        for p in node[3]["d"].split("Z")
        if p
    ]


def fillholes(m, limit):
    n, labels, t, c = cv.connectedComponentsWithStats(1 - m, connectivity=8)
    keep = (
        (t[:, 4] <= limit)
        & (t[:, 0] > 0)
        & (t[:, 1] > 0)
        & (t[:, 0] + t[:, 2] < m.shape[1])
        & (t[:, 1] + t[:, 3] < m.shape[0])
    )
    keep[0] = False
    return m | keep[labels].astype("uint8")


def vector(m, x, y, epsilon):
    out = []
    for c in cv.findContours(m, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)[0]:
        if cv.contourArea(c) < 4:
            continue
        p = cv.approxPolyDP(c, epsilon, True).reshape(-1, 2) + [x, y]
        if len(p) >= 3:
            out.append("M" + "L".join(f"{v[0]:d}.5 {v[1]:d}.5" for v in p) + "Z")
    return "".join(out)


def refine(node, img):
    key = node[1]
    paths = region(node)
    arm = key in ("forearm", "armFront")
    laces = key.startswith("lace") or key in ("nearLaces", "backLaces")
    margin = 60 if arm else 8
    x, y, w, h = cv.boundingRect(np.concatenate(paths))
    endx, endy = x + w + margin, y + h + margin
    x, y = max(0, x - margin), max(0, y - margin)
    patch = img[y:endy, x:endx]
    m = cv.fillPoly(np.zeros(patch.shape[:2], "uint8"), [p - [x, y] for p in paths], 1)
    area = m.sum()
    if area < 10:
        return
    b, g, r = cv.split(patch.astype("int16"))
    if arm:
        # Extend into highlights of the arm, stopping at the deep crimson clothes.
        like = (r > 152) & (g < 122) & (b < 107) & (b <= g + 6) & (r - g > 81)
        n, labels, t, c = cv.connectedComponentsWithStats(like.astype("uint8"))
        overlap = np.bincount(labels[m > 0], minlength=n)
        accept = overlap > np.maximum(15, t[:, 4] * 0.18)
        accept[0] = False
        # The old geometric crop can miss an entire disconnected lit run.
        near = cv.dilate(m, cv.getStructuringElement(cv.MORPH_ELLIPSE, (69, 69))) > 0
        grow = accept[labels] & near
        m |= grow.astype("uint8")
        # A narrow shoulder highlight has higher R and G than the main fill.
        m |= (
            (r - g > 78)
            & (r > 176)
            & (g < 127)
            & (b < 112)
            & (b <= g + 8)
            & (cv.dilate(m, np.ones((17, 17), "uint8")) > 0)
        ).astype("uint8")
        halo = (r > 166) & (r - g > 60) & (g < 172) & (b < 132) & (g - b < 66) & (b < g + 7)
        m |= halo.astype("uint8") & cv.dilate(m, np.ones((7, 7), "uint8"))
    else:
        rr, gg, bb = bytes.fromhex(node[3]["fill"][1:])
        d = abs(r - rr) + abs(g - gg) + abs(b - bb)
        like = d < 68
        if laces:
            like = (r - g > 62) & (r - b > 43) & (g < 115) & (r > 96)
        if key in ("upper", "nearUpper", "backUpper"):
            like &= (r - g > 12) & (b < 221)
        if key in ("bangs", "tips", "locks", "crown", "whiteCrown", "whiteFringe"):
            like &= False
        k = 5 if laces else 3
        m |= like.astype("uint8") & cv.dilate(m, np.ones((k, k), "uint8"))
    k = 5 if arm else 3
    m = cv.morphologyEx(m, cv.MORPH_CLOSE, cv.getStructuringElement(cv.MORPH_ELLIPSE, (k, k)))
    m = fillholes(m, min(96 if arm else 54, max(6, int(area * 0.005))))
    if area > 2600 and not laces:
        # Smooth stair steps after the interior has been closed.
        m = (cv.GaussianBlur(m.astype("float32"), (5, 5), 1.1) > 0.47).astype("uint8")
    path = vector(m, x, y, 0.90 if not laces else 0.60)
    if path and m.sum() < area * (1.6 if laces else 1.35):
        node[3]["d"] = path


def split_lit_subject(parts, img):
    # One connected arm can split at a specular streak. Recover both sides,
    # keep the streak itself and exclude the darker trousers from the matte.
    nodes = {node[1]: node for root in parts for node in leaves(root)}
    if not {"shirt", "cup", "forearm", "armFront"}.issubset(nodes):
        return
    b, g, r = cv.split(img.astype("int16"))
    y, x = np.ogrid[: r.shape[0], : r.shape[1]]
    u = x / r.shape[1]
    v = y / r.shape[0]
    cloth = (r - g >= 45) & (r - g <= 83) & (g - b > 6) & (g - b < 44) & (r < 244) & (g > 94)
    skin = (r > 155) & (r - g > 82) & (g < 143) & (g - b > -4) & (g - b < 48)
    limb = u > 0.746
    for key, like, amin in [
        ("shirt", cloth & (u > 0.539), 240),
        ("forearm", skin & ~limb, 420),
        ("cup", cloth & (u < 0.539) & (v > 0.30), 240),
        ("armFront", skin & limb, 500),
    ]:
        n, labels, t, _ = cv.connectedComponentsWithStats(like.astype("uint8"))
        keep = t[:, 4] > amin
        keep[0] = False
        mask = keep[labels].astype("uint8")
        if not mask.any():
            continue
        # Grow by up to two pixels into antialiased shades of the same material.
        band = (r > 157) & (r - g > 64) & (g < 142) & (g - b > -2) & (g - b < 35)
        mask |= band.astype("uint8") & cv.dilate(mask, np.ones((5, 5), "uint8"))
        mask = cv.morphologyEx(
            mask, cv.MORPH_CLOSE, cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))
        )
        mask = fillholes(mask, 100)
        mask = (cv.GaussianBlur(mask.astype("float32"), (5, 5), 1.2) > 0.475).astype("uint8")
        path = vector(mask, 0, 0, 0.95)
        if path:
            nodes[key][3]["d"] = path


def main():
    source, png, out = map(Path, sys.argv[1:4])
    out.mkdir(exist_ok=True)
    files = [source / (str(i) + ".js") for i in sys.argv[4:]] or sorted(
        source.glob("*.js"), key=lambda f: int(f.stem)
    )
    n = 0
    for file in files:
        d = json.loads(file.read_text("utf8")[12:-1])
        if not d.get("parts"):
            continue
        im = cv.imread(str(png / (file.stem + ".png")))
        if im is None:
            raise ValueError(file)
        for root in d["parts"]:
            for node in leaves(root):
                refine(node, im)
        split_lit_subject(d["parts"], im)
        (out / file.name).write_text(
            "acceptFrame(" + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + ")",
            encoding="utf8",
        )
        n += 1
    print("Refined", n)


if __name__ == "__main__":
    main()

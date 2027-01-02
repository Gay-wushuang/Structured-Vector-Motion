"""Scene annotations for this reel. Run on an unpacked 12.7b copy, with original mp4."""

import json
import sys
from collections import Counter
from pathlib import Path

import cv2 as cv
import numpy as np

cv.setNumThreads(1)
Y, X = np.ogrid[0:720, 0:1280]
Y = Y / 4
X = X / 4


def rect(a, b, c, d):
    return (X >= a) & (Y >= b) & (X < c) & (Y < d)


def poly(points):
    return (
        cv.fillPoly(
            np.zeros((720, 1280), np.uint8), [np.round(np.array(points) * 4).astype("int32")], 1
        )
        > 0
    )


def cc(m, n=1, minarea=25):
    k, labels, T, _ = cv.connectedComponentsWithStats(m.astype("uint8"))
    keep = np.zeros(k, bool)
    for j in np.argsort(-T[1:, 4])[:n] + 1:
        if T[j, 4] >= minarea:
            keep[j] = True
    return keep[labels]


def grow(m, d=3):
    return cv.dilate(m.astype("uint8"), np.ones((d, d), "uint8")) > 0


def smooth(m, d=3):
    return cv.morphologyEx(m.astype("uint8"), cv.MORPH_CLOSE, np.ones((d, d), "uint8")) > 0


def contour(m, x, y):
    p = []
    for c in cv.findContours(m.astype("uint8"), cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)[0]:
        if abs(cv.contourArea(c)) < 8:
            continue
        a = cv.approxPolyDP(c, 0.9, True).reshape(-1, 2) + [x, y]
        if len(a) >= 3:
            p.append("M" + "L".join(f"{v[0]:d} {v[1]:d}" for v in a) + "Z")
    return "".join(p)


def group(key, name, *kids):
    kids = [x for x in kids if x]
    if kids:
        return ["g", key, name, {"data-region": "group"}, kids]


def part(key, name, m, matte="#fce290"):
    if not m.any():
        return
    a, b, w, h = cv.boundingRect(m.astype("uint8"))
    m = m[b : b + h, a : a + w]
    d = contour(m, a, b)
    if not d:
        return
    count[key] += 1
    colors = rgb[b : b + h, a : a + w][m]
    med = np.median(colors, axis=0).astype(int)
    fill = f"#{med[0]:02x}{med[1]:02x}{med[2]:02x}"
    return [
        "path",
        key,
        name,
        {
            "data-region": "visible",
            "data-matte": matte,
            "fill": fill,
            "fill-rule": "evenodd",
            "d": d,
        },
        [],
    ]


def shoe():
    red = (r > 108) & (g < 76) & (r - b > 62) & (r - g > 68)
    cloth = (r > 145) & (b > 94) & (g > 92) & (g - b < 50) & (r - b > 4) & (r - g > 14) & (g < 223)
    if i <= 56:
        sole = cc(red & (Y > 113), 1)
        laces = cc(red & ~grow(sole, 5) & rect(86, 82, 169, 132), 5, 40)
        upper = cc(smooth(cloth & rect(37, 74, 222, 155), 7)) & ~grow(laces) & ~sole
        leg = cc(red & (Y < 76))
        sock = cc(cloth & rect(122, 48, 192, 79)) & ~leg
        k, labels, T, _ = cv.connectedComponentsWithStats(laces.astype("uint8"))
        order = sorted(range(1, k), key=lambda j: T[j, 0])
        lacegroup = (
            group(
                "laces",
                "鞋带",
                *[
                    part(
                        "lace" + str(j + 1),
                        "第 " + str(j + 1) + " 条",
                        grow(labels == idx),
                        "#e6babc",
                    )
                    for j, idx in enumerate(order)
                ],
            )
            if len(order) == 5
            else part("laces", "鞋带", grow(laces), "#e6babc")
        )
        return [
            group(
                "shoe", "鞋子", part("upper", "鞋面", upper), part("sole", "鞋底", sole), lacegroup
            ),
            group("leg", "腿部", part("shin", "小腿", leg), part("sock", "袜口", sock)),
        ]
    # Split two shoes, including the contact between the close laces and the far sole.
    k, labels, T, _ = cv.connectedComponentsWithStats(red.astype("uint8"))
    front = np.zeros_like(red)
    far = front.copy()
    sole = front.copy()
    rear = front.copy()
    for j in range(1, k):
        x, y, w, h, area = T[j] / np.array([4, 4, 4, 4, 1])
        if area < 9 or y < 83:
            continue
        if x > 270 and y > 155:
            sole |= labels == j
        elif i < 59 and x > 230 and y > 130:
            front |= labels == j
        elif w > 42 and y < 130 and x < 144:
            tip = np.interp(
                i, [57, 65, 72, 76, 80, 89, 116, 163], [209, 201, 197, 193, 189, 180, 178, 178]
            )
            join = (i >= 68) & (X >= tip - 3) & (Y > y + 7 + (tip - X) * 0.14)
            rear |= (labels == j) & ~join
            front |= (labels == j) & join
        elif w >= 43 and y > 138:
            sole |= labels == j
        elif x < 166 and w <= 7 and y < 122:
            far |= labels == j
        elif (
            x > 142
            and y > 97
            and (x > 210 or y < 162 or (i <= 67 and x > 144))
            and w <= 52
            and (y < 148 or i < 77)
        ):
            front |= labels == j
    top = np.interp(i, [57, 62, 67, 73, 81, 90, 116, 163], [88, 48, 38, 28, 57, 82, 86, 86])
    side = np.interp(
        i, [57, 62, 67, 73, 81, 90, 116, 163], [249, 232, 219, 205, 196, 187, 185, 185]
    )
    m = smooth(cloth & (Y > top) & ((X > side - 3) | (Y > 122 + (side - X) * 0.56)), 6)
    hi = cc(m) & ~grow(front) & ~sole
    back = (
        cc(
            smooth(
                cloth
                & (Y > np.interp(i, [57, 75, 91, 163], [76, 81, 104, 103]))
                & (Y < 136)
                & (X < side - 2)
                & ~hi,
                5,
            )
        )
        & ~far
        & ~rear
    )
    return [
        group(
            "farShoe",
            "后景鞋子",
            part("backUpper", "鞋面与袜口", back),
            part("backSole", "鞋底", rear),
            part("backLaces", "鞋带", far, "#dfb3ac"),
        ),
        group(
            "nearShoe",
            "前景鞋子",
            part("nearUpper", "鞋面与袜口", hi),
            part("nearSole", "鞋底", sole),
            part("nearLaces", "鞋带", grow(front), "#f2c2ae"),
        ),
    ]


def hair():
    brown = (abs(r - 181) < 24) & (abs(g - 117) < 20) & (abs(b - 100) < 22)
    dark = (r < 75) & (g < 68) & (b < 66)
    k, labels, T, C = cv.connectedComponentsWithStats(dark.astype("uint8"))
    # eye anchor, distinct from the mouth lower in the face
    eyes = [
        j
        for j, (x, y, w, h, a) in enumerate(T)
        if 124 * 4 <= x <= 155 * 4 and 7 * 4 < w < 17 * 4 and 7 * 4 < h < 16 * 4 and a > 600
    ]
    if not eyes:
        return []
    j = min(eyes, key=lambda j: T[j, 1])
    ex, ey = C[j] / 4
    if ey > 105:
        return []
    xx = X - ex
    yy = Y - ey
    main = cc(smooth(brown & (xx < 117) & (yy < 65) & (yy < 64 - 0.64 * (xx - 31)) & (xx > -51), 5))
    light = cc(
        (b > 218) & (g > 218) & (r > 225) & (xx < 11) & (xx > -78) & (yy < 26) & (abs(b - g) < 15)
    )
    fringe = main & (xx < 10) & (yy > -33 + 0.45 * xx)
    ends = main & ~fringe & (yy > 14 - 0.36 * (xx - 33))
    tip = cc(ends & (yy > 38 - 0.21 * (xx - 33)))
    # The diagonal edge of the shirt briefly touches the hair at the tip.
    for y in np.flatnonzero(tip.any(axis=1)):
        xs = np.flatnonzero(tip[y])
        gaps = np.flatnonzero(np.diff(xs) > 5)
        if len(gaps):
            tip[y, xs[gaps[0] + 1] :] = False
    tip = cc(tip)
    main = main & ~(ends & (yy > 38 - 0.21 * (xx - 33)) & ~tip)
    ends = ends & main
    behind = cc(
        dark
        & (xx < 37)
        & (xx > -50)
        & (yy > 1)
        & (yy < 82)
        & ~rect(ex - 5, ey + 18, ex + 23, ey + 45),
        3,
        550,
    )
    mouth = cc(dark & rect(ex - 3, ey + 21, ex + 19, ey + 41))
    eyes = cc(dark & rect(ex - 11, ey - 11, ex + 9, ey + 9))
    skin = cc(
        (r > 128)
        & (r < 224)
        & (g < 90)
        & (b < 90)
        & rect(ex - 34, ey - 22, ex + 39, ey + 56)
        & ~mouth
        & ~eyes
        & ~behind,
        2,
        100,
    )
    shirt = cc(smooth(brown & ~grow(main) & (xx > 24) & (yy > 0), 4))
    return [
        part("tee", "上衣", shirt),
        group(
            "head",
            "人物面部",
            part("skin", "脸颊", skin),
            part("eye", "眼睛", eyes, "#b13128"),
            part("mouth", "嘴巴", mouth, "#b13128"),
        ),
        group(
            "hair",
            "头发",
            part("crown", "主体", main & ~fringe & ~ends),
            part("rim", "边缘高光", light),
            part("bangs", "刘海", fringe, "#b23129"),
            part("nape", "后发", behind),
            group("ends", "发尾", part("locks", "侧发", ends & ~tip), part("tips", "发梢", tip)),
        ),
    ]


def can():
    brown = (abs(r - 181) < 31) & (abs(g - 117) < 31) & (abs(b - 100) < 32)
    can = cc(smooth(brown & (X < 174) & (Y > 55), 5))
    fingers = cc((r > 84) & (r < 170) & (g < 52) & (b < 74) & rect(90, 55, 141, 160))
    cloth = cc(smooth(brown & (X > 168) & (Y < 115), 5))
    arm = (
        (r > 155)
        & (r < 224)
        & (g < 84)
        & (b < 76)
        & (b < g + 6)
        & ((Y < 195 - 0.25 * X) | (X > 245))
    )
    return [
        part("shirt", "上衣", cloth),
        group(
            "carry",
            "持握动作",
            part("forearm", "手臂", cc(arm & rect(95, 40, 245, 180), 2)),
            part("cup", "饮料罐身", can),
            part("grip", "手指", fingers, "#b77665"),
        ),
        part("armFront", "前景手臂", cc(arm & (X > 249))),
    ]


def drink():
    white = (r > 225) & (g > 218) & (b > 214)
    blue = (b > 48) & (r < 54) & (g < 51)
    orange = (r > 200) & (g < 138) & (b < 103) & (g > 64)
    hair = white & poly(
        [
            (100, 0),
            (253, 0),
            (253, 50),
            (232, 60),
            (217, 37),
            (185, 18),
            (177, 60),
            (129, 47),
            (105, 29),
        ]
    )
    bangs = hair & (X > 174) & (X < 225) & (Y < 39) & (Y > 10)
    bottle = cc(
        white
        & poly([(188, 32), (205, 32), (249, 63), (240, 104), (212, 105), (196, 76), (179, 57)])
    )
    face = cc(orange & rect(166, 10, 227, 82))
    return [
        group(
            "mobile",
            "手机",
            part("case", "手机背壳", cc(blue & rect(27, 45, 190, 131))),
            part("caseEnd", "背壳下沿", cc(blue & rect(46, 145, 171, 170))),
        ),
        part("hold", "握手机的手", cc((r > 153) & (g < 46) & (b > 29) & rect(0, 84, 199, 180))),
        group(
            "portrait",
            "面部",
            part("ear", "耳朵", cc(orange & rect(142, 7, 170, 55))),
            part("cheek", "脸颊与鼻尖", face),
            part("eyes", "眼睛", cc(blue & rect(171, 15, 220, 51), 2)),
        ),
        group(
            "whiteHair",
            "头发",
            part("whiteCrown", "主体", hair & ~bangs),
            part("whiteFringe", "刘海", bangs),
        ),
        part("bottle", "饮料容器", bottle),
        part("drinkArm", "手臂", cc(orange & (Y > 85))),
    ]


if __name__ == "__main__":
    root = Path(sys.argv[2] if len(sys.argv) > 2 else "kit/frames")
    v = cv.VideoCapture(sys.argv[1] if len(sys.argv) > 1 else "raw.mp4")
    count = Counter()
    for i in range(1060):
        fun = (
            shoe
            if 16 <= i <= 163
            else hair
            if 164 <= i < 285
            else can
            if 305 <= i <= 390
            else drink
            if 980 <= i <= 1059
            else None
        )
        if not fun or (len(sys.argv) > 3 and not 164 <= i <= 284):
            v.grab()
            continue
        ok, frame = v.read()
        assert ok
        rgb = frame[:, :, ::-1]
        b, g, r = cv.split(frame.astype(np.int16))
        p = root / (str(i) + ".js")
        d = json.loads(p.read_text("utf8")[12:-1])
        d["parts"] = [n for n in fun() if n]
        p.write_text(
            "acceptFrame(" + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + ")",
            encoding="utf8",
        )
    print(count)

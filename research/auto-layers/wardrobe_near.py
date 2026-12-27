"""Visible cloth mattes in the runner's close shots, in the 1280 x 720 working canvas.

All frame numbers here are zero based. The hair, bottle and shirt share a
palette. The shot guides separate them before connected-component selection.
"""

from __future__ import annotations

import cv2 as cv
import numpy as np


def _pieces(mask: np.ndarray, min_area: int) -> np.ndarray:
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    keep = stats[:, cv.CC_STAT_AREA] >= min_area
    keep[0] = False
    return keep[labels].astype(np.uint8) * 255


def _start(frame: np.ndarray) -> np.ndarray:
    # The bottom of the black fringe follows the fast initial zoom. Separate
    # its identical pink fill from the sleeve across the small exposed neck.
    crop = frame[:230, 600:990]
    dark = cv.inRange(crop[:139, :61], (0, 0, 0), (75, 75, 75))
    chin = cv.boundingRect(dark)
    y0 = chin[1] + chin[3]
    y, x = np.ogrid[:230, 600:990]
    b, g, r = cv.split(crop.astype(np.int16))
    fabric = (
        (b >= 101)
        & (g >= 103)
        & (r >= 149)
        & (r < 230)
        & (r - g < 94)
        & (r - g > 13)
        & (g - b < 25)
        & (x >= 626)
        & ((y0 == 0) | (y >= y0 - 0.43 * (x - 655)))
        & (y < y0 + 104)
    )
    # Discard the waistband and the water bottle below the wrist.
    opened = cv.morphologyEx(
        fabric.astype(np.uint8) * 255, cv.MORPH_OPEN, np.ones((3, 3), np.uint8)
    )
    n, labels, stats, _ = cv.connectedComponentsWithStats(opened)
    result = np.zeros(frame.shape[:2], np.uint8)
    for k in range(1, n):
        left, top, _, _, area = stats[k]
        if area >= 80 and left < 304 and top < y0 + 49:
            result[:230, 600:990][labels == k] = 255
    return result


# Tip of the bob at the neck. A diagonal through the gap follows the pan.
# Sparse keys avoid relying on the varying brightness of the passing light.
_TIP = (
    (164, 672, 578),
    (178, 714, 495),
    (188, 670, 514),
    (195, 679, 530),
    (201, 689, 538),
    (207, 696, 544),
    (215, 690, 545),
    (224, 696, 539),
    (236, 717, 533),
    (245, 724, 529),
    (252, 725, 519),
    (260, 717, 500),
    (266, 715, 477),
    (270, 718, 462),
    (275, 729, 433),
    (280, 739, 389),
    (285, 737, 345),
    (290, 725, 268),
    (292, 727, 226),
    (296, 745, 133),
    (300, 743, 57),
    (304, 737, -20),
)


def _detail(frame: np.ndarray, index: int) -> np.ndarray:
    crop = frame[:, 652:]
    y, x = np.ogrid[:720, 652:1280]
    b, g, r = cv.split(crop.astype(np.int16))
    # Leave the white rim and the optical streak untouched. The red skin
    # remains more saturated than the fabric even inside the warm glow.
    cloth = (
        (b >= 80)
        & (g >= 91)
        & (r >= 149)
        & (r - g >= 37)
        & (r - g <= 86)
        & (g - b >= 3)
        & (g - b <= 31)
    )
    if index < 305:
        t, xs, ys = np.asarray(_TIP).T
        dx = x - np.interp(index, t, xs)
        line = np.interp(index, t, ys) - 0.59 * dx - 0.63 * np.maximum(dx - 100, 0)
        cloth &= (y >= line) & (x > 669)
    # The hand-held bottle never reaches the right side of this division.
    cloth &= (x >= 701) | (y < 360) | (index < 290)
    matte = cv.morphologyEx(cloth.astype(np.uint8) * 255, cv.MORPH_OPEN, np.ones((3, 3), np.uint8))
    result = np.zeros(frame.shape[:2], np.uint8)
    # Fringe tips above the neckline may cross the diagonal. They never
    # connect to the garment. Keep the small detached collar at the left.
    _, labels, stats, _ = cv.connectedComponentsWithStats(matte)
    left, top, _, height, area = stats.T
    keep = (area >= 460) & (
        (index > 294)
        | (left < 220)
        | ((index >= 271) & (index <= 277) & (top >= 210))
        | (top + height > 350)
        | (area > 9000)
    )
    keep[0] = False
    result[:, 652:] = keep[labels].astype(np.uint8) * 255
    return result


def _return(frame: np.ndarray, index: int) -> np.ndarray:
    # Reviewed reprise after the phone insert. White hair, collar and bottle
    # can form one component. Bound the visible shirt under the jaw and along
    # the bottle's moving near edge, leaving the phone, glove and skin intact.
    t = (980, 1020, 1034, 1040, 1041, 1042, 1043, 1045, 1059)
    x0 = round(np.interp(index, t, (780, 780, 786, 798, 801, 813, 820, 820, 820)))
    x1 = round(np.interp(index, t, (842, 842, 850, 865, 870, 883, 903, 903, 903)))
    guide = np.zeros(frame.shape[:2], np.uint8)
    cv.fillPoly(
        guide,
        [
            np.int32(
                [
                    (385, 237),
                    (553, 189),
                    (627, 218),
                    (690, 235),
                    (734, 298),
                    (x0, 322),
                    (x1, 415),
                    (925, 447),
                    (890, 720),
                    (635, 720),
                    (605, 558),
                    (692, 362),
                    (385, 259),
                ]
            )
        ],
        255,
    )
    white = cv.inRange(frame, (211, 211, 211), (255, 255, 255))
    return _pieces(guide & white, 450)


def mask(frame: np.ndarray, index: int) -> np.ndarray:
    if 79 <= index <= 163:
        return _start(frame)
    if 164 <= index <= 390:
        return _detail(frame, index)
    if 980 <= index <= 1059:
        return _return(frame, index)
    return np.zeros(frame.shape[:2], np.uint8)

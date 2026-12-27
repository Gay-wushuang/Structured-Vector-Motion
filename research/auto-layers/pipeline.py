"""Shot-local candidates only. All geometry comes from the supplied frames."""

from __future__ import annotations

import hashlib
import json

import backdrop
import cv2 as cv
import foreground
import halo
import lettering
import numpy as np
import overscan
import planar_motion
import subject_motion
import vectors
import vortex
import wordmark


def packed(value) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def _segment(frames):
    tiny = np.stack([cv.resize(f, (64, 36), interpolation=cv.INTER_AREA) for f in frames]).astype(
        "int16"
    )
    for i, d in enumerate(np.abs(np.diff(tiny, axis=0)).mean(3), 1):
        if d.mean() > 36 and np.mean(d > 30) > 0.43:
            return frames[:i]
    return frames


def _fill(frame, missing):
    if not missing.any():
        return frame.copy()
    if missing.all():
        raise ValueError("没有可供背景估计的像素。")
    h, w = frame.shape[:2]
    scale = min(1.0, 480 / max(w, h))
    small = (round(w * scale), round(h * scale))
    cover = cv.dilate(missing, np.ones((5, 5), np.uint8))
    mask = cv.resize(cover, small, interpolation=cv.INTER_NEAREST)
    if mask.all():
        raise ValueError("可见底图不足，请换一帧。")
    plate = cv.inpaint(
        cv.resize(frame, small, interpolation=cv.INTER_AREA), mask, 3, cv.INPAINT_TELEA
    )
    out = frame.copy()
    out[missing > 0] = cv.resize(plate, (w, h), interpolation=cv.INTER_CUBIC)[missing > 0]
    return out


def _translation(frames, mask):
    if len(frames) < 3:
        return None
    gray = cv.cvtColor(frames[0], cv.COLOR_BGR2GRAY)
    pts = cv.goodFeaturesToTrack(gray, 140, 0.009, 6, mask=mask)
    if pts is None or len(pts) < 8:
        return None
    vectors = [[0.0, 0.0]]
    counts = []
    for frame in frames[1:]:
        nxt = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        b, status, _ = cv.calcOpticalFlowPyrLK(gray, nxt, pts, None)
        a, back, _ = cv.calcOpticalFlowPyrLK(nxt, gray, b, None)
        ok = (status & back).ravel().astype(bool) & (np.linalg.norm(a - pts, axis=2).ravel() < 0.8)
        shift = (b - pts)[ok, 0, :]
        if len(shift) < 8:
            return None
        delta = np.median(shift, axis=0)
        inliers = np.linalg.norm(shift - delta, axis=1) < 1.65
        if inliers.sum() < max(8, 0.63 * len(pts)):
            return None
        delta = np.median(shift[inliers], axis=0)
        if np.linalg.norm(delta - vectors[-1]) > min(gray.shape) * 0.08:
            return None
        vectors.append([round(float(v), 2) for v in delta])
        counts.append(int(inliers.sum()))
    if np.max(np.linalg.norm(vectors, axis=1)) < 1.0:
        return None
    return dict(type="translate", values=vectors, minInliers=min(counts), tested=len(pts))


def _subject_masks(image, use_model):
    if use_model:
        try:
            probability = foreground.saliency(image)
            masks = foreground.components(probability)
            if masks:
                return masks, "U²-NetP"
        except (ImportError, OSError):
            pass
        else:
            if not masks:
                return [], "U²-NetP"
    return [], "CV"


def _dots(fit, frame, cover):
    gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    high = cv.absdiff(gray, cv.GaussianBlur(gray, (5, 5), 1.2))
    cy, cx = fit["cy"], fit["cx"]
    y, x = np.indices(high.shape, dtype=np.float32)
    r = np.hypot(x - cx, y - cy)
    core = (r < fit["radius"] * 0.85) & (cover == 0)
    if not core.any() or np.percentile(high[core], 85) < 10:
        return []
    # A fixed screen stays attached to the fitted surface rather than each decoded frame.
    rng = np.random.default_rng(1337)
    n = 2300
    dist = fit["radius"] * np.sqrt(rng.uniform(0.02, 0.86, n))
    a = (
        dist * fit["pitch"]
        - fit["phase"]
        + 2 * np.pi * rng.integers(fit["arms"], size=n)
        + rng.uniform(-1.25, 1.25, n)
    ) / fit["arms"]
    groups = [[], [], []]
    for i, (u, v) in enumerate(zip(cx + dist * np.cos(a), cy + dist * np.sin(a), strict=True)):
        px, py = round(u), round(v)
        if 1 <= px < frame.shape[1] - 2 and 1 <= py < frame.shape[0] - 2:
            groups[i % 3].append(f"M{px} {py}L{px + 2} {py}L{px + 1} {py + 2}Z")
    light = int(np.percentile(gray[core], 96))
    return [
        dict(d="".join(g), color=c)
        for g, c in zip(groups, [fit["base"], fit["base"], vectors.color([light] * 3)], strict=True)
        if g
    ]


def analyze(frames: np.ndarray, meta: dict, *, use_model: bool = True) -> dict:
    if (
        frames.dtype != np.uint8
        or frames.ndim != 4
        or frames.shape[3] != 3
        or min(frames.shape[1:3]) < 64
        or not 1 <= len(frames) <= 24
    ):
        raise ValueError("需要 1–24 张同尺寸 BGR 彩色帧。")
    if len(meta["pts"]) != len(frames):
        raise ValueError("时间戳数量不匹配。")
    frames = _segment(frames)
    img = frames[0]
    h, w = img.shape[:2]
    layers = []
    observations = {}
    methods = set()

    def add(name, paths, kind, *, shade=None, motion=None, score=None):
        key = "l" + str(len(layers))
        layers.append(
            dict(id=key, name=name, paths=paths, x=0, y=0, visible=True, opacity=1, shadow=shade)
        )
        observations[key] = dict(kind=kind, motion=motion, score=score)

    selected = []
    covered = np.zeros((h, w), np.uint8)
    total = 0
    letters = wordmark.detect(frames)
    for item in letters or lettering.detect(frames, 0):
        mask = item["mask"]
        if np.sum((covered > 0) & (mask > 0)) > 0.12 * np.count_nonzero(mask):
            continue
        if item["kind"] == "glyph":
            d = vectors.glyph(wordmark.coverage(img, item) if letters else mask)
        else:
            d = vectors.trace(mask, 0.68, 3, smooth=True)
        if not d:
            continue
        if total + len(d) > 85000:
            d = vectors.trace(mask, 1.25, 6)
        total += len(d)
        if total > 130000:
            raise ValueError("叠加轮廓过于复杂，请另选片段。")
        if not d:
            continue
        selected.append((item, dict(d=d, color=item["color"])))
        covered |= mask
        shadow = item["shadow"]
        if shadow:
            covered |= cv.warpAffine(
                mask, np.float32([[1, 0, shadow["dx"]], [0, 1, shadow["dy"]]]), (w, h)
            )
    glow = halo.fit(img, covered, 325000 - total) if letters else None
    covered = cv.dilate(covered, np.ones((7, 7), np.uint8))
    fit = None if letters else vortex.analyze(frames, 0, covered)
    if letters:
        engine = "字标拆分"
        if glow:
            plate, light, flecks = glow
            methods.add("measured-halo-v1")
            add("字标底色", plate, "plate")
            add("字标光晕 · 估计", light, "glow")
            if flecks:
                add("独立亮点", flecks, "texture")
        else:
            clean = _fill(img, covered)
            back = vectors.letter_plate(clean, 325000 - total, methods)
            add("字标背景 · 补全估计", back, "plate")
    elif fit:
        engine = "极坐标拟合"
        add("背景底色", [vectors.rect(w, h, fit["base"])], "plate")
        angles = None
        if len(frames) > 1 and any(fit["angles"]):
            angles = dict(type="rotate", values=fit["angles"], center=[fit["cx"], fit["cy"]])
        # Combine same-colour arms into a compound path, retaining winding.
        bands = {}
        for path in fit.pop("bands"):
            bands.setdefault(path["color"], []).append(path["d"])
        add(
            f"{fit['arms']} 臂漩涡",
            [dict(d="".join(ds), color=c) for c, ds in bands.items()],
            "spiral",
            motion=angles,
            score=fit["confidence"],
        )
        dots = _dots(fit, img, covered)
        if dots:
            add("点纹 · 推断", dots, "texture", motion=angles)
    else:
        clean = _fill(img, covered)
        masks, engine = _subject_masks(clean, use_model)
        salient = np.zeros_like(covered)
        for m in masks:
            salient |= m
        rings = backdrop.fit(img, covered, salient)
        if rings:
            masks = rings["masks"]
        for m in masks:
            covered |= cv.dilate(m, np.ones((9, 9), np.uint8))
        background = _fill(img, covered) if not rings else None
        # A constant full-size underpaint prevents voids when foreground moves.
        space = 325000 - total
        if masks:
            if rings:
                add("背景 · 同心环", rings["paths"], "rings", score=rings["confidence"])
                allocation = space - sum(len(p["d"]) for p in rings["paths"])
            else:
                share = max(0.39, min(0.69, 0.80 - cv.countNonZero(salient) / salient.size))
                back = vectors.quantize(background, None, 10, int(space * share), methods=methods)
                add("背景 · 补全估计", back, "plate")
                allocation = space - sum(len(p["d"]) for p in back)
            weights = np.sqrt([cv.countNonZero(m) for m in masks])
            for i, (mask, weight) in enumerate(zip(masks, weights, strict=True), 1):
                budget = int(allocation * weight / weights.sum())
                paths = vectors.quantize(clean, mask, 15, budget, methods=methods)
                if not paths:
                    raise ValueError("未能为前景拟合闭合轮廓。")
                motion = (
                    _translation(frames, mask)
                    or subject_motion.estimate(frames, mask)
                    or planar_motion.estimate(frames, mask)
                )
                if motion:
                    paths, extra = overscan.recover(
                        frames, mask, motion, paths, budget - sum(len(p["d"]) for p in paths)
                    )
                    if extra:
                        motion["outsideReferencePixels"] = extra
                        methods.add("observed-overscan-v1")
                add(f"前景候选 {i}", paths, "subject", motion=motion)
        else:
            paths = vectors.quantize(clean, None, 16, space, methods=methods)
            add("背景底色", [paths[0]], "plate")
            for i, path in enumerate(paths[1:], 1):
                add(f"色区 {i}", [path], "color")
    for i, (item, path) in enumerate(selected, 1):
        label = "字形候选" if item["kind"] == "glyph" else "图形候选"
        add(f"{label} {i}", [path], item["kind"], shade=item["shadow"], score=item["confidence"])
    scene = dict(width=w, height=h, layers=layers)
    evidence = dict(
        classification="experimental-only-not-svm-evidence",
        schema="auto-layers/1",
        source=meta,
        used=len(frames),
        engine=engine,
        reference=0,
        modelSHA=foreground.SHA if engine == "U²-NetP" else None,
        candidateSHA=hashlib.sha256(packed(scene)).hexdigest(),
        observations=observations,
        vortex=fit,
        estimatedPixels=int(cv.countNonZero(covered)),
    )
    if methods:
        evidence["paintMethods"] = sorted(methods)
    # Embedding geometry here is unnecessary. The immutable scene is bound by candidateSHA.
    return dict(scene=scene, evidence=evidence)

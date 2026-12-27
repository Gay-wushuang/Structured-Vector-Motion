"""Optional local saliency inference. Only an explicitly pinned ONNX file is loaded."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np

WEIGHT = Path(__file__).resolve().parents[2] / "build" / "auto-layers" / "u2netp.onnx"
SHA = "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8"
URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"


def fetch() -> None:
    """Only invoked by the explicit download command, never by the web application."""
    from urllib.request import urlopen

    if WEIGHT.exists():
        if hashlib.sha256(WEIGHT.read_bytes()).hexdigest() != SHA:
            raise ValueError("本地权重不匹配，未覆盖。")
        return
    with urlopen(URL, timeout=45) as response:
        data = response.read(5_000_000)
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("权重校验失败")
    WEIGHT.parent.mkdir(parents=True, exist_ok=True)
    with WEIGHT.open("xb") as f:
        f.write(data)


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    with WEIGHT.open("rb") as f:
        data = f.read(5_000_000)
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("本地前景模型哈希不匹配")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    return ort.InferenceSession(data, options, providers=["CPUExecutionProvider"])


def saliency(frame: np.ndarray) -> np.ndarray:
    net = _session()
    h, w = frame.shape[:2]
    rgb = cv.resize(frame, (320, 320), interpolation=cv.INTER_AREA)[:, :, ::-1].astype(np.float32)
    rgb /= max(float(rgb.max()), 1.0)
    rgb -= [0.485, 0.456, 0.406]
    rgb /= [0.229, 0.224, 0.225]
    tensor = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])
    out = net.run([net.get_outputs()[0].name], {net.get_inputs()[0].name: tensor})[0][0, 0]
    if not np.isfinite(out).all():
        raise ValueError("前景推理返回了无效结果")
    if out.max() - out.min() < 0.12:
        return np.zeros((h, w), np.float32)
    scores = cv.resize(
        (out - out.min()) / (out.max() - out.min()), (w, h), interpolation=cv.INTER_LINEAR
    )
    # Locally linear edge-aware refinement with the source luminance as guidance.
    guide = cv.cvtColor(frame, cv.COLOR_BGR2GRAY).astype(np.float32) / 255

    def box(x):
        return cv.boxFilter(x, -1, (13, 13))

    g = box(guide)
    p = box(scores)
    a = (box(guide * scores) - g * p) / (box(guide * guide) - g * g + 0.003)
    return np.clip(box(a) * guide + box(p - a * g), 0, 1)


def components(probability: np.ndarray) -> list[np.ndarray]:
    mask = cv.morphologyEx(
        (probability > 0.49).astype("uint8"),
        cv.MORPH_CLOSE,
        cv.getStructuringElement(cv.MORPH_ELLIPSE, (7, 7)),
    )
    n, labels, stats, _ = cv.connectedComponentsWithStats(mask, 8)
    total = mask.size
    if n < 2 or mask.mean() > 0.86:
        return []
    result = []
    for idx in np.argsort(-stats[1:, 4])[:4] + 1:
        if stats[idx, 4] < total * 0.012:
            break
        region = labels == idx
        if probability[region].mean() < 0.66:
            continue
        result.append(region.astype("uint8") * 255)
    return result


if __name__ == "__main__":
    fetch()
    print("Verified", WEIGHT)

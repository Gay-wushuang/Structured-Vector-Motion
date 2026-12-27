"""Fit shared per-shot colours from bounded, evenly sampled observations."""

from __future__ import annotations

from pathlib import Path

import cv2 as cv
import numpy as np
import vectors


def fit(folder: Path, shot: dict, size: int = 84) -> tuple[np.ndarray, np.ndarray]:
    lo, hi = shot["start"], shot["end"]
    indices = np.linspace(lo, hi, min(hi - lo + 1, 32), dtype=int)
    samples = []
    for i in indices:
        img = np.load(folder / f"{i}.npy", allow_pickle=False)
        samples.append(img[::6, ::6].reshape(-1, 3))
    pixels = np.concatenate(samples)
    palette, labels = vectors._cluster(pixels, size, fine=True)
    order = np.argsort(-np.bincount(labels, minlength=len(palette)), kind="stable")
    palette = palette[order]
    # One deterministic mapping for every observed 5-bit colour across the shot.
    code = np.arange(32768, dtype=np.int32)
    bins = np.stack([code >> 10, (code >> 5) & 31, code & 31], axis=1).astype(np.float32) * 8 + 3.5
    _, nearest = cv.batchDistance(
        bins, palette.astype(np.float32), cv.CV_32F, normType=cv.NORM_L2SQR, K=1
    )
    return palette, nearest.astype(np.uint8).ravel()


def prepare(folder: Path, shots: list[dict]) -> None:
    for i, shot in enumerate(shots):
        palette, lut = fit(folder, shot)
        np.savez(folder / f"colors{i}.npz", palette=palette, lut=lut)


def index(frame: np.ndarray, lut: np.ndarray) -> np.ndarray:
    b, g, r = cv.split(frame)
    code = (b.astype(np.uint16) >> 3) << 10
    code |= (g.astype(np.uint16) >> 3) << 5
    code |= r >> 3
    return lut[code]

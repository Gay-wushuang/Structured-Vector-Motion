"""Research-only near-centred Archimedean ribbon candidate from masked BGR frames.

SVG bright ridges satisfy arms*theta - pitch*r + phase = 2*pi*j. Angles are clockwise
relative to ref and assume inter-frame motion below half an arm interval. Hidden
geometry is extrapolated. Confidence is spectral coherence, not a probability.
"""

from dataclasses import dataclass
from math import ceil, pi

import cv2 as cv
import numpy as np

_RINGS, _RAYS = 88, 128
_FFT_SIZE = 384
_MIN_ARM, _MAX_ARM = 2, 18
_TAU = 2 * pi


@dataclass
class _Sample:
    signal: np.ndarray
    valid: np.ndarray
    harmonic: np.ndarray
    x: np.ndarray
    y: np.ndarray


class _Grid:
    def __init__(self, mask: np.ndarray):
        self.size = min(mask.shape)
        self.r = np.linspace(0.076, 0.497, _RINGS) * self.size
        self.theta = np.arange(_RAYS) * (_TAU / _RAYS)
        self.x = np.outer(self.r, np.cos(self.theta)).astype(np.float32)
        self.y = np.outer(self.r, np.sin(self.theta)).astype(np.float32)
        self.mask = cv.dilate(mask, np.ones((7, 7), np.uint8))

    def sample(self, img: np.ndarray, cx: float, cy: float) -> _Sample:
        x, y = self.x + float(cx), self.y + float(cy)
        gray = cv.remap(img, x, y, cv.INTER_LINEAR).astype(np.float32)
        visible = cv.remap(self.mask, x, y, cv.INTER_NEAREST, borderValue=255) == 0
        n = visible.sum(axis=1, keepdims=True).clip(1)
        residual = visible * (gray - (gray * visible).sum(axis=1, keepdims=True) / n)
        sd = np.sqrt((residual**2).sum(axis=1, keepdims=True) / n)
        good = (n > 0.28 * _RAYS) & (sd >= 5)
        # Avoid domination by the brightest rings.
        z = np.clip(residual / sd.clip(5), -2.2, 2.2) * good
        harmonic = np.fft.rfft(z, axis=1)[:, _MIN_ARM : _MAX_ARM + 1] / n
        return _Sample(z, visible & good, harmonic, x, y)

    def peak(self, img: np.ndarray, cx: float, cy: float) -> tuple[float, int, float]:
        h = self.sample(img, cx, cy).harmonic
        f = np.abs(np.fft.fft(h, n=_FFT_SIZE, axis=0))
        i, j = np.unravel_index(f.argmax(), f.shape)
        # Parabolic refinement of signed radial frequency in the winning bin.
        a, b, c = f[i - 1, j], f[i, j], f[(i + 1) % _FFT_SIZE, j]
        shift = (c - a) / max(2 * (2 * b - a - c), 1e-8)
        freq = i if 2 * i < _FFT_SIZE else i - _FFT_SIZE
        pitch = -_TAU * (freq + shift) / (_FFT_SIZE * (self.r[1] - self.r[0]))
        return float(b / _RINGS), int(j + _MIN_ARM), float(pitch)

    def locate(self, img: np.ndarray) -> tuple[float, float, int, float] | None:
        h, w = img.shape
        x, y = (w - 1) / 2, (h - 1) / 2
        for step, span in ((0.018, 4), (0.006, 2), (0.002, 1), (0.0007, 1)):
            offsets = [i * self.size * step for i in range(-span, span + 1)]
            score, arms, pitch, x, y = max(
                (*self.peak(img, x + dx, y + dy), x + dx, y + dy)
                for dx in offsets
                for dy in offsets
            )
            if score < 0.17:
                return None
        cycles = abs(pitch) * np.ptp(self.r) / _TAU
        if score < 0.24 or not 1.1 <= cycles <= 14:
            return None
        return x, y, arms, pitch

    def verify(self, obs: _Sample, arms: int, pitch: float) -> tuple[float, float] | None:
        h = obs.harmonic[:, arms - _MIN_ARM]
        wave = np.exp(1j * pitch * self.r)
        aligned = wave * h
        peak = aligned.mean()
        strength, phase = abs(peak), np.angle(peak)
        # Off-centre annuli often peak in BOTH winding directions.
        reverse = abs((wave.conj() * h).mean())
        if strength < 0.22 or reverse > 0.35 * strength:
            return None
        radial = (aligned * np.exp(-1j * phase)).real.reshape(4, -1).mean(axis=1)
        if (radial > 0.10).sum() < 3:
            return None
        predicted = np.exp(1j * (arms * self.theta - pitch * self.r[:, None] + phase))
        support = (obs.signal * predicted).sum(axis=0).reshape(8, -1).sum(axis=1)
        n = obs.valid.sum(axis=0).reshape(8, -1).sum(axis=1)
        # A foreground mask can break ring symmetry, but cannot supply phase support.
        observed = n > 2 * _RINGS
        if observed.sum() < 6 or (np.abs(np.angle(support[observed])) > 0.8).any():
            return None
        if (support.real[observed] < n[observed] * 0.10).any():
            return None
        confidence = min(1.0, np.sqrt(2) * strength) * (1 - reverse / strength)
        return float(phase), float(confidence)


def _point(z: complex) -> str:
    return f"{z.real:.2f} {z.imag:.2f}"


def _ribbon(center: complex, lo: float, hi: float, pitch: float, angle: float, half: float) -> str:
    """Cubic Hermite sides and circular ends, in global SVG coordinates."""
    count = max(1, ceil(abs(pitch * (hi - lo)) / 0.85))
    r = np.linspace(lo, hi, count + 1)
    d = []
    for side in (-1, 1):
        ray = np.exp(1j * (pitch * r + angle + side * half))
        p = center + r * ray
        v = (1 + 1j * pitch * r) * ray * (r[1] - r[0]) / 3
        if side == -1:
            d.append("M" + _point(p[0]))
        for i in range(count):
            points = (p[i] + v[i], p[i + 1] - v[i + 1], p[i + 1])
            d.append("C" + " ".join(map(_point, points)))
        if r[-1] > 0:
            end = center + r[-1] * ray[-1] * np.exp(-2j * side * half)
            f = 4j / 3 * np.tan(-side * half / 2)
            points = (p[-1] + f * (p[-1] - center), end - f * (end - center), end)
            d.append("C" + " ".join(map(_point, points)))
        r = r[::-1]
    return "".join(d) + "Z"


def _color(bgr: np.ndarray) -> str:
    return "#" + bytes(np.rint(bgr[::-1]).astype(np.uint8)).hex()


def _palette(
    frame: np.ndarray, grid: _Grid, obs: _Sample, arms: int, pitch: float, phase: float
) -> tuple[str, float, list[tuple[float, float, str]]] | None:
    # Infer angular duty cycle at half contrast, with separate colours per annulus.
    bgr = cv.remap(frame, obs.x, obs.y, cv.INTER_LINEAR)
    phi = arms * grid.theta - pitch * grid.r[:, None] + phase
    residual = np.abs(np.angle(np.exp(1j * phi)))
    trough = obs.valid & (residual > 2.55)
    peak = obs.valid & (residual < 0.8)
    if min(peak.sum(), trough.sum()) < 60:
        return None
    base = np.median(bgr[trough], axis=0)
    widths, bands = [], []
    for idx in np.array_split(np.arange(_RINGS), 8):
        bright = bgr[idx][peak[idx]]
        if len(bright) < 20:
            continue
        color = np.mean(bright, axis=0)
        if np.mean(color - base) < 5:
            continue
        bins = (residual[idx][obs.valid[idx]] * 12 / pi).astype(int).clip(0, 11)
        values = bgr[idx][obs.valid[idx]].mean(axis=1)
        profile = np.bincount(bins, weights=values, minlength=12) / np.bincount(
            bins, minlength=12
        ).clip(1)
        crossings = np.flatnonzero(profile < (base.mean() + color.mean()) * 0.5)
        if len(crossings):
            widths.append(crossings[0] * pi / 12)
        lo = bands[-1][1] if bands else 0.0
        bands.append((lo, float(grid.r[idx[-1]]), _color(color)))
    if len(bands) < 4 or len(widths) < 3:
        return None
    half = float(np.median(widths))
    if not 0.5 <= half <= 2.4:
        return None
    return _color(base), half / arms, bands


def _supports_plate(
    frames: np.ndarray,
    grid: _Grid,
    cx: float,
    cy: float,
    arms: int,
    pitch: float,
    phases: list[float],
    base: str,
    half: float,
) -> bool:
    """Check the full-plate assumption separately from the polar FFT fit.

    The renderer replaces the entire background by one colour plus bright ribbons.
    Verify that colour outside the fitted disk and in the predicted dark gaps.
    Use raw BGR on a Cartesian grid, without refitting or ring normalization.
    """
    step = max(1, grid.size // 160)
    y, x = np.mgrid[: grid.mask.shape[0] : step, : grid.mask.shape[1] : step]
    r = np.hypot(x - cx, y - cy)
    visible = grid.mask[::step, ::step] == 0
    # Outside the largest fit radius plus the blur and interpolation footprint.
    outside = r > grid.r[-1] + 3
    rim = outside & visible
    if rim.sum() < max(64, outside.sum() / 2):
        return False
    phase_grid = arms * np.arctan2(y - cy, x - cx) - pitch * r
    bands = np.digitize(r / grid.size, [0.10, 0.20, 0.30, 0.40, 0.49])
    ground = np.frombuffer(bytes.fromhex(base[1:]), np.uint8)[::-1].astype(np.int16)
    width = half * arms
    for frame, phase in zip(frames, phases, strict=True):
        samples = frame[::step, ::step]
        # Allow compression noise up to roughly 10% of the channel range.
        close = np.abs(samples.astype(np.int16) - ground).max(axis=2) <= 24
        if close[rim].mean() < 0.75:
            return False
        # Only score the cores. Exclude antialiased edges and unknown masked pixels.
        phi = np.abs((phase_grid + phase + pi) % _TAU - pi)
        peaks = visible & (phi < width * 0.55)
        gaps = visible & (phi > pi - (pi - width) * 0.55)
        light = samples.mean(axis=2)
        supported = 0
        for i in range(1, 5):
            bright = peaks & (bands == i)
            dark = gaps & (bands == i)
            if min(bright.sum(), dark.sum()) < 24:
                continue
            if (
                close[dark].mean() >= 0.75
                and np.median(light[bright]) - np.median(light[dark]) >= 5
            ):
                supported += 1
        if supported < 3:
            return False
    return True


def analyze(frames: np.ndarray, ref: int, occluded: np.ndarray) -> dict | None:
    """Return an unaccepted geometric candidate, or abstain on unsupported input."""
    if (
        frames.ndim != 4
        or frames.shape[-1] != 3
        or frames.dtype != np.uint8
        or not 1 <= len(frames) <= 24
        or not 0 <= ref < len(frames)
        or occluded.shape != frames.shape[1:3]
        or occluded.dtype != np.uint8
        or min(occluded.shape) < 96
        or max(occluded.shape) >= 32767
    ):
        return None

    def gray(frame: np.ndarray) -> np.ndarray:
        return cv.GaussianBlur(cv.cvtColor(frame, cv.COLOR_BGR2GRAY), (5, 5), 1)

    grid = _Grid(occluded)
    estimate = grid.locate(gray(frames[ref]))
    if estimate is None:
        return None
    cx, cy, arms, pitch = estimate
    phases, scores = [], []
    reference = grid.sample(gray(frames[ref]), cx, cy)
    for i, frame in enumerate(frames):
        sample = reference if i == ref else grid.sample(gray(frame), cx, cy)
        result = grid.verify(sample, arms, pitch)
        if result is None:
            return None
        phases.append(result[0])
        scores.append(result[1])
    unwrapped = np.unwrap(phases)
    if (np.abs(np.diff(unwrapped)) > 0.9 * pi).any():
        return None
    angles = np.rad2deg((unwrapped[ref] - unwrapped) / arms)
    phase = phases[ref]
    palette = _palette(frames[ref], grid, reference, arms, pitch, phase)
    if not palette:
        return None
    base, half, bands = palette
    if not _supports_plate(frames, grid, cx, cy, arms, pitch, phases, base, half):
        return None
    center = complex(cx + 0.5, cy + 0.5)
    shapes = []
    for lo, hi, color in bands:
        for arm in range(arms):
            angle = (_TAU * arm - phase) / arms
            path = _ribbon(center, max(0, lo - 0.4), hi, pitch / arms, angle, half)
            shapes.append({"d": path, "color": color})
    if sum(len(shape["d"]) for shape in shapes) >= 55_000:
        return None
    return {
        "cx": center.real,
        "cy": center.imag,
        "arms": arms,
        "pitch": pitch,
        "phase": phase,
        "radius": bands[-1][1],
        "angles": angles.tolist(),
        "confidence": min(scores),
        "base": base,
        "bands": shapes,
    }

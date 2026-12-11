"""Deterministic controlled RGB8 sample for the C7 restoration pipeline.

The sample is a 24-frame, 12 fps, 256 x 256 fixed-camera clip.  It contains a
static textured background, one moving target, a small injected defect, a
short-lived ghost trail, and a bounded additive flicker.  All masks and motion
hints are explicit controlled inputs; none of them are inferred by the repair
pipeline.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .config import CONFIG_PROFILE
from .hints import HINT_PROFILE, LINEAGE
from .util import digest_bytes, digest_json, frame_names

GENERATOR = "svm-c7-controlled-sample@0.1"
CLIP_ID = "c7-controlled"
WIDTH = HEIGHT = 256
FPS = 12
FRAME_COUNT = 24
DEFAULT_SEED = 20261202
ROI_XYXY = (20, 90, 216, 180)
STABLE_XYXY = (10, 10, 38, 42)
PHOTOMETRIC_XYXY = (50, 98, 92, 114)
DEFECT_XYXY = (122, 118, 134, 130)
DEFECT_FRAMES = (8, 9, 10, 11, 12)
DEFECT_RGB = (45, 26, 116)
DEFECT_NOISE = 5
BACKGROUND_NOISE = 1
OBJECT_RADII = (14, 10)
OBJECT_Y_OFFSETS = (0, 0, 1, 1, 2, 2, 2, 2, 1, 1, 0, 0) * 2
FLICKER_OFFSETS = (-8, 6, -6, 8, 0, 4, -4, 0) * 3
GHOST_NUMERATOR = 2
GHOST_DENOMINATOR = 5
GHOST_PROTECTION_RADIUS = 2
CONTRACT_VERSION = "c-video-repair-contract@0.1"
DRAFT_REVISION = "R1-002"


@dataclass(frozen=True, slots=True)
class FixturePaths:
    root: Path
    input: Path
    masks: Path
    evaluation: Path
    config: Path
    hints: dict[str, Path]
    clip_id: str = CLIP_ID


def _rectangle(bounds: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = bounds
    mask = np.zeros((HEIGHT, WIDTH), dtype=bool)
    mask[y0:y1, x0:x1] = True
    return mask


def _expand(mask: np.ndarray, radius: int) -> np.ndarray:
    padded = np.pad(mask, radius, mode="constant")
    expanded = np.zeros_like(mask)
    for y in range(2 * radius + 1):
        for x in range(2 * radius + 1):
            expanded |= padded[y : y + HEIGHT, x : x + WIDTH]
    return expanded


def _background(y: np.ndarray, x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    grid = ((x // 32 + y // 32) % 2) * 5
    fine = ((x + 2 * y) % 13) // 3
    base = np.stack(
        (
            91 + y // 9 + grid + fine,
            121 + x // 13 + grid + fine,
            137 + (255 - y) // 11 + grid + fine,
        ),
        axis=-1,
    )
    noise = rng.integers(-BACKGROUND_NOISE, BACKGROUND_NOISE + 1, size=base.shape)
    return base + noise


def _target(
    background: np.ndarray, y: np.ndarray, x: np.ndarray, center: tuple[int, int]
) -> tuple[np.ndarray, np.ndarray]:
    dx, dy = x - center[0], y - center[1]
    rx, ry = OBJECT_RADII
    distance = (dx * ry) ** 2 + (dy * rx) ** 2
    limit = (rx * ry) ** 2
    target = distance <= limit
    clean = background.copy()
    clean[target] = (35, 68, 80)
    clean[distance * 4 < 3 * limit] = (220, 159, 61)
    clean[(dx + 4) ** 2 + (dy + 3) ** 2 <= 9] = (240, 212, 128)
    clean[(dx >= 1) & (dx <= 6) & (dy >= 2) & (dy <= 3)] = (117, 78, 45)
    return clean, target


def _bounds(center: tuple[int, int]) -> list[int]:
    rx, ry = OBJECT_RADII
    return [
        max(0, center[0] - rx),
        max(0, center[1] - ry),
        min(WIDTH, center[0] + rx + 1),
        min(HEIGHT, center[1] + ry + 1),
    ]


def _write_rgb(path: Path, frame: np.ndarray) -> None:
    Image.fromarray(frame, mode="RGB").save(path, compress_level=6)


def _write_mask(path: Path, mask: np.ndarray) -> None:
    Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(path, compress_level=6)


def _records(directory: Path, names: tuple[str, ...]) -> list[dict]:
    records = []
    for index, name in enumerate(names):
        path = directory / name
        data = path.read_bytes()
        with Image.open(path) as image:
            pixels = np.asarray(image, dtype=np.uint8)
        records.append(
            {
                "index": index,
                "file": name,
                "file_sha256": digest_bytes(data),
                "pixel_sha256": digest_bytes(np.ascontiguousarray(pixels).tobytes()),
            }
        )
    return records


def _hint_payload(
    centers: list[tuple[int, int]],
    *,
    camera_motion: str = "STATIC",
    alignment: list[dict] | None = None,
) -> dict:
    return {
        "profile": HINT_PROFILE,
        "clip_id": CLIP_ID,
        "lineage": LINEAGE,
        "source": {
            "width": WIDTH,
            "height": HEIGHT,
            "frame_count": FRAME_COUNT,
            "ticks_per_second": FPS,
            "frame_ticks": list(range(FRAME_COUNT)),
            "pixel_format": "RGB8",
        },
        "camera_motion": camera_motion,
        "subjects": [
            {
                "subject_id": "moving-target",
                "frames": [
                    {
                        "index": index,
                        "status": "SUPPORTED",
                        "confidence": 0.99,
                        "bounds_xyxy": _bounds(center),
                        "subject_occluded": False,
                    }
                    for index, center in enumerate(centers)
                ],
            }
        ],
        "global_alignment": alignment or [],
    }


def _hint_variants(centers: list[tuple[int, int]], hint_dir: Path) -> dict[str, Path]:
    hint_dir.mkdir(parents=True)
    valid = _hint_payload(centers)
    low_confidence = json.loads(json.dumps(valid))
    low_confidence["subjects"][0]["frames"][12]["confidence"] = 0.25
    occluded = json.loads(json.dumps(valid))
    for frame in occluded["subjects"][0]["frames"]:
        if 6 <= frame["index"] <= 19:
            frame["subject_occluded"] = True
    mismatch = _hint_payload(
        centers,
        camera_motion="TRANSLATED",
        alignment=[
            {
                "source_index": index,
                "target_index": index + 1,
                "status": "SUPPORTED",
                "confidence": 0.99,
                "reference": "VIEW_SPACE",
                "semantics": "GLOBAL_VIEW_TRANSLATION",
                "translation": {"dx": 0.5, "dy": 0},
            }
            for index in range(FRAME_COUNT - 1)
        ],
    )
    forbidden = json.loads(json.dumps(valid))
    forbidden["repair_roi"] = [0, 0, WIDTH, HEIGHT]
    paths = {}
    for name, payload in (
        ("valid", valid),
        ("low-confidence", low_confidence),
        ("occluded", occluded),
        ("mismatch", mismatch),
        ("forbidden-authorization", forbidden),
    ):
        path = hint_dir / f"{name}.json"
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        paths[name] = path
    return paths


def _mask_manifest(records: dict[str, list[dict]]) -> dict:
    roles = {}
    for role, role_records in records.items():
        roles[role] = {
            "kind": "constant" if role in {"roi", "stable", "photometric"} else "per-frame",
            "files": role_records
            if role not in {"roi", "stable", "photometric"}
            else role_records[:1],
        }
    return {
        "contract_version": CONTRACT_VERSION,
        "draft_revision": DRAFT_REVISION,
        "profile_id": "c7-controlled-masks@0.1",
        "width": WIDTH,
        "height": HEIGHT,
        "frame_count": FRAME_COUNT,
        "repair_roi": list(ROI_XYXY),
        "feather_px": 2,
        "mask_semantics": "255=role-active,0=role-inactive",
        "source": "controlled synthetic stimulus",
        "roles": roles,
    }


def _generate(root: Path, seed: int) -> FixturePaths:
    rng = np.random.Generator(np.random.PCG64(seed))
    names = frame_names(FRAME_COUNT)
    folders = {
        "input": root / "input",
        "input_frames": root / "input" / "frames",
        "mask": root / "mask",
        "evaluation": root / "evaluation",
        "evaluation_clean": root / "evaluation" / "clean",
        "evaluation_edge": root / "evaluation" / "edge",
        "evaluation_interior": root / "evaluation" / "interior",
    }
    for directory in (
        folders["input_frames"],
        folders["evaluation_clean"],
        folders["evaluation_edge"],
        folders["evaluation_interior"],
    ):
        directory.mkdir(parents=True)
    for role in ("roi", "stable", "defect", "ghost", "donor_valid", "photometric"):
        (folders["mask"] / role).mkdir(parents=True)

    y, x = np.indices((HEIGHT, WIDTH))
    background = _background(y, x, rng)
    roi = _rectangle(ROI_XYXY)
    stable = _rectangle(STABLE_XYXY)
    photometric = _rectangle(PHOTOMETRIC_XYXY)
    defect_region = _rectangle(DEFECT_XYXY)
    defect_pixels = int(defect_region.sum())
    centers = [(40 + 5 * index, 128 + OBJECT_Y_OFFSETS[index]) for index in range(FRAME_COUNT)]
    previous_target = np.zeros((HEIGHT, WIDTH), dtype=bool)
    previous_clean = background
    for index, center in enumerate(centers):
        clean, target = _target(background, y, x, center)
        edge = _expand(target, 1) & _expand(~target, 1)
        interior = target & ~_expand(~target, 2)
        ghost = previous_target & ~_expand(target, GHOST_PROTECTION_RADIUS)
        defect = defect_region & (index in DEFECT_FRAMES)
        ghost &= ~defect
        if index > 20:
            ghost[:] = False
        degraded = clean.copy()
        degraded[ghost] = (
            (GHOST_DENOMINATOR - GHOST_NUMERATOR) * clean[ghost]
            + GHOST_NUMERATOR * previous_clean[ghost]
            + GHOST_DENOMINATOR // 2
        ) // GHOST_DENOMINATOR
        if index in DEFECT_FRAMES:
            degraded[defect] = DEFECT_RGB + rng.integers(
                -DEFECT_NOISE, DEFECT_NOISE + 1, size=(defect_pixels, 3)
            )
        degraded += FLICKER_OFFSETS[index]
        if degraded.min() < 0 or degraded.max() > 255:
            raise ValueError("fixture parameters clipped a degraded frame")

        _write_rgb(folders["input_frames"] / names[index], degraded.astype(np.uint8))
        _write_rgb(folders["evaluation_clean"] / names[index], clean.astype(np.uint8))
        _write_mask(folders["evaluation_edge"] / names[index], edge)
        _write_mask(folders["evaluation_interior"] / names[index], interior)
        donor_valid = ~(defect | ghost | target)
        for role, mask in (
            ("roi", roi),
            ("stable", stable),
            ("defect", defect),
            ("ghost", ghost),
            ("donor_valid", donor_valid),
            ("photometric", photometric),
        ):
            _write_mask(folders["mask"] / role / names[index], mask)
        previous_target, previous_clean = target, clean

    input_records = _records(folders["input_frames"], names)
    frames = []
    for index, record in enumerate(input_records):
        frames.append(
            {
                "index": index,
                "file": f"frames/{names[index]}",
                "file_sha256": record["file_sha256"],
                "pixel_sha256": record["pixel_sha256"],
            }
        )
    projection = {
        "contract_version": CONTRACT_VERSION,
        "draft_revision": DRAFT_REVISION,
        "profile_id": "c7-controlled-rgb8@0.1",
        "width": WIDTH,
        "height": HEIGHT,
        "pixel_format": "RGB8",
        "color_space": "sRGB",
        "frame_count": FRAME_COUNT,
        "fps": {"numerator": FPS, "denominator": 1},
        "timebase_ticks_per_second": FPS,
        "frame_ticks": list(range(FRAME_COUNT)),
        "duration_seconds": "2/1",
        "endpoint_rule": "left-closed-right-open",
        "frames": [
            {
                "index": item["index"],
                "file_sha256": item["file_sha256"],
                "pixel_sha256": item["pixel_sha256"],
            }
            for item in frames
        ],
    }
    manifest = {
        **{key: value for key, value in projection.items() if key != "frames"},
        "scenario_kind": "controlled-synthetic",
        "clip_id": CLIP_ID,
        "clean_reference_in_input": False,
        "bundle_digest": digest_json(projection),
        "frames": frames,
    }
    (root / "input" / "video-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    mask_records = {
        role: _records(folders["mask"] / role, names)
        for role in ("roi", "stable", "defect", "ghost", "donor_valid", "photometric")
    }
    (root / "mask" / "mask-manifest.json").write_text(
        json.dumps(_mask_manifest(mask_records), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    config = {
        "profile": CONFIG_PROFILE,
        "repair": {
            "window_radius": 6,
            "minimum_observations": 2,
            "donor_tolerance_dn": 2,
            "max_changed_fraction": "1/4",
        },
        "ghost": {"max_residual_dn": 80, "max_local_range_dn": 100},
        "defect": {
            "context_radius_px": 2,
            "min_context_pixels": 12,
            "min_context_fraction": 0.9,
        },
        "photometric": {
            "enabled": True,
            "max_abs_luma_offset": 32,
            "max_abs_channel_offset": 16,
            "stable_min_frames": 5,
            "stable_min_pixels": 64,
            "stable_max_residual_p95_dn": 2.0,
            "max_same_sign_run": 2,
        },
        "hints": {"mode": "optional", "min_confidence": 0.9, "max_alignment_px": 8},
    }
    config_path = root / "config.json"
    config_path.write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    hints = _hint_variants(centers, root / "hints")
    fixture = {
        "generator": GENERATOR,
        "seed": seed,
        "rng": "numpy.random.PCG64",
        "width": WIDTH,
        "height": HEIGHT,
        "frame_count": FRAME_COUNT,
        "fps": {"numerator": FPS, "denominator": 1},
        "regions": {
            "coordinates": "half-open xyxy in source pixels",
            "roi_xyxy": list(ROI_XYXY),
            "stable_xyxy": list(STABLE_XYXY),
            "photometric_xyxy": list(PHOTOMETRIC_XYXY),
            "defect_xyxy": list(DEFECT_XYXY),
        },
        "scene": {
            "target_center_xy_by_frame": [list(center) for center in centers],
            "target_radii_xy": list(OBJECT_RADII),
            "edge_band": "one pixel on each side of the target silhouette",
            "interior": "target silhouette eroded by two pixels",
        },
        "ghost": {
            "lag_frames": 1,
            "opacity": {"numerator": GHOST_NUMERATOR, "denominator": GHOST_DENOMINATOR},
            "protection_radius_chebyshev_px": GHOST_PROTECTION_RADIUS,
        },
        "defect": {
            "frames_zero_based": list(DEFECT_FRAMES),
            "replacement_rgb": list(DEFECT_RGB),
            "noise_inclusive_rgb": [-DEFECT_NOISE, DEFECT_NOISE],
        },
        "flicker": {"additive_rgb_offset_by_frame": list(FLICKER_OFFSETS)},
    }
    (root / "evaluation" / "fixture.json").write_text(
        json.dumps(fixture, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return FixturePaths(
        root=root,
        input=root / "input",
        masks=root / "mask",
        evaluation=root / "evaluation",
        config=config_path,
        hints=hints,
    )


def generate_fixture(output: Path, seed: int = DEFAULT_SEED) -> FixturePaths:
    if seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if output.exists():
        raise ValueError(f"fixture output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".c7-fixture-") as temporary:
        staging = Path(temporary) / "fixture"
        paths = _generate(staging, seed)
        staging.rename(output)
    return FixturePaths(
        root=output,
        input=output / "input",
        masks=output / "mask",
        evaluation=output / "evaluation",
        config=output / "config.json",
        hints={name: output / "hints" / f"{name}.json" for name in paths.hints},
    )

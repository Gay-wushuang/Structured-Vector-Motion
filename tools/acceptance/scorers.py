"""Independent SCORE stage metrics for A, B and C.

The scorer reads truth only after the production directory has been sealed.  It
never imports production adapter logic to decide what the right answer is.
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

from . import maskops, pngio
from .status import (
    blocked,
    bounded_check,
    case_status,
    exact_check,
    first_blocker,
    first_failure,
    measurement,
    metric_undefined,
    not_applicable,
    not_run,
)
from .util import AcceptanceError, read_json, resolve_inside, sha256_file


def score_case(
    domain: str,
    case: dict[str, Any],
    truth_root: Path,
    product_root: Path,
    input_root: Path,
    *,
    ffmpeg: str | None,
    ffprobe: str | None,
) -> dict[str, Any]:
    try:
        if domain == "A":
            checks = _score_a(case, truth_root, product_root)
        elif domain == "B":
            checks = _score_b(case, truth_root, product_root)
        elif domain == "C":
            checks = _score_c(
                case,
                truth_root,
                product_root,
                input_root,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
            )
        else:
            raise AcceptanceError(f"Unsupported domain {domain!r}")
    except AcceptanceError as error:
        checks = [blocked(f"{domain}-SCORE", str(error))]
    except (OSError, KeyError, TypeError, ValueError) as error:
        checks = [blocked(f"{domain}-SCORE", f"{type(error).__name__}: {error}")]
    return {
        "case_id": case["case_id"],
        "status": case_status(checks),
        "checks": checks,
        "first_failure": first_failure(checks),
        "first_blocker": first_blocker(checks),
    }


# ---------------------------------------------------------------------------
# A · mask, component, geometry and promotion metrics
# ---------------------------------------------------------------------------


def _score_a(case: dict[str, Any], truth_root: Path, product_root: Path) -> list[dict[str, Any]]:
    truth = read_json(truth_root / "truth.json")
    expected_outcome = truth["expected"]["outcome"]
    result_path = product_root / "result.json"
    if not result_path.is_file():
        return [blocked("A-PRODUCE", "produce result is missing")]
    result = read_json(result_path)
    actual_outcome = result.get("outcome", "ERROR")
    if actual_outcome == "BLOCKED":
        return [blocked("A-PRODUCE", result.get("error", "producer blocked"))]
    checks = [
        exact_check(
            "A-M8",
            actual_outcome,
            expected_outcome,
            reason="rejection/abstention category must match independent truth",
        )
    ]
    promotion_created = (
        int(result.get("entities_after", 0)) > int(result.get("entities_before", 0))
        or int(result.get("tracks_after", 0)) > 0
    )
    false_promotion = int(
        expected_outcome != "ACCEPTED" and (actual_outcome == "ACCEPTED" or promotion_created)
    )
    checks.append(
        exact_check(
            "A-M9",
            false_promotion,
            0,
            reason="unsupported input must never create Entities, Tracks or Render Stack items",
        )
    )
    if expected_outcome != "ACCEPTED":
        return checks
    if actual_outcome != "ACCEPTED":
        return checks

    truth_mask_path = truth_root / truth.get("mask_file", "mask.png")
    candidate_mask_path = product_root / "mask.png"
    if not truth_mask_path.is_file() or not candidate_mask_path.is_file():
        checks.append(blocked("A-M1", "truth or candidate mask is missing"))
        return checks
    truth_width, truth_height, truth_type, truth_pixels = pngio.read_png(truth_mask_path)
    width, height, color_type, candidate_pixels = pngio.read_png(candidate_mask_path)
    if (width, height, color_type) != (truth_width, truth_height, 0):
        checks.append(
            exact_check(
                "A-M1.dimensions",
                [width, height, color_type],
                [truth_width, truth_height, 0],
            )
        )
        return checks
    xor_pixels = maskops.xor_count(candidate_pixels, truth_pixels)
    checks.append(exact_check("A-M1", xor_pixels, 0, reason="binary Mask XOR"))
    iou = maskops.mask_iou(candidate_pixels, truth_pixels)
    if iou is None:
        if any(truth_pixels) or any(candidate_pixels):
            checks.append(metric_undefined("A-M2", "one Mask is empty"))
        else:
            checks.append(not_applicable("A-M2", "both Masks are empty"))
    else:
        checks.append(
            bounded_check(
                "A-M2",
                iou,
                ">=",
                1.0,
                level="E0",
                unit="ratio",
                note="controlled binary profile requires exact masks",
            )
        )
    truth_components = maskops.label_components(truth_pixels, width, height)
    candidate_components = maskops.label_components(candidate_pixels, width, height)
    matches, false_positive, false_negative = maskops.match_components(
        truth_components, candidate_components
    )
    attribute_mismatch = 0
    hole_mismatch = 0
    for match in matches:
        expected_component = truth_components[match.truth_index]
        actual_component = candidate_components[match.candidate_index]
        if (
            expected_component.bounds != actual_component.bounds
            or expected_component.pixel_area != actual_component.pixel_area
            or expected_component.centroid != actual_component.centroid
            or expected_component.component_digest != actual_component.component_digest
        ):
            attribute_mismatch += 1
        if expected_component.hole_count != actual_component.hole_count:
            hole_mismatch += 1
    count_delta = len(candidate_components) - len(truth_components)
    checks.append(
        exact_check(
            "A-M3",
            [count_delta, len(false_positive), len(false_negative), attribute_mismatch],
            [0, 0, 0, 0],
            reason="component count, one-to-one match and component statistics",
        )
    )
    checks.append(
        exact_check(
            "A-M4",
            hole_mismatch,
            0,
            reason="hole topology is compared per matched component",
        )
    )
    distances = maskops.boundary_distances(candidate_pixels, truth_pixels, width, height)
    truth_area = sum(component.pixel_area for component in truth_components)
    candidate_area = sum(component.pixel_area for component in candidate_components)
    if distances is None:
        checks.append(metric_undefined("A-M5", "a boundary set is empty", level="E3"))
    elif truth_area == 0:
        checks.append(metric_undefined("A-M5", "truth area is empty", level="E3"))
    else:
        mean_forward, mean_backward, max_forward, max_backward = distances
        area_error = abs(candidate_area - truth_area) / truth_area
        mean_distance = max(mean_forward, mean_backward)
        max_distance = max(max_forward, max_backward)
        checks.append(
            measurement(
                "A-M5.mean_boundary_px",
                mean_distance,
                level="E3",
                unit="px",
                candidate_limit={"comparator": "<=", "value": 0.5},
            )
        )
        checks.append(
            measurement(
                "A-M5.max_boundary_px",
                max_distance,
                level="E3",
                unit="px",
                candidate_limit={"comparator": "<=", "value": 1.0},
            )
        )
        checks.append(
            measurement(
                "A-M5.area_relative_error",
                area_error,
                level="E3",
                unit="ratio",
                candidate_limit={"comparator": "<=", "value": 0.01},
            )
        )
        checks.append(
            measurement(
                "A-M5.boundary_iou",
                iou,
                level="E3",
                unit="ratio",
                candidate_limit={"comparator": ">=", "value": 0.99},
            )
        )
    entities = result.get("entities", [])
    actual_entities = sorted(
        [[list(item.get("bounds", [])), item.get("component_digest")] for item in entities]
    )
    expected_entities = sorted(
        [[list(component.bounds), component.component_digest] for component in truth_components]
    )
    checks.append(
        exact_check(
            "A-PROMOTION",
            [len(entities), actual_entities],
            [len(truth_components), expected_entities],
            reason="only supported components become neutral Region Entities",
        )
    )
    return checks


# ---------------------------------------------------------------------------
# B · temporal identity, coverage, trajectory and failure intervals
# ---------------------------------------------------------------------------


def _wrap180(value: float) -> float:
    return (value + 180.0) % 360.0 - 180.0


def _summary(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    count = len(values)
    mean = sum(values) / count
    rmse = math.sqrt(sum(value * value for value in values) / count)
    return {"mean": mean, "max": max(values), "rmse": rmse, "count": float(count)}


def _score_b(case: dict[str, Any], truth_root: Path, product_root: Path) -> list[dict[str, Any]]:
    truth = read_json(truth_root / "motion.json")
    result_path = product_root / "result.json"
    if not result_path.is_file():
        return [blocked("B-PRODUCE", "produce result is missing")]
    result = read_json(result_path)
    outcome = result.get("outcome", "ERROR")
    if outcome == "BLOCKED":
        return [blocked("B-PRODUCE", result.get("error", "producer blocked"))]
    if outcome != "ACCEPTED":
        return [
            exact_check("B-PRODUCE", outcome, "ACCEPTED", reason=result.get("error")),
            exact_check("B-M1", 0.0, 1.0, reason="recovery did not run"),
            exact_check("B-M6a", 1, 0, reason="recovery did not run"),
            exact_check("B-M7", 1, 0, reason="recovery did not run"),
            exact_check("B-M9", "RECOVERY_FAILED", [], reason="recovery did not run"),
        ]

    from .b_scores import score_keyframes, score_scene

    if case["config"]["producer"] == "layered-raster-correspondence":
        return score_scene(truth, result)
    object_truth = truth["objects"]["object-a"]
    observation_ticks = {int(tick) for tick in truth["observation_ticks"]}
    visibility = {int(tick): state for tick, state in object_truth["visibility"].items()}
    visible_ticks = {tick for tick, state in visibility.items() if state == "VISIBLE"}
    observed_ticks = {
        int(item["tick"])
        for item in result.get("observations", [])
        if item.get("status") == "OBSERVED"
    }
    checks: list[dict[str, Any]] = []
    if visible_ticks:
        coverage = len(visible_ticks & observed_ticks) / len(visible_ticks)
        checks.append(
            bounded_check(
                "B-M1",
                coverage,
                ">=",
                1.0,
                level="E0",
                unit="ratio",
                note="every visible tick has an explicit observation frame",
            )
        )
    else:
        checks.append(metric_undefined("B-M1", "truth has no visible tick"))

    expected = truth["expected"]
    identities = result.get("temporal_identities", [])
    bindings = result.get("bindings", [])
    tracks = result.get("tracks", [])
    identity_errors = 0
    if len(identities) != int(expected["temporal_identity_count"]):
        identity_errors += 1
    if len(bindings) != 1 or bindings[0].get("group_id") != expected["binding_group_id"]:
        identity_errors += 1
    expected_properties = set(expected["track_properties"])
    if {track.get("property") for track in tracks} != expected_properties:
        identity_errors += 1
    if any(track.get("group_id") != expected["binding_group_id"] for track in tracks):
        identity_errors += 1
    checks.append(
        exact_check(
            "B-M6a",
            identity_errors,
            0,
            reason="identity count, binding target and every Track target must be exact",
        )
    )
    false_observations = len(observed_ticks - observation_ticks)
    checks.append(
        exact_check(
            "B-M7",
            false_observations,
            0,
            reason="occluded, interpolated or missing ticks must never be reported OBSERVED",
        )
    )
    checks.append(exact_check("B-M9", result["failure_intervals"], truth["failure_intervals"]))
    if "candidate_chain_status" in truth:
        checks.extend(score_keyframes(truth, result))

    sampled = result.get("sampled", {})
    poses = object_truth["poses"]
    sample_ticks = [int(tick) for tick in truth["sample_ticks"]]
    missing_ticks = [tick for tick in sample_ticks if str(tick) not in sampled]
    checks.append(
        exact_check(
            "B-M11.sampled_ticks",
            missing_ticks,
            [],
            reason="production samples every tick in the declared tick domain",
        )
    )
    observed_errors: list[float] = []
    interpolated_errors: list[float] = []
    rotation_errors: list[float] = []
    scale_errors: list[float] = []
    for tick in sample_ticks:
        if str(tick) not in sampled or str(tick) not in poses:
            continue
        actual = sampled[str(tick)]
        expected_pose = poses[str(tick)]
        delta_x = float(actual["translate"][0]) - float(expected_pose["translate"][0])
        delta_y = float(actual["translate"][1]) - float(expected_pose["translate"][1])
        distance = math.hypot(delta_x, delta_y)
        if tick in observation_ticks:
            observed_errors.append(distance)
            rotation_errors.append(
                abs(
                    _wrap180(
                        float(actual["rotation_degrees"]) - float(expected_pose["rotation_degrees"])
                    )
                )
            )
            scale_errors.append(abs(float(actual["scale"]) - float(expected_pose["scale"])))
        else:
            interpolated_errors.append(distance)
    if observed_errors:
        checks.append(
            measurement(
                "B-M2",
                _summary(observed_errors),
                level="E3",
                unit="px",
                candidate_limit={"mean": 0.5, "max": 1.0},
                note="observed ticks only",
            )
        )
        checks.append(
            measurement(
                "B-M3",
                _summary(rotation_errors),
                level="E3",
                unit="degrees",
                candidate_limit={"mean": 0.5, "max": 1.0},
            )
        )
        checks.append(
            measurement(
                "B-M4",
                _summary(scale_errors),
                level="E3",
                unit="ratio",
                candidate_limit={"mean": 0.01},
            )
        )
        checks.append(
            measurement(
                "B-M5.observed",
                _summary(observed_errors),
                level="E3",
                unit="px",
                note="position error at ticks with an observation frame",
            )
        )
    else:
        checks.append(metric_undefined("B-M2", "no observed tick was sampled", level="E3"))
    if interpolated_errors:
        checks.append(
            measurement(
                "B-M5.interpolated",
                _summary(interpolated_errors),
                level="E3",
                unit="px",
                note="non-observed ticks are reported separately and never counted as observations",
            )
        )
    else:
        checks.append(
            not_applicable("B-M5.interpolated", "this schedule has no non-observed sampled tick")
        )
    return checks


# ---------------------------------------------------------------------------
# C · restoration, authorization, timeline and media metrics
# ---------------------------------------------------------------------------


def _numpy() -> Any:
    try:
        import numpy as np  # pyright: ignore[reportMissingImports]
    except ImportError as error:
        raise AcceptanceError(f"numpy is required for C scoring: {error}") from error
    return np


def _load_rgb_sequence(directory: Path, names: tuple[str, ...], width: int, height: int) -> Any:
    np = _numpy()
    frames = []
    for name in names:
        actual_width, actual_height, color_type, pixels = pngio.read_png(directory / name)
        if (actual_width, actual_height, color_type) != (width, height, 2):
            raise AcceptanceError(f"{name}: expected {width}x{height} RGB8")
        frames.append(np.frombuffer(pixels, dtype=np.uint8).reshape(height, width, 3).copy())
    return np.stack(frames)


def _load_mask_sequence(directory: Path, names: tuple[str, ...], width: int, height: int) -> Any:
    np = _numpy()
    masks = []
    for name in names:
        actual_width, actual_height, color_type, pixels = pngio.read_png(directory / name)
        if (actual_width, actual_height, color_type) != (width, height, 0):
            raise AcceptanceError(f"{name}: expected {width}x{height} gray8 mask")
        masks.append((np.frombuffer(pixels, dtype=np.uint8).reshape(height, width) != 0).copy())
    return np.stack(masks)


def _case_files(case: dict[str, Any], root: Path, role: str, names: tuple[str, ...]) -> list[Path]:
    paths = sorted(
        resolve_inside(root, entry["path"]) for entry in case["inputs"] if entry["role"] == role
    )
    if [path.name for path in paths] != list(names):
        raise AcceptanceError(
            f"{case['case_id']}: {role!r} inputs do not match the declared timeline"
        )
    return paths


def _load_rgb_files(paths: list[Path], width: int, height: int) -> Any:
    np = _numpy()
    frames = []
    for path in paths:
        actual_width, actual_height, color_type, pixels = pngio.read_png(path)
        if (actual_width, actual_height, color_type) != (width, height, 2):
            raise AcceptanceError(f"{path.name}: expected {width}x{height} RGB8")
        frames.append(np.frombuffer(pixels, dtype=np.uint8).reshape(height, width, 3).copy())
    return np.stack(frames)


def _load_mask_files(paths: list[Path], width: int, height: int) -> Any:
    np = _numpy()
    masks = []
    for path in paths:
        actual_width, actual_height, color_type, pixels = pngio.read_png(path)
        if (actual_width, actual_height, color_type) != (width, height, 0):
            raise AcceptanceError(f"{path.name}: expected {width}x{height} gray8 mask")
        masks.append((np.frombuffer(pixels, dtype=np.uint8).reshape(height, width) != 0).copy())
    return np.stack(masks)


def _score_c(
    case: dict[str, Any],
    truth_root: Path,
    product_root: Path,
    input_root: Path,
    *,
    ffmpeg: str | None,
    ffprobe: str | None,
) -> list[dict[str, Any]]:
    np = _numpy()
    config = case["config"]
    result_path = product_root / "result.json"
    if not result_path.is_file():
        return [blocked("C-PRODUCE", "produce result is missing")]
    result = read_json(result_path)
    if result.get("outcome") == "BLOCKED":
        return [blocked("C-PRODUCE", result.get("error", "producer blocked"))]
    if result.get("outcome") != "ACCEPTED":
        return [
            blocked(
                "C-PRODUCE",
                f"produce failed: {result.get('error_type')}: {result.get('error')}",
            )
        ]
    width = int(config["width"])
    height = int(config["height"])
    frame_count = int(config["frame_count"])
    names = tuple(f"{index:06d}.png" for index in range(frame_count))
    truth_fixture = read_json(truth_root / "fixture.json")
    clean = _load_rgb_sequence(truth_root / "clean", names, width, height)
    interior = _load_mask_sequence(truth_root / "interior", names, width, height)
    original = _load_rgb_files(_case_files(case, input_root, "input-frame", names), width, height)
    masks = {
        role: _load_mask_files(_case_files(case, input_root, f"mask-{role}", names), width, height)
        for role in ("roi", "stable", "ghost", "defect")
    }
    repaired = _load_rgb_sequence(product_root / "frames-repaired", names, width, height)

    before = original.astype(np.int16) - clean.astype(np.int16)
    after = repaired.astype(np.int16) - clean.astype(np.int16)
    checks: list[dict[str, Any]] = []
    changed = np.any(repaired != original, axis=-1)
    outside = int(np.count_nonzero(changed & ~masks["roi"]))
    checks.append(
        exact_check(
            "C-Q1",
            outside,
            0,
            reason="no pixel outside the authorized ROI may change",
        )
    )
    roi_counts = masks["roi"].sum(axis=(1, 2))
    changed_inside = (changed & masks["roi"]).sum(axis=(1, 2))
    if np.any(roi_counts == 0):
        checks.append(metric_undefined("C-Q10", "ROI is empty in at least one frame", level="E2"))
    else:
        ratios = changed_inside / roi_counts
        checks.append(
            measurement(
                "C-Q10",
                float(ratios.max()),
                level="E2",
                unit="ratio",
                candidate_limit={"comparator": "<=", "value": 0.25},
                note="maximum per-frame changed ROI pixel ratio",
            )
        )

    defect_enabled = bool(truth_fixture["defect"]["frames_zero_based"])
    defect_support = masks["defect"]
    if not defect_enabled or not bool(defect_support.any()):
        checks.append(not_applicable("C-M1", "fixture has no injected defect region", level="E2"))
    else:
        before_error = float(np.abs(before[defect_support]).mean())
        after_error = float(np.abs(after[defect_support]).mean())
        if before_error <= 0:
            checks.append(metric_undefined("C-M1", "defect region has no degradation", level="E2"))
        else:
            improvement = 1.0 - after_error / before_error
            checks.append(
                measurement(
                    "C-M1",
                    improvement,
                    level="E2",
                    unit="ratio",
                    candidate_limit={"comparator": ">=", "value": 0.30},
                    note="defect-region RGB MAE improvement",
                )
            )
            checks.append(
                measurement(
                    "C-M1.after_rgb_mae_dn",
                    after_error,
                    level="E2",
                    unit="DN",
                    note="remaining defect-region RGB MAE",
                )
            )

    flicker_offsets = truth_fixture["flicker"]["additive_rgb_offset_by_frame"]
    flicker_enabled = any(int(offset) != 0 for offset in flicker_offsets)
    if not flicker_enabled or frame_count < 2:
        checks.append(not_applicable("C-M2", "fixture has no injected flicker", level="E2"))
    else:
        x0, y0, x1, y1 = (int(value) for value in truth_fixture["regions"]["appearance_xyxy"])
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            checks.append(metric_undefined("C-M2", "static rectangle is invalid", level="E2"))
        else:
            before_delta = np.abs(before[1:, y0:y1, x0:x1, :] - before[:-1, y0:y1, x0:x1, :])
            after_delta = np.abs(after[1:, y0:y1, x0:x1, :] - after[:-1, y0:y1, x0:x1, :])
            before_error = float(before_delta.mean())
            after_error = float(after_delta.mean())
            if before_error <= 0:
                checks.append(metric_undefined("C-M2", "static region has no flicker", level="E2"))
            else:
                checks.append(
                    measurement(
                        "C-M2",
                        1.0 - after_error / before_error,
                        level="E2",
                        unit="ratio",
                        candidate_limit={"comparator": ">=", "value": 0.30},
                        note="static-background temporal residual improvement",
                    )
                )
                checks.append(
                    measurement(
                        "C-M2.after_rgb_mae_dn",
                        after_error,
                        level="E2",
                        unit="DN",
                    )
                )

    ghost_support = masks["ghost"]
    if not bool(ghost_support.any()):
        checks.append(not_applicable("C-M3", "fixture has no ghost region", level="E2"))
    else:
        before_ghost = np.maximum(np.abs(before) - 1, 0)
        after_ghost = np.maximum(np.abs(after) - 1, 0)
        before_error = float(before_ghost[ghost_support].mean())
        after_error = float(after_ghost[ghost_support].mean())
        if before_error <= 0:
            checks.append(metric_undefined("C-M3", "ghost region has no residual", level="E2"))
        else:
            checks.append(
                measurement(
                    "C-M3",
                    1.0 - after_error / before_error,
                    level="E2",
                    unit="ratio",
                    candidate_limit={"comparator": ">=", "value": 0.30},
                    note="ghost residual above 1 DN",
                )
            )
            checks.append(
                measurement(
                    "C-M3.after_rgb_residual_dn",
                    after_error,
                    level="E2",
                    unit="DN",
                    note=(
                        "remaining ghost residual; non-zero is allowed when donors are unavailable"
                    ),
                )
            )

    if not bool(interior.any()):
        checks.append(not_applicable("C-M4", "fixture has no object interior", level="E2"))
    elif not (defect_enabled or flicker_enabled or bool(ghost_support.any())):
        checks.append(not_applicable("C-M4", "N0 fixture has no degradation", level="E2"))
    else:
        before_std = _appearance_std(np, original, interior)
        after_std = _appearance_std(np, repaired, interior)
        if before_std <= 0:
            checks.append(
                metric_undefined("C-M4", "appearance target has no temporal variation", level="E2")
            )
        else:
            checks.append(
                measurement(
                    "C-M4",
                    1.0 - after_std / before_std,
                    level="E2",
                    unit="ratio",
                    candidate_limit={"comparator": ">=", "value": 0.30},
                    note="object appearance temporal standard-deviation improvement",
                )
            )
            checks.append(measurement("C-M4.after_std_dn", after_std, level="E2", unit="DN"))

    checks.extend(_score_timeline(product_root, width, height, frame_count, config))
    media_present = all(
        (product_root / name).is_file()
        for name in ("original.mp4", "repaired.mp4", "comparison.mp4")
    )
    media_required = bool(config.get("media_required", False))
    media_status = result.get("media_status", "not_requested")
    if media_status == "failed":
        reason = result.get("media", {}).get("error", "media export failed")
        checks.append(blocked("C-X4", f"media export failed: {reason}"))
        checks.append(blocked("C-X10", f"media export failed: {reason}"))
    elif not media_present:
        checks.append(
            not_run(
                "C-X4",
                "media export was not requested for this D/V profile",
                required=media_required,
            )
        )
        checks.append(
            not_run(
                "C-X10",
                "no encoded media exists to decode",
                required=media_required,
            )
        )
    elif ffmpeg is None or ffprobe is None:
        checks.append(blocked("C-X4", "ffmpeg/ffprobe are required to verify encoded media"))
        checks.append(blocked("C-X10", "ffmpeg/ffprobe are required to decode encoded media"))
    else:
        checks.extend(
            _score_media(
                product_root,
                repaired,
                original,
                width,
                height,
                frame_count,
                int(config["fps"]["numerator"]),
                ffmpeg,
                ffprobe,
            )
        )
    return checks


def _appearance_std(np: Any, frames: Any, support: Any) -> float:
    per_frame = np.stack(
        [frame[area].mean(axis=0) for frame, area in zip(frames, support, strict=True)]
    )
    return float(per_frame.std(axis=0).mean())


def _score_timeline(
    product_root: Path,
    width: int,
    height: int,
    frame_count: int,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    timeline_path = product_root / "output-timeline.json"
    if not timeline_path.is_file():
        return [blocked("C-X11", "output timeline is missing")]
    timeline = read_json(timeline_path)
    numerator = int(config["fps"]["numerator"])
    denominator = int(config["fps"]["denominator"])
    names = tuple(f"{index:06d}.png" for index in range(frame_count))
    expected_records = [
        {
            "index": index,
            "tick": index,
            "pts": _fraction_string(index * denominator, numerator),
            "file": names[index],
        }
        for index in range(frame_count)
    ]
    actual_records = [
        {
            "index": int(record["index"]),
            "tick": int(record["tick"]),
            "pts": record["pts"],
            "file": record["file"],
        }
        for record in timeline.get("frames", [])
    ]
    checks = [
        exact_check(
            "C-X11",
            actual_records,
            expected_records,
            reason="frame index, tick, PTS and filename must match the declared timeline",
        ),
        exact_check(
            "C-X11.metadata",
            [
                int(timeline.get("frame_count", -1)),
                int(timeline.get("width", -1)),
                int(timeline.get("height", -1)),
            ],
            [frame_count, width, height],
        ),
    ]
    timeline_frames = timeline.get("frames", [])
    if len(timeline_frames) == frame_count:
        declared_file_hashes = [record["file_sha256"] for record in timeline_frames]
        actual_file_hashes = [
            sha256_file(product_root / "frames-repaired" / name) for name in names
        ]
        checks.append(
            exact_check(
                "C-X11.declared_file_hashes",
                declared_file_hashes,
                actual_file_hashes,
            )
        )
        declared_pixel_hashes = [record["pixel_sha256"] for record in timeline_frames]
        actual_pixel_hashes = [
            pngio.pixel_sha256_file(product_root / "frames-repaired" / name) for name in names
        ]
        checks.append(
            exact_check(
                "C-X11.declared_pixel_hashes",
                declared_pixel_hashes,
                actual_pixel_hashes,
            )
        )
    return checks


def _fraction_string(numerator: int, denominator: int) -> str:
    from math import gcd

    divisor = gcd(numerator, denominator) or 1
    return f"{numerator // divisor}/{denominator // divisor}"


def _probe(ffprobe: str, path: Path) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_streams",
                "-show_frames",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise AcceptanceError(f"ffprobe failed for {path.name}: {error}") from error
    if completed.returncode != 0:
        raise AcceptanceError(f"ffprobe failed for {path.name}: {completed.stderr.strip()}")
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise AcceptanceError(f"ffprobe returned invalid JSON for {path.name}") from error


def _decode_rgb(ffmpeg: str, path: Path) -> bytes:
    try:
        completed = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-xerror",
                "-nostdin",
                "-i",
                str(path),
                "-map",
                "0:v:0",
                "-vf",
                "scale=in_color_matrix=bt709:in_range=tv:out_range=full,format=rgb24",
                "-fps_mode",
                "passthrough",
                "-c:v",
                "rawvideo",
                "-threads",
                "1",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise AcceptanceError(f"ffmpeg decode failed for {path.name}: {error}") from error
    if completed.returncode != 0:
        raise AcceptanceError(
            f"ffmpeg decode failed for {path.name}: "
            f"{completed.stderr.decode(errors='replace').strip()}"
        )
    return completed.stdout


def _score_media(
    product_root: Path,
    repaired: Any,
    original: Any,
    width: int,
    height: int,
    frame_count: int,
    fps: int,
    ffmpeg: str,
    ffprobe: str,
) -> list[dict[str, Any]]:
    np = _numpy()
    checks: list[dict[str, Any]] = []
    for name, expected_width in (
        ("original.mp4", width),
        ("repaired.mp4", width),
        ("comparison.mp4", width * 2),
    ):
        path = product_root / name
        probe = _probe(ffprobe, path)
        streams = [item for item in probe.get("streams", []) if item.get("codec_type") == "video"]
        audio = [item for item in probe.get("streams", []) if item.get("codec_type") == "audio"]
        actual = {
            "video_streams": len(streams),
            "audio_streams": len(audio),
            "codec_name": streams[0].get("codec_name") if len(streams) == 1 else None,
            "pix_fmt": streams[0].get("pix_fmt") if len(streams) == 1 else None,
            "width": streams[0].get("width") if len(streams) == 1 else None,
            "height": streams[0].get("height") if len(streams) == 1 else None,
            "nb_frames": streams[0].get("nb_frames") if len(streams) == 1 else None,
        }
        expected = {
            "video_streams": 1,
            "audio_streams": 0,
            "codec_name": "h264",
            "pix_fmt": "yuv420p",
            "width": expected_width,
            "height": height,
            "nb_frames": str(frame_count),
        }
        checks.append(exact_check(f"C-X4.{name}", actual, expected))
        pts = [frame.get("best_effort_timestamp") for frame in probe.get("frames", [])]
        checks.append(
            exact_check(
                f"C-X4.pts.{name}",
                pts,
                list(range(frame_count)),
                reason="contiguous decoded PTS",
            )
        )
    decoded = _decode_rgb(ffmpeg, product_root / "repaired.mp4")
    expected_bytes = frame_count * height * width * 3
    if len(decoded) != expected_bytes:
        checks.append(
            exact_check(
                "C-X10.decoded_size",
                len(decoded),
                expected_bytes,
                reason="full RGB decode must return every frame",
            )
        )
        return checks
    frames = np.frombuffer(decoded, dtype=np.uint8).reshape(frame_count, height, width, 3)
    absolute = np.abs(frames.astype(np.int16) - repaired).mean(axis=(1, 2, 3))
    mean_mae = float(absolute.mean())
    mse = float(((frames.astype(np.float64) - repaired) ** 2).mean())
    psnr = None if mse == 0 else 20.0 * math.log10(255.0 / math.sqrt(mse))
    checks.append(
        measurement(
            "C-X10",
            mean_mae,
            level="E2",
            unit="DN",
            candidate_limit={"comparator": "<=", "value": 2.0},
            note="decoded repaired media versus published repaired frames",
        )
    )
    checks.append(
        measurement(
            "C-X10.psnr_db",
            psnr if psnr is not None else "infinite",
            level="E2",
            unit="dB",
            candidate_limit={"comparator": ">=", "value": 40.0},
            note="zero error reports infinite PSNR",
        )
    )
    original_decoded = _decode_rgb(ffmpeg, product_root / "original.mp4")
    if len(original_decoded) == expected_bytes:
        original_mae = float(
            np.abs(
                np.frombuffer(original_decoded, dtype=np.uint8)
                .reshape(frame_count, height, width, 3)
                .astype(np.int16)
                - original
            ).mean()
        )
        checks.append(
            measurement(
                "C-X10.original_mae_dn",
                original_mae,
                level="E2",
                unit="DN",
                note="decoded original media versus fixture input frames",
            )
        )
    return checks

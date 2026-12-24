"""Temporal donor selection and conservative frame repair.

The selector consumes only the decoded degraded frames, the C-owned
authorization, and an optional validated hint plan.  A hint can remove donor
candidates or supply an integer sampling offset; it cannot authorize a write.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import groupby

import numpy as np

from .config import RepairConfig
from .hints import MotionHintPlan
from .regions import RepairAuthorization

REPAIR_PROFILE = "svm-c7-temporal-donor-selection@0.1"


@dataclass(frozen=True, slots=True)
class PhotometricResult:
    frames: np.ndarray
    usable: tuple[np.ndarray, ...]
    reliable: tuple[bool, ...]
    reports: tuple[dict, ...]


@dataclass(frozen=True, slots=True)
class DonorConsensus:
    chosen: np.ndarray
    supported: np.ndarray
    available_count: np.ndarray
    agreeing_count: np.ndarray
    used_donor: np.ndarray
    hint_excluded_pixels: int = 0


@dataclass(frozen=True, slots=True)
class RepairOutcome:
    frames: np.ndarray
    reports: tuple[dict, ...]
    photometric_reports: tuple[dict, ...]
    donor_candidates: tuple[tuple[int, ...], ...]
    hint_guided: bool
    hint_excluded_pixels: int
    hint_aligned_donor_pairs: int
    requested_pixels: int
    resolved_pixels: int
    changed_pixels: int
    unresolved_pixels: int


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    height, width = mask.shape
    padded = np.pad(mask, radius, mode="constant")
    result = np.zeros_like(mask)
    for dy in range(2 * radius + 1):
        for dx in range(2 * radius + 1):
            result |= padded[dy : dy + height, dx : dx + width]
    return result


def _local_range(image: np.ndarray) -> np.ndarray:
    padded = np.pad(image, ((1, 1), (1, 1), (0, 0)), mode="edge")
    height, width, channels = image.shape
    maximum = np.zeros_like(image)
    minimum = np.full_like(image, 255)
    for dy in range(3):
        for dx in range(3):
            window = padded[dy : dy + height, dx : dx + width]
            maximum = np.maximum(maximum, window)
            minimum = np.minimum(minimum, window)
    return np.max(maximum.astype(np.int16) - minimum.astype(np.int16), axis=2)


def _component_count(mask: np.ndarray, limit: int = 2) -> int:
    remaining = mask.copy()
    count = 0
    height, width = remaining.shape
    while remaining.any():
        count += 1
        if count >= limit:
            return count
        seed = np.argwhere(remaining)[0]
        stack = [(int(seed[0]), int(seed[1]))]
        remaining[stack[0]] = False
        while stack:
            y, x = stack.pop()
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < height and 0 <= nx < width and remaining[ny, nx]:
                    remaining[ny, nx] = False
                    stack.append((ny, nx))
    return count


def _photometric(
    frames: np.ndarray, authorization: RepairAuthorization, config: RepairConfig
) -> PhotometricResult:
    region = authorization.region
    normalized = frames.copy()
    shape = frames.shape[1:3]
    usable = tuple(np.ones(shape, dtype=bool) for _ in range(frames.shape[0]))
    reliable = tuple(False for _ in range(frames.shape[0]))
    reports: list[dict] = []
    if not config.photometric_enabled:
        reliable = tuple(True for _ in range(frames.shape[0]))
        for index in range(frames.shape[0]):
            reports.append(
                {
                    "frame": index,
                    "status": "disabled",
                    "reason": "photometric_stage_disabled",
                    "offset_dn": [0, 0, 0],
                    "stable_pixels": 0,
                    "stable_residual_p95_dn": None,
                    "normalized_roi_changed_pixels": 0,
                    "written_changed_pixels": 0,
                }
            )
        return PhotometricResult(normalized, usable, reliable, tuple(reports))

    stable = region.stable & ~region.roi
    samples = frames[:, stable].astype(np.int16)
    if samples.shape[1] == 0:
        return PhotometricResult(normalized, usable, reliable, tuple(reports))
    reference = np.median(samples, axis=0)
    unclipped = np.all((samples > 0) & (samples < 255), axis=2)
    offsets: list[int] = []
    reliable_list = [False] * frames.shape[0]
    usable_list = [np.ones(shape, dtype=bool) for _ in range(frames.shape[0])]
    for index, frame in enumerate(frames):
        report = {
            "frame": index,
            "status": "refused",
            "reason": None,
            "offset_dn": None,
            "stable_pixels": 0,
            "stable_residual_p95_dn": None,
            "normalized_roi_changed_pixels": 0,
            "written_changed_pixels": 0,
        }
        reports.append(report)
        valid = unclipped[index]
        stable_count = int(np.count_nonzero(valid))
        report["stable_pixels"] = stable_count
        if len(frames) < config.photometric_stable_min_frames:
            report["reason"] = "insufficient_stable_frames"
            continue
        if stable_count < config.photometric_stable_min_pixels:
            report["reason"] = "insufficient_stable_patch_support"
            continue
        differences = samples[index][valid] - reference[valid]
        offset = np.rint(np.median(differences, axis=0)).astype(np.int16)
        residual = np.max(np.abs(differences - offset), axis=1)
        residual_p95 = float(np.percentile(residual, 95))
        luma_offset = float(offset @ np.array([0.2126, 0.7152, 0.0722]))
        report["offset_dn"] = [int(value) for value in offset]
        report["stable_residual_p95_dn"] = residual_p95
        if np.any(np.abs(offset) > config.photometric_max_abs_channel_offset):
            report["reason"] = "channel_offset_out_of_range"
            continue
        if abs(luma_offset) > config.photometric_max_abs_luma_offset:
            report["reason"] = "luma_offset_out_of_range"
            continue
        if residual_p95 > config.photometric_stable_max_residual_p95_dn:
            report["reason"] = "non_additive_or_unstable_patch"
            continue
        corrected = frame.astype(np.int16) - offset
        safe = np.all(
            (frame > 0) & (frame < 255) & (corrected >= 0) & (corrected <= 255),
            axis=2,
        )
        corrected_region = safe & region.roi
        normalized[index][corrected_region] = corrected[corrected_region]
        usable_list[index] = safe
        reliable_list[index] = True
        offsets.append(int(np.sign(round(luma_offset))))
        report["status"] = "applied" if np.any(offset) else "unchanged"
        normalized_difference = np.any(normalized[index] != frame, axis=2) & region.roi
        report["normalized_roi_changed_pixels"] = int(np.count_nonzero(normalized_difference))

    sustained = any(
        sign and len(list(run)) > config.photometric_max_same_sign_run
        for sign, run in groupby(offsets)
    )
    if sustained:
        normalized = frames.copy()
        reliable_list = [False] * frames.shape[0]
        usable_list = [np.ones(shape, dtype=bool) for _ in range(frames.shape[0])]
        for report in reports:
            if report["status"] != "refused":
                report.update(
                    status="refused",
                    reason="sustained_brightness_change",
                    normalized_roi_changed_pixels=0,
                    written_changed_pixels=0,
                )
    return PhotometricResult(
        frames=normalized,
        usable=tuple(usable_list),
        reliable=tuple(reliable_list),
        reports=tuple(reports),
    )


def _subject_cover(
    plan: MotionHintPlan, donor_index: int, height: int, width: int
) -> np.ndarray | None:
    rects = plan.subject_rects.get(donor_index)
    if not rects:
        return None
    cover = np.zeros((height, width), dtype=bool)
    for x0, y0, x1, y1 in rects:
        cover[y0:y1, x0:x1] = True
    return cover


def _consensus(
    frames: np.ndarray,
    pixels_xy: tuple[np.ndarray, np.ndarray],
    donor_specs: tuple[tuple[int, int, int], ...],
    donor_valid: tuple[np.ndarray, ...],
    plan: MotionHintPlan,
    config: RepairConfig,
) -> DonorConsensus:
    ys, xs = pixels_xy
    count = len(ys)
    donor_count = len(donor_specs)
    samples = np.zeros((donor_count, count, 3), dtype=np.int16)
    available = np.zeros((donor_count, count), dtype=bool)
    hint_excluded = 0
    height, width = frames.shape[1:3]
    for slot, (donor_index, dx, dy) in enumerate(donor_specs):
        sy = ys + dy
        sx = xs + dx
        inside = (sy >= 0) & (sy < height) & (sx >= 0) & (sx < width)
        if not inside.any():
            continue
        sampled = frames[donor_index][sy[inside], sx[inside]]
        samples[slot, inside] = sampled
        valid = np.zeros(count, dtype=bool)
        valid[inside] = donor_valid[donor_index][sy[inside], sx[inside]]
        if plan.usable:
            cover = _subject_cover(plan, donor_index, height, width)
            if cover is not None:
                covered = cover[sy[inside], sx[inside]]
                hint_excluded += int(np.count_nonzero(valid[inside] & covered))
                valid[inside] &= ~covered
        available[slot] = valid
    if donor_count == 0:
        empty = np.zeros(count, dtype=bool)
        return DonorConsensus(
            chosen=np.zeros((count, 3), dtype=np.int16),
            supported=empty,
            available_count=empty.astype(np.int16),
            agreeing_count=empty.astype(np.int16),
            used_donor=np.full(count, -1, dtype=np.int16),
            hint_excluded_pixels=0,
        )
    masked = np.ma.array(
        samples,
        mask=np.broadcast_to(~available[..., None], samples.shape),
    )
    median = np.asarray(np.ma.median(masked, axis=0).filled(0), dtype=np.int16)
    distance = np.max(np.abs(samples - median[None]), axis=2)
    agrees = available & (distance <= config.donor_tolerance_dn)
    agreeing_count = np.count_nonzero(agrees, axis=0)
    available_count = np.count_nonzero(available, axis=0)
    supported = (agreeing_count >= config.minimum_observations) & (
        agreeing_count * 2 > available_count
    )
    best = np.argmin(np.where(agrees, distance, 257), axis=0)
    chosen = samples[best, np.arange(count)]
    used = np.where(supported, best, -1)
    return DonorConsensus(
        chosen=chosen,
        supported=supported,
        available_count=available_count.astype(np.int16),
        agreeing_count=agreeing_count.astype(np.int16),
        used_donor=used.astype(np.int16),
        hint_excluded_pixels=hint_excluded,
    )


def _donor_specs(
    frame_index: int,
    frame_count: int,
    plan: MotionHintPlan,
    reliable: tuple[bool, ...],
    config: RepairConfig,
) -> tuple[tuple[int, int, int], ...]:
    specs: list[tuple[int, int, int]] = []
    for donor in range(
        max(0, frame_index - config.window_radius),
        min(frame_count, frame_index + config.window_radius + 1),
    ):
        if donor == frame_index or not reliable[donor]:
            continue
        if plan.frame_excluded(donor):
            continue
        offset = plan.sample_offset(donor, frame_index)
        if offset is None:
            continue
        specs.append((donor, offset[0], offset[1]))
    return tuple(specs)


def _reason_counts(reasons: list[str]) -> dict[str, int]:
    return dict(Counter(reasons))


def repair_frames(
    frames: np.ndarray,
    authorization: RepairAuthorization,
    plan: MotionHintPlan,
    config: RepairConfig,
) -> RepairOutcome:
    """Return repaired frames and deterministic per-frame diagnostics."""

    if frames.dtype != np.uint8 or frames.ndim != 4 or frames.shape[3] != 3:
        raise ValueError("frames must be an RGB8 (T, H, W, 3) uint8 sequence")
    region = authorization.region
    if frames.shape[0] != region.frame_count or frames.shape[1:3] != (region.height, region.width):
        raise ValueError("frames do not match the authorized dimensions")
    photometric = _photometric(frames, authorization, config)
    photometric_reports = [dict(report) for report in photometric.reports]
    normalized = photometric.frames
    output = frames.copy()
    if config.photometric_enabled:
        for index in range(frames.shape[0]):
            if photometric.reliable[index]:
                output[index][region.photometric] = normalized[index][region.photometric]
    local_ranges = {index: _local_range(normalized[index]) for index in range(frames.shape[0])}
    donor_candidates: list[tuple[int, ...]] = []
    reports: list[dict] = []
    requested_total = resolved_total = changed_total = 0
    hint_excluded_total = 0
    aligned_pairs_total = 0

    for index in range(frames.shape[0]):
        requested = region.repair_mask(index)
        ghost_requested = region.ghost[index]
        defect_requested = region.defect[index]
        specs = _donor_specs(index, frames.shape[0], plan, photometric.reliable, config)
        donor_candidates.append(tuple(spec[0] for spec in specs))
        aligned_pairs = sum(1 for _, dx, dy in specs if dx or dy)
        aligned_pairs_total += aligned_pairs
        report: dict = {
            "frame": index,
            "status": "UNCHANGED",
            "requested_pixels": 0,
            "resolved_pixels": 0,
            "changed_pixels": 0,
            "unresolved_pixels": 0,
            "unresolved_reasons": {},
            "donor_candidates": [spec[0] for spec in specs],
            "aligned_donor_pairs": aligned_pairs,
            "ghost": {"requested_pixels": 0, "resolved_pixels": 0, "changed_pixels": 0},
            "defect": {"requested_pixels": 0, "resolved_pixels": 0, "changed_pixels": 0},
            "photometric_fit_reliable": photometric.reliable[index],
        }
        frame_requested = int(np.count_nonzero(requested))
        frame_resolved = 0
        frame_reasons: list[str] = []

        if photometric.reliable[index]:
            if ghost_requested.any():
                ys, xs = np.nonzero(ghost_requested)
                consensus = _consensus(
                    normalized, (ys, xs), specs, region.donor_valid, plan, config
                )
                hint_excluded_total += consensus.hint_excluded_pixels
                current = normalized[index][ys, xs].astype(np.int16)
                residual = np.max(np.abs(current - consensus.chosen), axis=1)
                local = local_ranges[index][ys, xs]
                resolved = consensus.supported & (
                    (residual == 0)
                    | (
                        (residual <= config.ghost_max_residual_dn)
                        & (local <= config.ghost_max_local_range_dn)
                    )
                )
                changed = resolved & (residual != 0)
                output[index][ys[resolved], xs[resolved]] = consensus.chosen[resolved]
                report["ghost"] = {
                    "requested_pixels": int(ghost_requested.sum()),
                    "resolved_pixels": int(resolved.sum()),
                    "changed_pixels": int(changed.sum()),
                }
                frame_resolved += int(resolved.sum())
                frame_reasons.extend(
                    ["insufficient_stationary_donors"] * int((~consensus.supported).sum())
                )
                frame_reasons.extend(
                    ["strong_edge_large_residual_or_clipping"]
                    * int((consensus.supported & ~resolved).sum())
                )
            if defect_requested.any():
                ys, xs = np.nonzero(defect_requested)
                defect_report = {
                    "requested_pixels": int(defect_requested.sum()),
                    "resolved_pixels": 0,
                    "changed_pixels": 0,
                }
                report["defect"] = defect_report
                if len(ys) > 256:
                    frame_reasons.extend(["mask_too_large"] * len(ys))
                elif (
                    ys.min() < config.defect_context_radius_px
                    or xs.min() < config.defect_context_radius_px
                    or ys.max() >= region.height - config.defect_context_radius_px
                    or xs.max() >= region.width - config.defect_context_radius_px
                ):
                    frame_reasons.extend(["mask_near_border"] * len(ys))
                elif _component_count(defect_requested) != 1:
                    frame_reasons.extend(["multiple_defect_components"] * len(ys))
                else:
                    context = (
                        _dilate(defect_requested, config.defect_context_radius_px)
                        & region.roi
                        & ~ghost_requested
                        & ~defect_requested
                        & region.donor_valid[index]
                    )
                    context_y, context_x = np.nonzero(context)
                    context_ok = True
                    if len(context_y) < config.defect_min_context_pixels:
                        context_ok = False
                    else:
                        context_consensus = _consensus(
                            normalized,
                            (context_y, context_x),
                            specs,
                            region.donor_valid,
                            plan,
                            config,
                        )
                        hint_excluded_total += context_consensus.hint_excluded_pixels
                        current_context = normalized[index][context_y, context_x].astype(np.int16)
                        context_distance = np.max(
                            np.abs(current_context - context_consensus.chosen), axis=1
                        )
                        static_context = context_consensus.supported & (
                            context_distance <= config.donor_tolerance_dn
                        )
                        matching = int(static_context.sum())
                        if matching < config.defect_min_context_pixels or (
                            matching < config.defect_min_context_fraction * len(context_y)
                        ):
                            context_ok = False
                    if not context_ok:
                        frame_reasons.extend(["surroundings_not_verified_static"] * len(ys))
                    else:
                        consensus = _consensus(
                            normalized, (ys, xs), specs, region.donor_valid, plan, config
                        )
                        hint_excluded_total += consensus.hint_excluded_pixels
                        resolved = consensus.supported
                        current = normalized[index][ys, xs].astype(np.int16)
                        changed = resolved & np.any(current != consensus.chosen, axis=1)
                        output[index][ys[resolved], xs[resolved]] = consensus.chosen[resolved]
                        defect_report.update(
                            resolved_pixels=int(resolved.sum()),
                            changed_pixels=int(changed.sum()),
                        )
                        frame_resolved += int(resolved.sum())
                        frame_reasons.extend(
                            ["insufficient_stationary_donors"] * int((~consensus.supported).sum())
                        )
        else:
            frame_reasons.extend(["photometric_fit_unreliable"] * frame_requested)

        changed_mask = np.any(output[index] != frames[index], axis=2)
        changed_in_roi = int(np.count_nonzero(changed_mask & region.roi))
        roi_pixels = int(np.count_nonzero(region.roi))
        guard = roi_pixels > 0 and changed_in_roi > float(config.max_changed_fraction) * roi_pixels
        if guard:
            output[index] = frames[index]
            frame_resolved = 0
            frame_reasons = ["changed_fraction_exceeded"] * frame_requested
            report["ghost"].update(resolved_pixels=0, changed_pixels=0)
            report["defect"].update(resolved_pixels=0, changed_pixels=0)
            report["changed_fraction_guard"] = True
        else:
            report["changed_fraction_guard"] = False

        unresolved = frame_requested - frame_resolved
        changed_mask = np.any(output[index] != frames[index], axis=2)
        changed_pixels = int(np.count_nonzero(changed_mask))
        photometric_reports[index]["written_changed_pixels"] = int(
            np.count_nonzero(changed_mask & region.photometric)
        )
        if unresolved:
            status = "UNRESOLVED"
        elif changed_pixels:
            status = "REPAIRED" if frame_requested else "ADJUSTED"
        else:
            status = "UNCHANGED"
        report.update(
            status=status,
            requested_pixels=frame_requested,
            resolved_pixels=frame_resolved,
            changed_pixels=changed_pixels,
            unresolved_pixels=unresolved,
            unresolved_reasons=_reason_counts(frame_reasons),
        )
        reports.append(report)
        requested_total += frame_requested
        resolved_total += frame_resolved
        changed_total += changed_pixels

    return RepairOutcome(
        frames=output,
        reports=tuple(reports),
        photometric_reports=tuple(photometric_reports),
        donor_candidates=tuple(donor_candidates),
        hint_guided=plan.usable,
        hint_excluded_pixels=hint_excluded_total,
        hint_aligned_donor_pairs=aligned_pairs_total,
        requested_pixels=requested_total,
        resolved_pixels=resolved_total,
        changed_pixels=changed_total,
        unresolved_pixels=requested_total - resolved_total,
    )

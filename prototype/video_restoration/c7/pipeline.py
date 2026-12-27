"""C7 restoration pipeline: input -> authorization -> repair -> result/export.

The pipeline is a C-owned vertical slice.  It reads a controlled RGB8 PNG frame
bundle, explicit masks, versioned configuration, and an optional mock hint
sidecar.  It never reads an SVM Document, Domain A/B artifacts, clean frames, or
offline scoring data.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

from ..sequence import load_sequence, save_sequence
from .config import load_config
from .donors import RepairOutcome, repair_frames
from .hints import load_motion_hint
from .media7 import Media7Error, export_media
from .regions import (
    AuthorizationError,
    RepairAuthorization,
    authorize,
    load_mask_bundle,
)
from .util import (
    digest_array,
    digest_bytes,
    digest_file,
    digest_json,
    fraction_record,
    fraction_text,
    frame_names,
    parse_evidence,
    read_fraction,
    write_json,
)

C7_PROFILE = "svm-c7-video-restoration@0.1"
CONTRACT_VERSION = "c-video-repair-contract@0.1"
DRAFT_REVISION = "C7-001"
ALGORITHM_ID = "svm-c7-temporal-donor-selection@0.1"
METRICS_PROFILE = "svm-c7-before-after-metrics@0.1"
EXPORT_PROFILE = "svm-c7-video-export@0.1"
REPO_ROOT = Path(__file__).resolve().parents[3]


class RunError(ValueError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


@dataclass(frozen=True, slots=True)
class InputBundle:
    root: Path
    manifest: dict
    manifest_bytes: bytes
    frames: np.ndarray
    records: list[dict]
    clip_id: str
    width: int
    height: int
    frame_count: int
    fps: Fraction
    ticks_per_second: int
    frame_ticks: tuple[int, ...]
    bundle_digest: str

    @property
    def manifest_sha256(self) -> str:
        return digest_bytes(self.manifest_bytes)


@dataclass(frozen=True, slots=True)
class RunResult:
    output: Path
    manifest: dict
    exit_code: int


def _manifest_projection(manifest: dict, frame_records: list[dict]) -> dict:
    return {
        "contract_version": manifest.get("contract_version"),
        "draft_revision": manifest.get("draft_revision"),
        "profile_id": manifest.get("profile_id"),
        "width": manifest.get("width"),
        "height": manifest.get("height"),
        "pixel_format": manifest.get("pixel_format"),
        "color_space": manifest.get("color_space"),
        "frame_count": manifest.get("frame_count"),
        "fps": manifest.get("fps"),
        "timebase_ticks_per_second": manifest.get("timebase_ticks_per_second"),
        "frame_ticks": manifest.get("frame_ticks"),
        "duration_seconds": manifest.get("duration_seconds"),
        "endpoint_rule": manifest.get("endpoint_rule"),
        "frames": [
            {
                "index": record["index"],
                "file_sha256": record["file_sha256"],
                "pixel_sha256": record["pixel_sha256"],
            }
            for record in frame_records
        ],
    }


def load_input_bundle(directory: Path) -> InputBundle:
    manifest_path = directory / "video-manifest.json"
    if not manifest_path.is_file():
        raise RunError("input bundle is missing video-manifest.json")
    manifest_data = manifest_path.read_bytes()
    try:
        manifest = parse_evidence(manifest_data)
    except (ValueError, RecursionError) as error:
        raise RunError(f"video-manifest.json is invalid: {error}") from error
    if not isinstance(manifest, dict):
        raise RunError("video-manifest.json must be an object")
    if manifest.get("contract_version") != CONTRACT_VERSION:
        raise RunError("unsupported input contract version")
    width = manifest.get("width")
    height = manifest.get("height")
    frame_count = manifest.get("frame_count")
    ticks_per_second = manifest.get("timebase_ticks_per_second")
    if not all(
        isinstance(value, int) and not isinstance(value, bool)
        for value in (width, height, frame_count, ticks_per_second)
    ):
        raise RunError("input dimensions, frame count, and timebase must be integers")
    if width <= 0 or height <= 0 or frame_count <= 0 or ticks_per_second <= 0:
        raise RunError("input dimensions, frame count, and timebase must be positive")
    if manifest.get("pixel_format") != "RGB8":
        raise RunError("input pixel_format must be RGB8")
    if manifest.get("color_space") != "sRGB":
        raise RunError("input color_space must be sRGB")
    if manifest.get("endpoint_rule") != "left-closed-right-open":
        raise RunError("input endpoint_rule must be left-closed-right-open")
    if manifest.get("clean_reference_in_input") not in (False, None):
        raise RunError("input bundle must not contain a clean reference")
    try:
        fps = read_fraction(manifest.get("fps"), "fps")
    except ValueError as error:
        raise RunError(f"invalid fps/PTS declaration: {error}") from error
    if fps <= 0:
        raise RunError("fps must be positive")
    try:
        duration = read_fraction(manifest.get("duration_seconds"), "duration_seconds")
    except ValueError as error:
        raise RunError(str(error)) from error
    if duration != frame_count / fps:
        raise RunError("duration_seconds must equal frame_count / fps")
    frame_ticks_value = manifest.get("frame_ticks")
    if (
        not isinstance(frame_ticks_value, list)
        or len(frame_ticks_value) != frame_count
        or not all(
            isinstance(value, int) and not isinstance(value, bool) and value >= 0
            for value in frame_ticks_value
        )
        or any(
            current <= previous
            for previous, current in zip(frame_ticks_value, frame_ticks_value[1:], strict=False)
        )
    ):
        raise RunError("frame_ticks must be strictly increasing nonnegative integers")
    for index, tick in enumerate(frame_ticks_value):
        if Fraction(tick, 1) / Fraction(ticks_per_second, 1) != Fraction(index, 1) / fps:
            raise RunError("frame_ticks do not match the fps presentation timeline")
    names = frame_names(frame_count)
    frames, decoded_records = load_sequence(
        directory / "frames",
        width=width,
        height=height,
        names=names,
    )
    manifest_frames = manifest.get("frames")
    if not isinstance(manifest_frames, list) or len(manifest_frames) != frame_count:
        raise RunError("video-manifest frames must list every frame")
    records: list[dict] = []
    for index, (entry, decoded) in enumerate(zip(manifest_frames, decoded_records, strict=True)):
        if (
            not isinstance(entry, dict)
            or type(entry.get("index")) is not int
            or entry["index"] != index
        ):
            raise RunError("video-manifest frame indices must be ordered 0..N-1")
        expected_file = f"frames/{names[index]}"
        if entry.get("file") not in (expected_file, names[index]):
            raise RunError("video-manifest frame file does not match the canonical name")
        if entry.get("file_sha256") != decoded["sha256"]:
            raise RunError(f"frame {index}: file SHA-256 does not match the manifest")
        if entry.get("pixel_sha256") != decoded["pixel_sha256"]:
            raise RunError(f"frame {index}: pixel SHA-256 does not match the manifest")
        records.append(
            {
                "index": index,
                "file": expected_file,
                "file_sha256": decoded["sha256"],
                "pixel_sha256": decoded["pixel_sha256"],
                "presentation_pts": fraction_text(index * fps.denominator, fps.numerator),
            }
        )
    projection = _manifest_projection(manifest, records)
    bundle_digest = digest_json(projection)
    if manifest.get("bundle_digest") not in (None, bundle_digest):
        raise RunError("input bundle_digest does not match its canonical projection")
    clip_id = manifest.get("clip_id")
    if not isinstance(clip_id, str) or not clip_id:
        raise RunError("input clip_id must be a nonempty string")
    return InputBundle(
        root=directory,
        manifest=manifest,
        manifest_bytes=manifest_data,
        frames=frames,
        records=records,
        clip_id=clip_id,
        width=width,
        height=height,
        frame_count=frame_count,
        fps=fps,
        ticks_per_second=ticks_per_second,
        frame_ticks=tuple(frame_ticks_value),
        bundle_digest=bundle_digest,
    )


def _load_mask_manifest(directory: Path, bundle: InputBundle) -> tuple[int, dict, bytes]:
    path = directory / "mask-manifest.json"
    if not path.is_file():
        raise RunError("mask bundle is missing mask-manifest.json")
    data = path.read_bytes()
    try:
        manifest = parse_evidence(data)
    except (ValueError, RecursionError) as error:
        raise RunError(f"mask-manifest.json is invalid: {error}") from error
    if not isinstance(manifest, dict):
        raise RunError("mask-manifest.json must be an object")
    if manifest.get("contract_version") != CONTRACT_VERSION:
        raise RunError("unsupported mask contract version")
    if manifest.get("width") != bundle.width or manifest.get("height") != bundle.height:
        raise RunError("mask dimensions do not match the input bundle")
    if manifest.get("frame_count") != bundle.frame_count:
        raise RunError("mask frame count does not match the input bundle")
    if manifest.get("mask_semantics") != "255=role-active,0=role-inactive":
        raise RunError("unsupported mask semantics")
    feather = manifest.get("feather_px")
    if not isinstance(feather, int) or isinstance(feather, bool) or not 0 <= feather <= 8:
        raise RunError("mask feather_px must be an integer within [0, 8]")
    roi = manifest.get("repair_roi")
    if (
        not isinstance(roi, list)
        or len(roi) != 4
        or not all(isinstance(value, int) and not isinstance(value, bool) for value in roi)
    ):
        raise RunError("mask repair_roi must be a four-integer list")
    return feather, manifest, data


def _fingerprint_tree(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): digest_file(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def _git_sha() -> str | None:
    try:
        process = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if process.returncode:
        return None
    value = process.stdout.decode(errors="replace").strip()
    return value or None


def _implementation_record() -> dict:
    package = Path(__file__).resolve().parent
    files = {
        path.name: digest_file(path) for path in sorted(package.glob("*.py")) if path.is_file()
    }
    return {
        "package": "prototype.video_restoration.c7",
        "files_sha256": files,
        "code_sha": _git_sha(),
    }


def _timing_record(bundle: InputBundle) -> dict:
    return {
        "frame_count": bundle.frame_count,
        "fps": fraction_record(bundle.fps.numerator, bundle.fps.denominator),
        "timebase_ticks_per_second": bundle.ticks_per_second,
        "frame_ticks": list(bundle.frame_ticks),
        "presentation_pts": [
            fraction_text(index * bundle.fps.denominator, bundle.fps.numerator)
            for index in range(bundle.frame_count)
        ],
        "duration_seconds": fraction_text(
            bundle.frame_count * bundle.fps.denominator, bundle.fps.numerator
        ),
        "endpoint_rule": "left-closed-right-open",
    }


def _before_after_metrics(
    bundle: InputBundle,
    authorization: RepairAuthorization,
    outcome: RepairOutcome,
) -> dict:
    region = authorization.region
    input_frames = bundle.frames
    repaired = outcome.frames
    changed = np.any(input_frames != repaired, axis=3)
    authorized = np.stack([authorization.write_mask(index) for index in range(bundle.frame_count)])
    stable = region.stable
    before_delta = np.abs(
        input_frames[1:, stable].astype(np.int16) - input_frames[:-1, stable].astype(np.int16)
    )
    after_delta = np.abs(
        repaired[1:, stable].astype(np.int16) - repaired[:-1, stable].astype(np.int16)
    )
    photometric = region.photometric
    before_photometric_delta = np.abs(
        input_frames[1:, photometric].astype(np.int16)
        - input_frames[:-1, photometric].astype(np.int16)
    )
    after_photometric_delta = np.abs(
        repaired[1:, photometric].astype(np.int16) - repaired[:-1, photometric].astype(np.int16)
    )
    defect = np.stack(region.defect)
    ghost = np.stack(region.ghost)
    photometric_stack = np.broadcast_to(region.photometric, changed.shape)
    return {
        "profile": METRICS_PROFILE,
        "before_after": {
            "full_frame_changed_pixels": int(np.count_nonzero(changed)),
            "roi_changed_pixels": int(np.count_nonzero(changed & region.roi)),
            "authorized_changed_pixels": int(np.count_nonzero(changed & authorized)),
            "outside_authorized_changed_pixels": int(np.count_nonzero(changed & ~authorized)),
            "defect_changed_pixels": int(np.count_nonzero(changed & defect)),
            "ghost_changed_pixels": int(np.count_nonzero(changed & ghost)),
            "photometric_changed_pixels": int(np.count_nonzero(changed & photometric_stack)),
            "stable_region_frame_mae_dn": {
                "before": float(before_delta.mean()) if before_delta.size else 0.0,
                "after": float(after_delta.mean()) if after_delta.size else 0.0,
            },
            "photometric_region_frame_mae_dn": {
                "before": float(before_photometric_delta.mean())
                if before_photometric_delta.size
                else 0.0,
                "after": float(after_photometric_delta.mean())
                if after_photometric_delta.size
                else 0.0,
            },
        },
        "repair": {
            "requested_pixels": outcome.requested_pixels,
            "resolved_pixels": outcome.resolved_pixels,
            "unresolved_pixels": outcome.unresolved_pixels,
            "changed_pixels": outcome.changed_pixels,
        },
        "per_frame": [
            {
                "index": index,
                "status": report["status"],
                "requested_pixels": report["requested_pixels"],
                "resolved_pixels": report["resolved_pixels"],
                "changed_pixels": report["changed_pixels"],
                "unresolved_pixels": report["unresolved_pixels"],
                "unresolved_reasons": report["unresolved_reasons"],
            }
            for index, report in enumerate(outcome.reports)
        ],
    }


def _write_previews(
    output: Path,
    bundle: InputBundle,
    outcome: RepairOutcome,
) -> dict:
    scores = [(report["changed_pixels"], -index) for index, report in enumerate(outcome.reports)]
    index = max(scores)[1] * -1
    tick = bundle.frame_ticks[index]
    before = bundle.frames[index]
    after = outcome.frames[index]
    comparison = np.concatenate((before, after), axis=1)
    names = {
        "before": f"preview-before-tick-{tick:04d}.png",
        "after": f"preview-after-tick-{tick:04d}.png",
        "comparison": f"preview-comparison-tick-{tick:04d}.png",
    }
    for name, image in (
        (names["before"], before),
        (names["after"], after),
        (names["comparison"], comparison),
    ):
        Image.fromarray(image).save(output / name, compress_level=6)
    report = outcome.reports[index]
    return {
        "tick": tick,
        "frame_index": index,
        "before": names["before"],
        "after": names["after"],
        "comparison": names["comparison"],
        "comparison_layout": "left-before-right-after",
        "defect_pixels": report["defect"]["requested_pixels"],
        "ghost_pixels": report["ghost"]["requested_pixels"],
        "changed_pixels": report["changed_pixels"],
    }


def _frame_records(
    bundle: InputBundle,
    outcome: RepairOutcome,
    photometric_reports: tuple[dict, ...],
) -> list[dict]:
    records = []
    for index, report in enumerate(outcome.reports):
        records.append(
            {
                "index": index,
                "tick": bundle.frame_ticks[index],
                "presentation_pts": fraction_text(
                    index * bundle.fps.denominator, bundle.fps.numerator
                ),
                "presentation_pts_record": fraction_record(
                    index * bundle.fps.denominator, bundle.fps.numerator
                ),
                "input_file": f"frames-original/{index:06d}.png",
                "output_file": f"frames-repaired/{index:06d}.png",
                "input_pixel_sha256": digest_array(bundle.frames[index]),
                "output_pixel_sha256": digest_array(outcome.frames[index]),
                "status": report["status"],
                "requested_pixels": report["requested_pixels"],
                "resolved_pixels": report["resolved_pixels"],
                "changed_pixels": report["changed_pixels"],
                "unresolved_pixels": report["unresolved_pixels"],
                "unresolved_reasons": report["unresolved_reasons"],
                "donor_candidates": report["donor_candidates"],
                "photometric": photometric_reports[index],
            }
        )
    return records


def _export_manifest(
    bundle: InputBundle,
    run_id: str,
    media: dict,
    error: str | None = None,
) -> dict:
    timing = _timing_record(bundle)
    return {
        "profile": EXPORT_PROFILE,
        "run_id": run_id,
        "status": media.get("status", "FAILED"),
        "error": error,
        "source": {
            "clip_id": bundle.clip_id,
            "width": bundle.width,
            "height": bundle.height,
            **timing,
        },
        "videos": media.get("files", {}),
        "comparison_layout": "left-before-right-after",
        "decode_verification": {
            "all_frames_decoded": media.get("status") == "VERIFIED",
            "decoded_frames": {
                name: value["verification"]["decoded_frames"]
                for name, value in media.get("files", {}).items()
            },
            "decoded_pts": {
                name: value["verification"]["decoded_pts"]
                for name, value in media.get("files", {}).items()
            },
        },
        "flags": {
            "scenario_kind": bundle.manifest.get("scenario_kind", "controlled-synthetic"),
            "real_video": False,
            "generalization_claimed": False,
        },
    }


def run_pipeline(
    *,
    input_dir: Path,
    mask_dir: Path,
    config_path: Path,
    output_dir: Path,
    hint_path: Path | None = None,
    ffmpeg: str | None = None,
    export: bool = True,
) -> RunResult:
    """Run one C7 restoration and publish a self-contained result directory."""

    input_dir = input_dir.resolve()
    mask_dir = mask_dir.resolve()
    output_dir = output_dir.resolve()
    config_path = config_path.resolve()
    hint_path = hint_path.resolve() if hint_path is not None else None
    if output_dir.exists():
        raise RunError(f"output directory already exists: {output_dir.name}")
    for source in (input_dir, mask_dir):
        if output_dir.is_relative_to(source):
            raise RunError("output must be outside the input and mask directories")
    if hint_path is not None and output_dir == hint_path:
        raise RunError("output must not replace the hint sidecar")

    # Include even extra files in the before/after tree comparison. Separately
    # bind the bytes actually decoded so a transient swap cannot pass this check.
    initial_input = _fingerprint_tree(input_dir)
    initial_masks = _fingerprint_tree(mask_dir)
    bundle = load_input_bundle(input_dir)
    if bundle.fps.denominator != 1:
        raise RunError("C7 media export currently requires an integer fps")
    config = load_config(config_path)
    mask_feather, mask_manifest, mask_bytes = _load_mask_manifest(mask_dir, bundle)
    region, mask_records = load_mask_bundle(
        mask_dir,
        width=bundle.width,
        height=bundle.height,
        frame_count=bundle.frame_count,
        feather_px=mask_feather,
        manifest=mask_manifest,
    )
    manifest_roi = tuple(mask_manifest["repair_roi"])
    if manifest_roi != region.roi_xyxy:
        raise RunError("mask manifest repair_roi does not match the roi mask")
    authorization = authorize(region, config_digest=config.digest)
    hint_manifest = {
        "clip_id": bundle.clip_id,
        "width": bundle.width,
        "height": bundle.height,
        "frame_count": bundle.frame_count,
        "ticks_per_second": bundle.ticks_per_second,
        "frame_ticks": list(bundle.frame_ticks),
    }
    hint = load_motion_hint(
        hint_path,
        mode=config.hint_mode,
        manifest=hint_manifest,
        min_confidence=config.hint_min_confidence,
        max_alignment_px=config.hint_max_alignment_px,
    )

    # Never reopen a validated path to publish its evidence.
    snapshots = {
        "input-manifest.json": (input_dir / "video-manifest.json", bundle.manifest_bytes),
        "mask-manifest.json": (mask_dir / "mask-manifest.json", mask_bytes),
        "config.json": (config_path, config.source_bytes),
    }
    if hint_path is not None and hint.source_bytes is not None:
        snapshots["motion-hints.json"] = (hint_path, hint.source_bytes)
    snapshot_digests = {name: digest_bytes(data) for name, (_, data) in snapshots.items()}
    decoded_input = {record["file"]: record["file_sha256"] for record in bundle.records}
    decoded_masks = {
        f"{role}/{record['file']}": record["sha256"]
        for role, records in mask_records.items()
        for record in records
    }

    output_dir.mkdir(parents=True, exist_ok=False)
    diagnostics: list[str] = []
    try:
        for name, (_, data) in snapshots.items():
            (output_dir / name).write_bytes(data)
        original_records = save_sequence(output_dir / "frames-original", bundle.frames)
        if [item["pixel_sha256"] for item in original_records] != [
            item["pixel_sha256"] for item in bundle.records
        ]:
            raise RunError("written original frames do not match the input snapshot")
        for record in original_records:
            record.pop("tick", None)
    except OSError as error:
        raise RunError(f"cannot publish the input snapshot: {error}") from error

    repair_error: str | None = None
    try:
        outcome = repair_frames(bundle.frames, authorization, hint, config)
        authorization.assert_authorized(bundle.frames, outcome.frames)
    except (ValueError, AuthorizationError) as error:
        repair_error = str(error)
        diagnostics.append(f"repair failed: {error}")
        outcome = RepairOutcome(
            frames=bundle.frames.copy(),
            reports=tuple(
                {
                    "frame": index,
                    "status": "UNCHANGED",
                    "requested_pixels": int(np.count_nonzero(region.repair_mask(index))),
                    "resolved_pixels": 0,
                    "changed_pixels": 0,
                    "unresolved_pixels": int(np.count_nonzero(region.repair_mask(index))),
                    "unresolved_reasons": {
                        "repair_failed": int(np.count_nonzero(region.repair_mask(index)))
                    },
                    "donor_candidates": [],
                    "ghost": {
                        "requested_pixels": int(np.count_nonzero(region.ghost[index])),
                        "resolved_pixels": 0,
                        "changed_pixels": 0,
                    },
                    "defect": {
                        "requested_pixels": int(np.count_nonzero(region.defect[index])),
                        "resolved_pixels": 0,
                        "changed_pixels": 0,
                    },
                    "photometric_fit_reliable": False,
                }
                for index in range(bundle.frame_count)
            ),
            photometric_reports=tuple(
                {
                    "frame": index,
                    "status": "refused",
                    "reason": "repair_failed",
                    "offset_dn": None,
                    "stable_pixels": 0,
                    "stable_residual_p95_dn": None,
                    "normalized_roi_changed_pixels": 0,
                    "written_changed_pixels": 0,
                }
                for index in range(bundle.frame_count)
            ),
            donor_candidates=tuple(() for _ in range(bundle.frame_count)),
            hint_guided=False,
            hint_excluded_pixels=0,
            hint_aligned_donor_pairs=0,
            requested_pixels=sum(
                int(np.count_nonzero(region.repair_mask(index)))
                for index in range(bundle.frame_count)
            ),
            resolved_pixels=0,
            changed_pixels=0,
            unresolved_pixels=sum(
                int(np.count_nonzero(region.repair_mask(index)))
                for index in range(bundle.frame_count)
            ),
        )

    repaired_records = save_sequence(output_dir / "frames-repaired", outcome.frames)
    for record in repaired_records:
        record.pop("tick", None)
    previews = _write_previews(output_dir, bundle, outcome)
    metrics = _before_after_metrics(bundle, authorization, outcome)
    frames = _frame_records(bundle, outcome, outcome.photometric_reports)
    run_payload = {
        "profile": C7_PROFILE,
        "contract_version": CONTRACT_VERSION,
        "draft_revision": DRAFT_REVISION,
        "algorithm_id": ALGORITHM_ID,
        "bundle_digest": bundle.bundle_digest,
        "authorization_id": authorization.authorization_id,
        "config_digest": config.digest,
        "hint_digest": hint.digest,
        "hint_status": hint.status.value,
        "code_sha": _git_sha(),
    }
    run_id = "run:" + digest_json(run_payload).removeprefix("sha256:")
    semantic_digest = digest_json(
        {
            "run_id": run_id,
            "frames": [
                {
                    "index": record["index"],
                    "pixel_sha256": record["output_pixel_sha256"],
                    "status": record["status"],
                    "changed_pixels": record["changed_pixels"],
                    "unresolved_pixels": record["unresolved_pixels"],
                }
                for record in frames
            ],
        }
    )
    metrics["run_id"] = run_id
    metrics["semantic_digest"] = semantic_digest
    write_json(output_dir / "metrics.json", metrics)

    media: dict = {"status": "SKIPPED", "files": {}}
    media_error: str | None = None
    media_exit_code = 6
    if export:
        try:
            media = export_media(
                output_dir,
                bundle.frames,
                outcome.frames,
                ffmpeg=ffmpeg,
                fps=bundle.fps.numerator,
            )
        except Media7Error as error:
            media_exit_code = error.exit_code
            media_error = str(error)
            media = {"status": "FAILED", "files": {}, "error": media_error}
            diagnostics.append(f"media export failed: {error}")
    export_manifest = _export_manifest(bundle, run_id, media, media_error)
    write_json(output_dir / "video-export-manifest.json", export_manifest)

    try:
        source_unchanged = (
            _fingerprint_tree(input_dir) == initial_input
            and _fingerprint_tree(mask_dir) == initial_masks
            and decoded_input.items() <= initial_input.items()
            and decoded_masks.items() <= initial_masks.items()
            and all(
                digest_file(path) == snapshot_digests[name] for name, (path, _) in snapshots.items()
            )
        )
    except OSError:
        source_unchanged = False
    try:
        archive_matches = all(
            digest_file(output_dir / name) == value for name, value in snapshot_digests.items()
        )
    except OSError:
        archive_matches = False
    if not archive_matches:
        diagnostics.append("archived evidence does not match the validated bytes")
    if not source_unchanged:
        diagnostics.append("source input changed during the run")
    if repair_error is not None:
        status = "FAILED"
        exit_code = 7
    elif not source_unchanged or not archive_matches:
        status = "FAILED"
        exit_code = 7
    elif media["status"] == "FAILED":
        status = "FAILED"
        exit_code = media_exit_code
    elif outcome.unresolved_pixels:
        status = "PARTIAL"
        exit_code = 5
    else:
        status = "COMPLETE"
        exit_code = 0

    authorization_summary = authorization.summary()
    authorization_summary["mask_manifest_sha256"] = snapshot_digests["mask-manifest.json"]
    authorization_summary["mask_records"] = mask_records
    manifest = {
        "profile": C7_PROFILE,
        "contract_version": CONTRACT_VERSION,
        "draft_revision": DRAFT_REVISION,
        "algorithm_id": ALGORITHM_ID,
        "run_id": run_id,
        "semantic_digest": semantic_digest,
        "status": status,
        "exit_code": exit_code,
        "scenario_kind": bundle.manifest.get("scenario_kind", "controlled-synthetic"),
        "real_video": False,
        "generalization_claimed": False,
        "source": {
            "clip_id": bundle.clip_id,
            "width": bundle.width,
            "height": bundle.height,
            "pixel_format": bundle.manifest.get("pixel_format"),
            "color_space": bundle.manifest.get("color_space"),
            "frame_count": bundle.frame_count,
            "fps": fraction_record(bundle.fps.numerator, bundle.fps.denominator),
            "timebase_ticks_per_second": bundle.ticks_per_second,
            "frame_ticks": list(bundle.frame_ticks),
            "duration_seconds": fraction_text(
                bundle.frame_count * bundle.fps.denominator, bundle.fps.numerator
            ),
            "endpoint_rule": "left-closed-right-open",
            "bundle_digest": bundle.bundle_digest,
            "input_manifest_sha256": snapshot_digests["input-manifest.json"],
            "snapshot_sha256": snapshot_digests,
            "archive_matches": archive_matches,
            "source_unchanged": source_unchanged,
            "input_snapshot": "frames-original",
        },
        "authorization": authorization_summary,
        "motion_hints": {
            **hint.audit(),
            "runtime": {
                "excluded_donor_pixel_samples": outcome.hint_excluded_pixels,
                "aligned_donor_pairs": outcome.hint_aligned_donor_pairs,
            },
        },
        "config": config.record(),
        "frames": frames,
        "comparison": {
            **previews,
            "metrics_file": "metrics.json",
            "metrics": metrics["before_after"],
            "repair": metrics["repair"],
        },
        "media": {
            "status": media["status"],
            "error": media_error,
            "video_export_manifest": "video-export-manifest.json",
            "files": {
                name: {
                    "sha256": value["sha256"],
                    "verification": value["verification"],
                }
                for name, value in media.get("files", {}).items()
            },
        },
        "diagnostics": diagnostics,
        "implementation": _implementation_record(),
    }
    write_json(output_dir / "run-manifest.json", manifest)
    log_lines = [
        f"profile={C7_PROFILE}",
        f"run_id={run_id}",
        f"repair_status={status}",
        f"hint_status={hint.status.value}",
        f"requested_pixels={outcome.requested_pixels}",
        f"resolved_pixels={outcome.resolved_pixels}",
        f"unresolved_pixels={outcome.unresolved_pixels}",
        f"changed_pixels={outcome.changed_pixels}",
        f"outside_authorized_changed_pixels={metrics['before_after']['outside_authorized_changed_pixels']}",
        f"media_status={media['status']}",
        f"source_unchanged={source_unchanged}",
    ]
    (output_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8", newline="\n")
    return RunResult(output=output_dir, manifest=manifest, exit_code=exit_code)

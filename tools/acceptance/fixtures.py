"""Deterministic Development/Validation fixture construction.

Fixtures are split by scenario family and seed.  A clip is never split across
datasets, and truth lives in a separate ``truth`` tree that PRODUCE never sees.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

from . import maskops, pngio
from .util import (
    FIXTURE_MANIFEST_SCHEMA,
    AcceptanceError,
    canonical_bytes,
    digest,
    manifest_parameters_digest,
    manifest_seed_commitment,
    manifest_truth_digest,
    sha256_bytes,
    tool_versions,
    validate_manifest,
    write_json,
)

GENERATOR = {"id": "svm-acceptance-fixtures", "version": "0.1"}
PROFILE_IDS = {
    "A": "a-binary-pixel-edge@0.1",
    "B": "b-temporal-recovery@0.2",
    "C": "c-controlled-restoration@0.1",
}
B_GROUP_ID = "group:" + "1" * 64
B_TARGET_ENTITY = "entity:recovery-target"
B_COMPANION_ENTITY = "entity:recovery-companion"
B_TICKS_PER_SECOND = 12
B_VIEW_BOX = (0.0, 0.0, 200.0, 120.0)
B_RENDER_SIZE = (800, 480)
B_ORIGIN = [50.0, 50.0]


@dataclass(frozen=True)
class StagedFile:
    relative_path: str
    role: str
    media_type: str
    source: Path | None = None
    content: bytes | None = None
    pixel_sha256: str | None = None


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    scenario_family: str
    seed: int
    config: dict[str, Any]
    inputs: tuple[StagedFile, ...]
    truth: tuple[StagedFile, ...]
    expect: str
    metric_ids: tuple[str, ...]


def dataset_id(domain: str, split: str) -> str:
    version = "0.2" if domain.upper() == "B" else "0.1"
    return f"{domain.lower()}-{split}@{version}"


def build_dataset(
    domain: str,
    split: str,
    output_root: Path,
    *,
    replace: bool = False,
) -> Path:
    if domain not in PROFILE_IDS:
        raise AcceptanceError(f"Unsupported domain {domain!r}")
    if split not in {"dev", "validation"}:
        raise AcceptanceError("Only dev and validation datasets may be built; holdout is sealed")
    identifier = dataset_id(domain, split)
    target = output_root / identifier
    if target.exists():
        if not replace:
            raise AcceptanceError(f"Dataset already exists: {target}; pass replace=True to rebuild")
        shutil.rmtree(target)
    output_root.mkdir(parents=True, exist_ok=True)
    staging = output_root / f".staging-{identifier}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()
    try:
        if domain == "C":
            with tempfile.TemporaryDirectory(prefix=f"{identifier}-", dir=staging) as temporary:
                cases = _build_c_cases(split, Path(temporary))
                manifest = _materialize(staging, cases, domain, split)
        else:
            cases = _build_a_cases(split) if domain == "A" else _build_b_cases(split)
            manifest = _materialize(staging, cases, domain, split)
        write_json(staging / "manifest.json", manifest)
        staging.rename(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return target / "manifest.json"


def build_all(
    output_root: Path,
    *,
    domain: str = "all",
    split: str = "all",
    replace: bool = False,
) -> list[Path]:
    domains = ("A", "B", "C") if domain == "all" else (domain.upper(),)
    splits = ("dev", "validation") if split == "all" else (split,)
    manifests: list[Path] = []
    for current_domain in domains:
        for current_split in splits:
            manifests.append(
                build_dataset(current_domain, current_split, output_root, replace=replace)
            )
    return manifests


def _materialize(
    root: Path,
    cases: Iterable[CaseSpec],
    domain: str,
    split: str,
) -> dict[str, Any]:
    manifest_cases = []
    for case in cases:
        input_entries = []
        truth_entries = []
        for staged in case.inputs:
            path = root / "inputs" / case.case_id / staged.relative_path
            _write_staged(path, staged)
            entry: dict[str, Any] = {
                "role": staged.role,
                "path": path.relative_to(root).as_posix(),
                "file_sha256": sha256_bytes(path.read_bytes()),
            }
            if staged.media_type:
                entry["media_type"] = staged.media_type
            pixel_sha = staged.pixel_sha256
            if pixel_sha is None and staged.media_type == "image/png":
                pixel_sha = pngio.pixel_sha256_file(path)
            if pixel_sha:
                entry["pixel_sha256"] = pixel_sha
            input_entries.append(entry)
        for staged in case.truth:
            path = root / "truth" / case.case_id / staged.relative_path
            _write_staged(path, staged)
            entry = {
                "role": staged.role,
                "path": path.relative_to(root).as_posix(),
                "file_sha256": sha256_bytes(path.read_bytes()),
            }
            if staged.media_type:
                entry["media_type"] = staged.media_type
            pixel_sha = staged.pixel_sha256
            if pixel_sha is None and staged.media_type == "image/png":
                pixel_sha = pngio.pixel_sha256_file(path)
            if pixel_sha:
                entry["pixel_sha256"] = pixel_sha
            if staged.media_type == "application/json":
                payload = json.loads(path.read_text(encoding="utf-8"))
                entry["truth_digest"] = digest(payload)
            truth_entries.append(entry)
        manifest_cases.append(
            {
                "case_id": case.case_id,
                "scenario_family": case.scenario_family,
                "seed": case.seed,
                "config": case.config,
                "inputs": input_entries,
                "truth": truth_entries,
                "expect": case.expect,
                "metric_ids": list(case.metric_ids),
            }
        )
    manifest: dict[str, Any] = {
        "schema": FIXTURE_MANIFEST_SCHEMA,
        "dataset_id": dataset_id(domain, split),
        "domain": domain,
        "split": split,
        "profile_id": PROFILE_IDS[domain],
        "generator": GENERATOR,
        "seed_commitment": "",
        "parameters_digest": "",
        "truth_digest": "",
        "tool_versions": tool_versions(),
        "cases": manifest_cases,
    }
    manifest["seed_commitment"] = manifest_seed_commitment(manifest)
    manifest["parameters_digest"] = manifest_parameters_digest(manifest)
    manifest["truth_digest"] = manifest_truth_digest(manifest)
    validate_manifest(manifest)
    return manifest


def _write_staged(path: Path, staged: StagedFile) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if staged.content is not None:
        path.write_bytes(staged.content)
    elif staged.source is not None:
        shutil.copyfile(staged.source, path)
    else:
        raise AcceptanceError(f"{staged.relative_path}: staged file has no content or source")


def _json_file(relative_path: str, role: str, payload: dict[str, Any]) -> StagedFile:
    return StagedFile(
        relative_path=relative_path,
        role=role,
        media_type="application/json",
        content=canonical_bytes(payload),
    )


def _png_file(
    relative_path: str,
    role: str,
    width: int,
    height: int,
    color_type: int,
    pixels: bytes,
) -> StagedFile:
    return StagedFile(
        relative_path=relative_path,
        role=role,
        media_type="image/png",
        content=pngio.encode_png(width, height, color_type, pixels),
        pixel_sha256=sha256_bytes(pixels),
    )


# ---------------------------------------------------------------------------
# A · visual structure fixtures
# ---------------------------------------------------------------------------


def _rectangles(
    width: int,
    height: int,
    operations: Iterable[tuple[str, tuple[int, int, int, int]]],
) -> bytes:
    mask = bytearray(width * height)
    for operation, (left, top, right, bottom) in operations:
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise AcceptanceError("Fixture rectangle is outside the canvas")
        value = 1 if operation == "add" else 0
        for y in range(top, bottom):
            start = y * width
            mask[start + left : start + right] = bytes([value]) * (right - left)
    return bytes(mask)


A_METRICS_ACCEPTED = (
    "A-M1",
    "A-M2",
    "A-M3",
    "A-M4",
    "A-M5",
    "A-M8",
    "A-M9",
    "A-PROMOTION",
)
A_METRICS_NEGATIVE = ("A-M8", "A-M9")


def _a_case(
    case_id: str,
    family: str,
    seed: int,
    width: int,
    height: int,
    *,
    operations: Iterable[tuple[str, tuple[int, int, int, int]]] = (),
    input_mode: str = "gray",
    expect: str = "ACCEPT",
) -> CaseSpec:
    if input_mode == "gray":
        foreground = _rectangles(width, height, operations)
        input_pixels = pngio.gray_payload(width, height, foreground)
        input_color = 0
    elif input_mode == "rgb":
        foreground = b""
        pattern = bytes((seed + index * 37) % 256 for index in range(width * height * 3))
        input_pixels = pattern
        input_color = 2
    elif input_mode == "rgba":
        foreground = b""
        pattern = bytes((seed + index * 11) % 256 for index in range(width * height * 4))
        input_pixels = pattern
        input_color = 6
    else:
        raise AcceptanceError(f"Unknown A input mode {input_mode!r}")

    inputs = (_png_file("source.png", "source", width, height, input_color, input_pixels),)
    config = {
        "producer": "opencv-analysis",
        "options": {"threshold": 128, "foreground": "dark"},
    }
    if expect == "ACCEPT":
        truth_mask = bytes(255 if value else 0 for value in foreground)
        components = maskops.label_components(truth_mask, width, height)
        truth_payload = {
            "case_id": case_id,
            "format": "gray8-binary",
            "width": width,
            "height": height,
            "threshold": 128,
            "foreground": "dark",
            "mask_file": "mask.png",
            "mask_pixel_sha256": sha256_bytes(truth_mask),
            "components": [
                {
                    "bounds": list(component.bounds),
                    "pixel_area": component.pixel_area,
                    "centroid": list(component.centroid),
                    "hole_count": component.hole_count,
                    "component_digest": component.component_digest,
                }
                for component in components
            ],
            "expected": {"outcome": "ACCEPTED"},
        }
        return CaseSpec(
            case_id=case_id,
            scenario_family=family,
            seed=seed,
            config=config,
            inputs=inputs,
            truth=(
                _png_file("mask.png", "mask", width, height, 0, truth_mask),
                _json_file("truth.json", "truth", truth_payload),
            ),
            expect=expect,
            metric_ids=A_METRICS_ACCEPTED,
        )
    outcome = "ABSTAINED" if expect == "ABSTAIN" else "REJECTED"
    reason_code = "NO_FOREGROUND_COMPONENTS" if expect == "ABSTAIN" else "UNSUPPORTED_PNG_FORMAT"
    truth_payload = {
        "case_id": case_id,
        "format": "gray8-binary" if expect == "ABSTAIN" else "unsupported-png",
        "width": width,
        "height": height,
        "components": [],
        "expected": {"outcome": outcome, "reason_code": reason_code},
    }
    return CaseSpec(
        case_id=case_id,
        scenario_family=family,
        seed=seed,
        config=config,
        inputs=inputs,
        truth=(_json_file("truth.json", "truth", truth_payload),),
        expect=expect,
        metric_ids=A_METRICS_NEGATIVE,
    )


def _build_a_cases(split: str) -> list[CaseSpec]:
    if split == "dev":
        return [
            _a_case(
                "A-P-01",
                "single-component",
                1101,
                32,
                32,
                operations=(("add", (4, 5, 12, 11)),),
            ),
            _a_case(
                "A-P-02",
                "hole-and-island",
                1102,
                40,
                40,
                operations=(
                    ("add", (6, 6, 26, 26)),
                    ("subtract", (12, 12, 20, 20)),
                    ("add", (14, 14, 18, 18)),
                ),
            ),
            _a_case(
                "A-P-03",
                "two-components",
                1103,
                36,
                24,
                operations=(("add", (3, 4, 11, 12)), ("add", (20, 6, 30, 18))),
            ),
            _a_case(
                "A-P-04",
                "edge-touch",
                1104,
                20,
                20,
                operations=(("add", (0, 0, 6, 5)),),
            ),
            _a_case(
                "A-P-05",
                "all-foreground",
                1105,
                8,
                8,
                operations=(("add", (0, 0, 8, 8)),),
            ),
            _a_case("A-N-01", "rgb-input", 1106, 8, 8, input_mode="rgb", expect="REJECT"),
            _a_case("A-N-02", "rgba-input", 1107, 8, 8, input_mode="rgba", expect="REJECT"),
            _a_case("A-N-03", "empty-mask", 1108, 18, 14, expect="ABSTAIN"),
        ]
    return [
        _a_case(
            "A-P-11",
            "single-odd-size",
            1201,
            37,
            29,
            operations=(("add", (7, 9, 23, 21)),),
        ),
        _a_case(
            "A-P-12",
            "ring-and-component",
            1202,
            41,
            33,
            operations=(
                ("add", (5, 5, 35, 24)),
                ("subtract", (11, 11, 29, 18)),
                ("add", (10, 26, 18, 31)),
            ),
        ),
        _a_case(
            "A-P-13",
            "three-components",
            1203,
            33,
            27,
            operations=(
                ("add", (2, 2, 8, 8)),
                ("add", (14, 4, 20, 10)),
                ("add", (24, 16, 31, 25)),
            ),
        ),
        _a_case("A-P-14", "single-pixel", 1204, 1, 1, operations=(("add", (0, 0, 1, 1)),)),
        _a_case(
            "A-P-15",
            "area-boundary",
            1205,
            16,
            16,
            operations=(("add", (0, 0, 16, 16)),),
        ),
        _a_case("A-N-11", "rgb-input", 1206, 8, 8, input_mode="rgb", expect="REJECT"),
        _a_case("A-N-12", "rgba-input", 1207, 8, 8, input_mode="rgba", expect="REJECT"),
        _a_case("A-N-13", "empty-mask", 1208, 17, 13, expect="ABSTAIN"),
    ]


# ---------------------------------------------------------------------------
# B · temporal motion fixtures
# ---------------------------------------------------------------------------


def _b_polygon(seed: int) -> list[list[float]]:
    del seed
    return [
        [30.0, 30.0],
        [70.0, 30.0],
        [70.0, 70.0],
        [50.0, 60.0],
        [30.0, 70.0],
    ]


def _b_path_data(points: list[list[float]]) -> str:
    return "M " + " L ".join(f"{point[0]:g} {point[1]:g}" for point in points) + " Z"


def _b_base_document(case_id: str, seed: int, pose: dict[str, Any]) -> dict[str, Any]:
    points = _b_polygon(seed)
    return {
        "schema_version": "0.1",
        "semantics_version": "svm-core-0.1",
        "document_id": f"document:acceptance-{case_id}",
        "references": [
            {
                "id": "artifact:" + "0" * 64,
                "uri": "artifact://" + "0" * 64,
                "content_hash": "sha256:" + "0" * 64,
                "media_type": "application/vnd.svm.pop-group-candidates+json;version=0.1",
                "import_metadata": {"fixture": "acceptance-b"},
            }
        ],
        "entities": [
            {"id": B_TARGET_ENTITY, "name": "Asymmetric Target"},
            {"id": B_COMPANION_ENTITY, "name": "Companion"},
        ],
        "groups": [
            {
                "id": B_GROUP_ID,
                "kind": "explicit-group",
                "members": [B_COMPANION_ENTITY, B_TARGET_ENTITY],
                "transform": {
                    "translate": list(pose["translate"]),
                    "rotation_degrees": pose["rotation_degrees"],
                    "scale": pose["scale"],
                    "origin": list(B_ORIGIN),
                },
                "provenance": {
                    "candidate_id": "candidate:group:" + "2" * 64,
                    "inference_id": "inference:group:" + "3" * 64,
                    "inference_artifact_id": "artifact:" + "0" * 64,
                },
            }
        ],
        "construction": {
            "operations": [
                {
                    "id": "op:recovery-target",
                    "type": "CreatePath",
                    "inputs": {},
                    "parameters": {
                        "d": _b_path_data(points),
                        "bounds": [30.0, 30.0, 70.0, 70.0],
                    },
                },
                {
                    "id": "op:recovery-companion",
                    "type": "CreateEllipse",
                    "inputs": {},
                    "parameters": {"cx": 50, "cy": 50, "rx": 4, "ry": 4},
                },
            ],
            "output_bindings": [
                {
                    "entity": B_TARGET_ENTITY,
                    "property": "geometry",
                    "slot": "op:recovery-target.geometry",
                },
                {
                    "entity": B_COMPANION_ENTITY,
                    "property": "geometry",
                    "slot": "op:recovery-companion.geometry",
                },
            ],
            "refinement_stages": [],
        },
        "presentation": {
            "render_stack": [B_TARGET_ENTITY, B_COMPANION_ENTITY],
            "styles": [
                {
                    "entity": B_TARGET_ENTITY,
                    "fill": "#CC3344",
                    "stroke": "none",
                    "stroke_width": 0,
                    "opacity": 1,
                },
                {
                    "entity": B_COMPANION_ENTITY,
                    "fill": "#F5C451",
                    "stroke": "none",
                    "stroke_width": 0,
                    "opacity": 1,
                },
            ],
        },
        "constraints": [],
        "evaluation_policies": [],
        "edit_permissions": [],
        "animation": {"content": [], "construction_scheduling_hints": []},
    }


def _b_motion_plan(
    family: str, seed: int
) -> tuple[tuple[int, ...], dict[str, tuple[float, ...]], tuple[int, ...]]:
    x0 = float(seed % 5)
    y0 = float((seed // 5) % 4)
    r0 = 10.0 + float(seed % 4)
    if family == "full-motion":
        return (
            (0, 12, 24, 36),
            {
                "translate.x": (x0, x0 + 12, x0 + 30, x0 + 42),
                "translate.y": (y0, y0 - 4, y0 + 2, y0 - 3),
                "rotation_degrees": (r0, r0 + 15, r0 + 40, r0 + 25),
                "scale": (1.0, 1.1, 1.25, 0.9),
            },
            (),
        )
    if family == "sparse-occlusion":
        return (
            (0, 6, 12, 24, 30, 36),
            {
                "translate.x": (x0, x0 + 5, x0 + 11, x0 + 26, x0 + 35, x0 + 44),
                "translate.y": (y0, y0 - 2, y0 - 5, y0 + 1, y0 - 2, y0 + 3),
                "rotation_degrees": (r0, r0 + 6, r0 + 14, r0 + 30, r0 + 38, r0 + 48),
                "scale": (1.0, 1.04, 1.09, 1.18, 1.24, 1.3),
            },
            (),
        )
    if family == "reverse-hold":
        return (
            (0, 10, 20, 30),
            {
                "translate.x": (x0 + 20, x0 + 14, x0 + 14, x0 + 2),
                "translate.y": (y0 + 6, y0 + 2, y0 + 2, y0 - 4),
                "rotation_degrees": (r0 + 20, r0 + 14, r0 + 14, r0 + 4),
                "scale": (1.2, 1.12, 1.12, 1.0),
            },
            (),
        )
    if family == "multi-gap":
        return (
            (0, 6, 18, 24, 36),
            {
                "translate.x": (x0, x0 + 8, x0 + 18, x0 + 26, x0 + 38),
                "translate.y": (y0, y0 - 3, y0 + 3, y0 + 5, y0 + 1),
                "rotation_degrees": (r0, r0 + 8, r0 + 18, r0 + 24, r0 + 34),
                "scale": (1.0, 1.06, 1.14, 1.2, 1.28),
            },
            (),
        )
    raise AcceptanceError(f"Unknown B scenario family {family!r}")


def _linear_value(ticks: tuple[int, ...], values: tuple[float, ...], tick: int) -> float:
    if tick <= ticks[0]:
        return values[0]
    if tick >= ticks[-1]:
        return values[-1]
    for index in range(len(ticks) - 1):
        left_tick, right_tick = ticks[index], ticks[index + 1]
        if left_tick <= tick <= right_tick:
            left, right = values[index], values[index + 1]
            ratio = (tick - left_tick) / (right_tick - left_tick)
            return left + (right - left) * ratio
    raise AcceptanceError("Tick is outside the motion schedule")


def _b_truth(
    case_id: str,
    observation_ticks: tuple[int, ...],
    tracks: dict[str, tuple[float, ...]],
    seed: int,
) -> dict[str, Any]:
    max_tick = observation_ticks[-1]
    poses = {}
    visibility = {}
    for tick in range(max_tick + 1):
        poses[str(tick)] = {
            "translate": [
                _linear_value(observation_ticks, tracks["translate.x"], tick),
                _linear_value(observation_ticks, tracks["translate.y"], tick),
            ],
            "rotation_degrees": _linear_value(observation_ticks, tracks["rotation_degrees"], tick),
            "scale": _linear_value(observation_ticks, tracks["scale"], tick),
        }
        visibility[str(tick)] = "VISIBLE" if tick in observation_ticks else "INTERPOLATED"
    intervals = []
    for start, end in _missing_runs(observation_ticks, max_tick):
        intervals.append(
            {
                "start_tick": start,
                "end_tick": end,
                "reason": "no_observation",
                "state": "MISSING",
            }
        )
    return {
        "case_id": case_id,
        "seed": seed,
        "timebase_ticks_per_second": B_TICKS_PER_SECOND,
        "observation_ticks": list(observation_ticks),
        "sample_ticks": list(range(max_tick + 1)),
        "candidate_chain_status": "SUPPORTED" if len(observation_ticks) == 2 else "UNCERTAIN",
        "objects": {
            "object-a": {
                "group_id": B_GROUP_ID,
                "poses": poses,
                "visibility": visibility,
            }
        },
        "failure_intervals": intervals,
        "expected": {
            "temporal_identity_count": 1,
            "binding_group_id": B_GROUP_ID,
            "track_properties": [
                "rotation_degrees",
                "scale",
                "translate.x",
                "translate.y",
            ],
        },
    }


def _missing_runs(observation_ticks: tuple[int, ...], max_tick: int) -> list[tuple[int, int]]:
    observed = set(observation_ticks)
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for tick in range(max_tick + 1):
        if tick in observed:
            if start is not None:
                runs.append((start, tick - 1))
                start = None
        elif start is None:
            start = tick
    if start is not None:
        runs.append((start, max_tick))
    return runs


def _b_case(case_id: str, family: str, seed: int, *, prefix_of: str | None = None) -> CaseSpec:
    observation_ticks, tracks, _ = _b_motion_plan(family, seed)
    if prefix_of:
        observation_ticks = observation_ticks[:2]
        tracks = {key: values[:2] for key, values in tracks.items()}
    base_pose = {
        "translate": [tracks["translate.x"][0], tracks["translate.y"][0]],
        "rotation_degrees": tracks["rotation_degrees"][0],
        "scale": tracks["scale"][0],
    }
    base_document = _b_base_document(case_id, seed, base_pose)
    truth_document = _b_ground_truth_document(
        prefix_of or case_id, seed, base_pose, observation_ticks, tracks
    )
    from svm import MotionEvaluator
    from svm.renderers import SVGRenderer, SVGRenderOptions

    renderer = SVGRenderer(
        SVGRenderOptions(
            width=B_RENDER_SIZE[0],
            height=B_RENDER_SIZE[1],
            view_box=B_VIEW_BOX,
        )
    )
    motion = MotionEvaluator(truth_document)
    inputs = [
        StagedFile(
            relative_path="base.svm.json",
            role="base-document",
            media_type="application/json",
            content=canonical_bytes(base_document),
        )
    ]
    for tick in observation_ticks:
        svg = renderer.render(motion.evaluate(tick).scene)
        inputs.append(
            StagedFile(
                relative_path=f"observations/tick_{tick:03d}.svg",
                role="observation",
                media_type="image/svg+xml",
                content=svg.encode("utf-8"),
            )
        )
    truth = _b_truth(case_id, observation_ticks, tracks, seed)
    return CaseSpec(
        case_id=case_id,
        scenario_family=family,
        seed=seed,
        config={
            "producer": "svg-geometry-recovery",
            "authored_spans": [list(pair) for pair in pairwise(observation_ticks)],
            "selected_inferences": json.loads(
                Path(__file__).with_name("b_reviewed_inferences.json").read_text()
            )[case_id],
            "shape_id": B_TARGET_ENTITY,
            "group_id": B_GROUP_ID,
            "ticks_per_second": B_TICKS_PER_SECOND,
            "view_box": list(B_VIEW_BOX),
            "render_size": list(B_RENDER_SIZE),
        },
        inputs=tuple(inputs),
        truth=(_json_file("motion.json", "truth", truth),),
        expect="ACCEPT",
        metric_ids=(
            "B-M1",
            "B-M2",
            "B-M3",
            "B-M4",
            "B-M5",
            "B-M6a",
            "B-M7",
            "B-M9",
            "B-K.observed_ticks",
            "B-K.intervals",
            "B-K.lineage",
            "B-K.references_only",
            "B-K.reject_gap",
        ),
    )


def _b_ground_truth_document(
    case_id: str,
    seed: int,
    base_pose: dict[str, Any],
    observation_ticks: tuple[int, ...],
    tracks: dict[str, tuple[float, ...]],
) -> dict[str, Any]:
    document = _b_base_document(case_id, seed, base_pose)
    content = []
    for property_name in ("translate.x", "translate.y", "rotation_degrees", "scale"):
        content.append(
            {
                "id": f"track:ground-truth-{property_name}",
                "target": {"group": B_GROUP_ID, "property": property_name},
                "value_type": "number",
                "interpolation": "linear",
                "keyframes": [
                    {
                        "id": f"keyframe:ground-truth-{property_name}-{tick:03d}",
                        "tick": tick,
                        "value": value,
                    }
                    for tick, value in zip(observation_ticks, tracks[property_name], strict=True)
                ],
            }
        )
    document["animation"] = {
        "semantics_version": "svm-motion@0.3",
        "timebase": {"ticks_per_second": B_TICKS_PER_SECOND},
        "content": content,
        "construction_scheduling_hints": [],
    }
    return document


def _build_b_cases(split: str) -> list[CaseSpec]:
    from .b_scene_fixtures import scene_case

    if split == "dev":
        return [
            _b_case("B-P-01", "full-motion", 2101),
            _b_case("B-P-02", "sparse-occlusion", 2102),
            _b_case("B-K-04", "full-motion", 2101, prefix_of="B-P-01"),
            scene_case(split),
        ]
    return [
        _b_case("B-P-11", "reverse-hold", 2201),
        _b_case("B-P-12", "multi-gap", 2202),
        _b_case("B-K-14", "reverse-hold", 2201, prefix_of="B-P-11"),
        scene_case(split),
    ]


# ---------------------------------------------------------------------------
# C · controlled video restoration fixtures
# ---------------------------------------------------------------------------


def _build_c_cases(split: str, temporary_root: Path) -> list[CaseSpec]:
    from prototype.video_restoration import synthetic

    if split == "dev":
        plans = [("C-P-01", "s1-s5", 20261109, frozenset())]
    else:
        plans = [
            ("C-P-11", "s1-s5", 20261202, frozenset()),
            (
                "C-P-12",
                "n0-no-degradation",
                20261203,
                frozenset({"defect", "flicker", "ghost"}),
            ),
        ]
    cases = []
    for case_id, family, seed, without in plans:
        fixture = temporary_root / case_id
        # The prototype's public entry point renames a staging directory, which
        # is racy under Windows indexing/AV.  The deterministic writer itself is
        # the controlled generator and writes directly into our private staging.
        synthetic._generate(fixture, seed, without)
        if split == "validation":
            fixture = _mirror_c_fixture(fixture, temporary_root / f"{case_id}-mirror")
        cases.append(_c_case_from_tree(case_id, family, seed, fixture))
    return cases


def _mirror_c_fixture(source: Path, destination: Path) -> Path:
    """Flip the controlled scene horizontally so D and V never share bytes."""

    width = 256
    folders = (
        "input",
        "mask/roi",
        "mask/stable",
        "mask/ghost",
        "mask/defect",
        "evaluation/clean",
        "evaluation/edge",
        "evaluation/interior",
    )
    for folder in folders:
        (destination / folder).mkdir(parents=True)
        for item in sorted((source / folder).iterdir()):
            _mirror_png(item, destination / folder / item.name)
    payload = json.loads((source / "evaluation" / "fixture.json").read_text(encoding="utf-8"))
    _mirror_fixture_payload(payload, width)
    (destination / "evaluation" / "fixture.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return destination


def _mirror_png(source: Path, destination: Path) -> None:
    import numpy as np

    width, height, color_type, pixels = pngio.read_png(source)
    channels = {0: 1, 2: 3}[color_type]
    shape = (height, width) if channels == 1 else (height, width, channels)
    array = np.frombuffer(pixels, dtype=np.uint8).reshape(shape)
    pngio.write_png(destination, width, height, color_type, array[:, ::-1].tobytes())


def _mirror_fixture_payload(payload: dict[str, Any], width: int) -> None:
    regions = payload.get("regions", {})
    for name, value in list(regions.items()):
        if name.endswith("_xyxy") and isinstance(value, list) and len(value) == 4:
            x0, y0, x1, y1 = (int(item) for item in value)
            regions[name] = [width - x1, y0, width - x0, y1]
    scene = payload.get("scene", {})
    centers = scene.get("target_center_xy_by_frame")
    if isinstance(centers, list):
        scene["target_center_xy_by_frame"] = [
            [width - 1 - int(center[0]), int(center[1])] for center in centers
        ]


def _c_case_from_tree(case_id: str, family: str, seed: int, fixture: Path) -> CaseSpec:
    width = height = 256
    frame_count = 24
    names = tuple(f"{index:06d}.png" for index in range(frame_count))
    inputs = []
    for name in names:
        inputs.append(
            StagedFile(
                relative_path=f"input/{name}",
                role="input-frame",
                media_type="image/png",
                source=fixture / "input" / name,
            )
        )
    for role in ("roi", "stable", "ghost", "defect"):
        for name in names:
            inputs.append(
                StagedFile(
                    relative_path=f"mask/{role}/{name}",
                    role=f"mask-{role}",
                    media_type="image/png",
                    source=fixture / "mask" / role / name,
                )
            )
    truth = []
    for role, folder in (("clean", "clean"), ("edge", "edge"), ("interior", "interior")):
        for name in names:
            truth.append(
                StagedFile(
                    relative_path=f"{folder}/{name}",
                    role=role,
                    media_type="image/png",
                    source=fixture / "evaluation" / folder / name,
                )
            )
    truth.append(
        StagedFile(
            relative_path="fixture.json",
            role="injection",
            media_type="application/json",
            source=fixture / "evaluation" / "fixture.json",
        )
    )
    return CaseSpec(
        case_id=case_id,
        scenario_family=family,
        seed=seed,
        config={
            "producer": "controlled-video-repair",
            "profile": "svm-c-r1-restoration@1",
            "width": width,
            "height": height,
            "frame_count": frame_count,
            "fps": {"numerator": 12, "denominator": 1},
            "media_required": False,
        },
        inputs=tuple(inputs),
        truth=tuple(truth),
        expect="ACCEPT",
        metric_ids=(
            "C-M1",
            "C-M2",
            "C-M3",
            "C-M4",
            "C-Q1",
            "C-Q10",
            "C-X4",
            "C-X10",
            "C-X11",
        ),
    )


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Build deterministic A/B/C development and validation fixtures"
    )
    parser.add_argument("--output", type=Path, default=Path("build/acceptance-fixtures"))
    parser.add_argument("--domain", choices=("a", "b", "c", "all"), default="all")
    parser.add_argument("--split", choices=("dev", "validation", "all"), default="all")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument(
        "--check-splits",
        action="store_true",
        help="verify no fixture bytes are shared between development and validation",
    )
    args = parser.parse_args()
    try:
        manifests = build_all(
            args.output,
            domain=args.domain,
            split=args.split,
            replace=args.replace,
        )
        if args.check_splits:
            from .util import check_split_disjointness, read_json

            check_split_disjointness([read_json(path) for path in manifests])
        for path in manifests:
            print(path)
    except AcceptanceError as error:
        parser.exit(2, f"Fixture build failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

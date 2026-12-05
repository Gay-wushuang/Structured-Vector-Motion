"""PRODUCE stage implementations.

The functions in this module receive only the production view (input paths and
config) and an input root.  Truth paths, seeds, expected outcomes and scoring
regions are never passed in.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

from .util import (
    AcceptanceError,
    canonical_bytes,
    read_json,
    resolve_inside,
    sha256_bytes,
    write_canonical_json,
)

_TICK_PATTERN = re.compile(r"tick_(\d+)\.svg$")
_EMPTY_DOCUMENT = {
    "schema_version": "0.1",
    "semantics_version": "svm-core-0.1",
    "document_id": "document:acceptance-empty-canvas",
    "references": [],
    "entities": [],
    "construction": {
        "operations": [],
        "output_bindings": [],
        "refinement_stages": ["mass", "contour", "detail"],
    },
    "presentation": {"render_stack": [], "styles": []},
    "constraints": [],
    "evaluation_policies": [],
    "edit_permissions": [],
    "animation": {"content": [], "construction_scheduling_hints": []},
}


def produce_cases(
    production_view: dict[str, Any],
    input_root: Path,
    output_root: Path,
    *,
    ffmpeg: str | None = None,
    ffprobe: str | None = None,
) -> None:
    for case in production_view["cases"]:
        case_output = output_root / "products" / case["case_id"]
        case_output.mkdir(parents=True, exist_ok=True)
        producer = case["config"].get("producer")
        try:
            if producer == "opencv-analysis":
                result = _produce_a(case, input_root, case_output)
            elif producer == "layered-raster-correspondence":
                from .b_scene import produce_scene

                result = produce_scene(case, input_root, _EMPTY_DOCUMENT)
            elif producer == "svg-geometry-recovery":
                result = _produce_b(case, input_root, case_output)
            elif producer == "controlled-video-repair":
                result = _produce_c(
                    case,
                    input_root,
                    case_output,
                    ffmpeg=ffmpeg,
                    ffprobe=ffprobe,
                )
            else:
                result = {
                    "outcome": "ERROR",
                    "error_type": "UnknownProducer",
                    "error": f"Unknown producer {producer!r}",
                }
        except AcceptanceError as error:
            result = {
                "outcome": "ERROR",
                "error_type": type(error).__name__,
                "error": str(error),
            }
        except (OSError, KeyError, TypeError, ValueError) as error:
            result = {
                "outcome": "ERROR",
                "error_type": type(error).__name__,
                "error": str(error),
            }
        write_canonical_json(case_output / "result.json", result)


def _input_path(case: dict[str, Any], root: Path, role: str) -> Path:
    matches = [entry for entry in case["inputs"] if entry["role"] == role]
    if len(matches) != 1:
        raise AcceptanceError(f"{case['case_id']}: expected exactly one {role!r} input")
    return resolve_inside(root, matches[0]["path"])


# ---------------------------------------------------------------------------
# A · OpenCV binary component analysis
# ---------------------------------------------------------------------------


def _produce_a(case: dict[str, Any], root: Path, output: Path) -> dict[str, Any]:
    try:
        from svm import AdapterRequest, ProposalAcceptor, RevisionStore
        from svm.adapters import ComponentPromotionAdapter
        from svm.adapters.opencv_analysis import (
            OpenCVAnalysisAdapter,
            OpenCVAnalysisError,
        )
        from svm.artifacts import ArtifactKind, ArtifactStore
    except ImportError as error:
        return {
            "outcome": "BLOCKED",
            "error_type": "ImportError",
            "error": f"dependency_missing: {error}",
        }
    source_path = _input_path(case, root, "source")
    store = RevisionStore.create(copy.deepcopy(_EMPTY_DOCUMENT))
    artifacts = ArtifactStore()
    source = artifacts.import_bytes(
        source_path.read_bytes(),
        media_type="image/png",
        kind=ArtifactKind.REFERENCE,
    )
    request = AdapterRequest.from_store(
        store,
        store.head,
        ("document",),
        artifact_ids=(source.artifact_id,),
        options=dict(case["config"].get("options", {})),
    )
    try:
        proposal = OpenCVAnalysisAdapter().propose(request, artifacts)
    except OpenCVAnalysisError as error:
        message = str(error)
        if "optional dependency" in message:
            return {
                "outcome": "BLOCKED",
                "error_type": type(error).__name__,
                "error": message,
            }
        return {
            "outcome": "REJECTED",
            "error_type": type(error).__name__,
            "error": message,
        }
    previews = {item.media_type: item for item in proposal.preview_artifacts}
    mask_preview = previews["image/png"]
    analysis_preview = previews["application/vnd.svm.component-analysis+json"]
    (output / "mask.png").write_bytes(artifacts.get(mask_preview.artifact_id).content)
    analysis_bytes = artifacts.get(analysis_preview.artifact_id).content
    (output / "analysis.json").write_bytes(analysis_bytes)
    analysis = json.loads(analysis_bytes)
    candidates = analysis["components"]
    acceptance = ProposalAcceptor().accept(store, proposal, artifacts)
    document = store.get_document(acceptance.revision_id)
    entities_before = len(document["entities"])
    entities_after = entities_before
    entities: list[dict[str, Any]] = []
    if candidates:
        promotion = ComponentPromotionAdapter().propose(
            AdapterRequest.from_store(
                store,
                store.head,
                ("document",),
                artifact_ids=(analysis_preview.artifact_id,),
                options={
                    "candidate_ids": [item["candidate_id"] for item in candidates],
                    "namespace": "acceptance",
                },
            ),
            artifacts,
        )
        promoted_revision = ProposalAcceptor().accept(store, promotion, artifacts)
        promoted_document = store.get_document(promoted_revision.revision_id)
        entities_after = len(promoted_document["entities"])
        entities = [
            {
                "entity_id": entity["id"],
                "candidate_id": entity["provenance"]["candidate_id"],
                "bounds": entity["provenance"]["bounds"],
                "component_digest": entity["provenance"]["component_digest"],
            }
            for entity in promoted_document["entities"]
            if entity.get("provenance", {}).get("type") == "PromotedComponent"
        ]
    return {
        "outcome": "ACCEPTED" if candidates else "ABSTAINED",
        "producer": "svm-opencv-analysis@0.2",
        "image": analysis["image"],
        "components": candidates,
        "component_count": len(candidates),
        "entities_before": entities_before,
        "entities_after": entities_after,
        "tracks_after": 0,
        "render_stack_after": 0,
        "entities": entities,
        "accepted_document_sha256": sha256_bytes(canonical_bytes(document)),
    }


# ---------------------------------------------------------------------------
# B · frozen SVG geometry recovery
# ---------------------------------------------------------------------------


def _produce_b(case: dict[str, Any], root: Path, output: Path) -> dict[str, Any]:
    try:
        from svm import (
            AdapterRequest,
            ArtifactStore,
            MotionEvaluator,
            ProposalAcceptor,
            RevisionStore,
        )
        from svm.adapters import (
            KeyframeCandidateInferenceAdapter,
            KeyframeCandidateInferenceError,
            ObservedRotationTracksAdapter,
            ObservedScaleTracksAdapter,
            ObservedSimilarityMotionAdapter,
            ObservedTranslationMotionAdapter,
            ObservedTranslationTracksAdapter,
            SVGGeometryOccurrenceAdapter,
            TemporalCorrespondenceAdapter,
            TemporalIdentityPromotionAdapter,
            TemporalMotionTargetBindingAdapter,
        )
        from svm.artifacts import ArtifactKind
    except ImportError as error:
        return {
            "outcome": "BLOCKED",
            "error_type": "ImportError",
            "error": f"dependency_missing: {error}",
        }
    base_path = _input_path(case, root, "base-document")
    base_document = read_json(base_path)
    observations = []
    for entry in case["inputs"]:
        if entry["role"] != "observation":
            continue
        match = _TICK_PATTERN.search(entry["path"])
        if match is None:
            raise AcceptanceError(f"Observation path has no tick: {entry['path']}")
        observations.append((int(match.group(1)), resolve_inside(root, entry["path"])))
    observations.sort()
    if len(observations) < 2:
        raise AcceptanceError("Recovery requires at least two observation frames")
    store = RevisionStore.create(base_document)
    artifacts = ArtifactStore()
    frames = [
        (
            tick,
            artifacts.import_bytes(
                path.read_bytes(),
                media_type="image/svg+xml",
                kind=ArtifactKind.REFERENCE,
            ),
        )
        for tick, path in observations
    ]

    def request(
        artifact_ids: tuple[str, ...] = (),
        options: dict[str, Any] | None = None,
    ) -> Any:
        return AdapterRequest.from_store(
            store,
            store.head,
            ("document",),
            artifact_ids=artifact_ids,
            options=options or {},
        )

    observation_ids: list[str] = []
    correspondence_ids: list[str] = []
    inference_ids: list[str] = []
    identity_ids: list[str] = []
    supported_pairs: list[dict[str, Any]] = []
    for (source_tick, source), (target_tick, target) in zip(frames[:-1], frames[1:], strict=True):
        geometry = SVGGeometryOccurrenceAdapter().propose(
            request(
                tuple(dict.fromkeys((source.artifact_id, target.artifact_id))),
                {
                    "source_svg_artifact_id": source.artifact_id,
                    "target_svg_artifact_id": target.artifact_id,
                    "source_tick": source_tick,
                    "target_tick": target_tick,
                    "shape_id": case["config"]["shape_id"],
                },
            ),
            artifacts,
        )
        ProposalAcceptor().accept(store, geometry, artifacts)
        observation_id = geometry.preview_artifacts[0].artifact_id
        observation_ids.append(observation_id)
        correspondence = TemporalCorrespondenceAdapter().propose(
            request((observation_id,)), artifacts
        )
        ProposalAcceptor().accept(store, correspondence, artifacts)
        correspondence_id = correspondence.preview_artifacts[0].artifact_id
        correspondence_ids.append(correspondence_id)
        payload = json.loads(artifacts.get(correspondence_id).content)
        supported = [
            candidate
            for candidate in payload["candidates"]
            if candidate["status"] == "SUPPORTED"
            and candidate["inference_id"] in case["config"].get("selected_inferences", [])
        ]
        if len(supported) != 1:
            raise AcceptanceError(
                f"Observation pair {source_tick}->{target_tick} produced "
                f"{len(supported)} explicitly selected SUPPORTED correspondences"
            )
        candidate = supported[0]
        inference_ids.append(candidate["inference_id"])
        supported_pairs.append(candidate)
        promotion = TemporalIdentityPromotionAdapter().propose(
            request(
                (correspondence_id,),
                options={"inference_ids": [candidate["inference_id"]]},
            ),
            artifacts,
        )
        ProposalAcceptor().accept(store, promotion, artifacts)
        identity_ids.append(promotion.preview.temporal_identities[0].stable_identity_id)
    if len(set(identity_ids)) != 1:
        raise AcceptanceError("Recovered observations did not extend one temporal identity")
    identity_id = identity_ids[0]

    translation = ObservedTranslationMotionAdapter().propose(
        request(
            tuple(correspondence_ids),
            {"temporal_identity_id": identity_id, "inference_ids": inference_ids},
        ),
        artifacts,
    )
    ProposalAcceptor().accept(store, translation, artifacts)
    translation_evidence_id = translation.preview_artifacts[0].artifact_id
    similarity = ObservedSimilarityMotionAdapter().propose(
        request(
            tuple((*observation_ids, *correspondence_ids)),
            {"temporal_identity_id": identity_id, "inference_ids": inference_ids},
        ),
        artifacts,
    )
    ProposalAcceptor().accept(store, similarity, artifacts)
    similarity_evidence_id = similarity.preview_artifacts[0].artifact_id
    # Exercise two distinct contracts over the same sealed S0/S4 evidence:
    # sampled endpoints on an authored schedule, then explicitly unavailable ticks.
    candidate_sources = (translation_evidence_id, similarity_evidence_id)
    options = {"temporal_identity_id": identity_id}
    before = store.get_document(store.head)
    inference = KeyframeCandidateInferenceAdapter().propose(
        request(candidate_sources, options), artifacts
    )
    ProposalAcceptor().accept(store, inference, artifacts)
    candidate_id = inference.preview_artifacts[0].artifact_id
    after = store.get_document(store.head)
    expected_document = copy.deepcopy(before)
    expected_document["references"].append(artifacts.get(candidate_id).document_reference())
    candidates = json.loads(artifacts.get(candidate_id).content)
    schedule = list(range(frames[-1][0] + 1))
    missing = sorted(set(schedule) - {tick for tick, _ in frames})
    gap_head = store.head
    try:
        KeyframeCandidateInferenceAdapter().propose(
            request(
                candidate_sources,
                {**options, "expected_tick_schedule": schedule, "missing_ticks": missing},
            ),
            artifacts,
        )
    except KeyframeCandidateInferenceError as error:
        gap_error = str(error)
    else:
        gap_error = None
    keyframe_review = {
        "candidates": candidates["candidates"],
        "observed_ticks": candidates["observed_ticks"],
        "artifact_id": candidate_id,
        "evidence_only": after == expected_document,
        "gap_error": gap_error,
        "atomic_rejection": gap_head == store.head,
        "lineage": [
            [translation_evidence_id, similarity_evidence_id, correspondence, observation]
            for correspondence, observation in zip(correspondence_ids, observation_ids, strict=True)
        ],
    }
    binding = TemporalMotionTargetBindingAdapter().propose(
        request(
            options={
                "temporal_identity_id": identity_id,
                "group_id": case["config"]["group_id"],
            }
        ),
        artifacts,
    )
    ProposalAcceptor().accept(store, binding, artifacts)
    binding_id = binding.preview.motion_target_bindings[0].binding_id
    ticks_per_second = int(case["config"]["ticks_per_second"])
    observed_pairs = [[a[0], b[0]] for a, b in pairwise(frames)]
    if case["config"].get("authored_spans") != observed_pairs:
        raise AcceptanceError(
            "Track authoring requires explicit support for every interpolation span"
        )
    for adapter, evidence_id in (
        (ObservedTranslationTracksAdapter(), translation_evidence_id),
        (ObservedScaleTracksAdapter(), similarity_evidence_id),
        (ObservedRotationTracksAdapter(), similarity_evidence_id),
    ):
        proposal = adapter.propose(
            request(
                (evidence_id,),
                {
                    "motion_target_binding_id": binding_id,
                    "ticks_per_second": ticks_per_second,
                },
            ),
            artifacts,
        )
        ProposalAcceptor().accept(store, proposal, artifacts)
    recovered = store.get_document(store.head)
    write_canonical_json(output / "recovered.svm.json", recovered)
    motion = MotionEvaluator(recovered)
    max_tick = observations[-1][0]
    sampled: dict[str, Any] = {}
    for tick in range(max_tick + 1):
        document = motion.sample_document(tick)
        group = next(
            (item for item in document["groups"] if item["id"] == case["config"]["group_id"]),
            None,
        )
        if group is None:
            raise AcceptanceError("Recovered Document lost the bound Group")
        sampled[str(tick)] = group["transform"]
    observed_ticks = sorted(
        {tick for pair in supported_pairs for tick in (pair["source_tick"], pair["target_tick"])}
    )
    failure_intervals = []
    for start, end in _missing_runs(observed_ticks, max_tick):
        failure_intervals.append(
            {
                "start_tick": start,
                "end_tick": end,
                "state": "MISSING",
                "reason": "no_observation",
            }
        )
    bindings = [
        {
            "binding_id": item["id"],
            "temporal_identity_id": item["temporal_identity_id"],
            "group_id": item["target"]["group_id"],
        }
        for item in recovered.get("motion_target_bindings", [])
    ]
    tracks = [
        {
            "track_id": track["id"],
            "group_id": track["target"]["group"],
            "property": track["target"]["property"],
            "interpolation": track["interpolation"],
        }
        for track in recovered.get("animation", {}).get("content", [])
    ]
    return {
        "outcome": "ACCEPTED",
        "producer": "svm-svg-geometry-recovery@0.2",
        "keyframe_review": keyframe_review,
        "observations": [{"tick": tick, "status": "OBSERVED"} for tick in observed_ticks],
        "failure_intervals": failure_intervals,
        "temporal_identities": sorted(set(identity_ids)),
        "bindings": bindings,
        "tracks": tracks,
        "sampled": sampled,
    }


def _missing_runs(observed_ticks: list[int], max_tick: int) -> list[tuple[int, int]]:
    observed = set(observed_ticks)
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


# ---------------------------------------------------------------------------
# C · controlled restoration
# ---------------------------------------------------------------------------


def _produce_c(
    case: dict[str, Any],
    root: Path,
    output: Path,
    *,
    ffmpeg: str | None,
    ffprobe: str | None,
) -> dict[str, Any]:
    try:
        import numpy as np
        from PIL import Image  # pyright: ignore[reportMissingImports]
    except ImportError as error:
        return {
            "outcome": "BLOCKED",
            "error_type": "ImportError",
            "error": f"dependency_missing: {error}",
        }
    config = case["config"]
    width = int(config["width"])
    height = int(config["height"])
    frame_count = int(config["frame_count"])
    names = tuple(f"{index:06d}.png" for index in range(frame_count))
    frames = _load_rgb_files(_case_inputs(case, root, "input-frame"), names, width, height)
    masks = {
        role: _load_mask_files(_case_inputs(case, root, f"mask-{role}"), names, width, height)
        for role in ("roi", "stable", "ghost", "defect")
    }
    repair_module = _load_repair_module()
    repaired, reports = repair_module.repair(frames, masks)
    changed = np.any(repaired != frames, axis=-1)
    outside = int(np.count_nonzero(changed & ~masks["roi"]))
    output.mkdir(parents=True, exist_ok=True)
    repaired_dir = output / "frames-repaired"
    repaired_dir.mkdir()
    timeline = []
    fps = config["fps"]
    numerator, denominator = int(fps["numerator"]), int(fps["denominator"])
    for index, (name, frame) in enumerate(zip(names, repaired, strict=True)):
        path = repaired_dir / name
        Image.fromarray(frame, mode="RGB").save(path, compress_level=6)
        data = path.read_bytes()
        fraction = Fraction(index * denominator, numerator)
        timeline.append(
            {
                "index": index,
                "tick": index,
                "pts": f"{fraction.numerator}/{fraction.denominator}",
                "file": name,
                "file_sha256": sha256_bytes(data),
                "pixel_sha256": sha256_bytes(np.asarray(frame, dtype=np.uint8).tobytes()),
            }
        )
    write_canonical_json(
        output / "output-timeline.json",
        {
            "timebase": {"ticks_per_second": numerator},
            "fps": {"numerator": numerator, "denominator": denominator},
            "width": width,
            "height": height,
            "frame_count": frame_count,
            "frames": timeline,
        },
    )
    media: dict[str, Any] = {"status": "not_requested"}
    media_status = "not_requested"
    if ffmpeg is not None and ffprobe is not None:
        original_dir = output / "frames-original"
        original_dir.mkdir()
        for name, frame in zip(names, frames, strict=True):
            Image.fromarray(frame, mode="RGB").save(original_dir / name, compress_level=6)
        try:
            from prototype.video_restoration.media import export_media

            media = export_media(
                output,
                frames,
                repaired,
                ffmpeg,
                ffprobe,
                fps=numerator,
                frame_count=frame_count,
            )
            media_status = "verified"
        except (OSError, ValueError) as error:
            media = {"status": "failed", "error": str(error)}
            media_status = "failed"
    refused = {
        stage: [
            int(item["frame"])
            for item in reports
            if item[stage]["status"] in {"partial", "refused"}
        ]
        for stage in ("flicker", "ghost", "defect")
    }
    return {
        "outcome": "ACCEPTED",
        "producer": "svm-c-controlled-restoration@0.1",
        "outside_roi_changed_pixels": outside,
        "inside_roi_changed_pixels": int(np.count_nonzero(changed)),
        "inside_roi_pixels": int(np.count_nonzero(masks["roi"])),
        "refused_frames_by_stage": refused,
        "media": media,
        "media_status": media_status,
    }


def _case_inputs(case: dict[str, Any], root: Path, role: str) -> list[Path]:
    paths = sorted(
        resolve_inside(root, entry["path"]) for entry in case["inputs"] if entry["role"] == role
    )
    if not paths:
        raise AcceptanceError(f"{case['case_id']}: missing {role!r} inputs")
    return paths


def _load_rgb_files(paths: list[Path], names: tuple[str, ...], width: int, height: int) -> Any:
    import numpy as np
    from PIL import Image  # pyright: ignore[reportMissingImports]

    if [path.name for path in paths] != list(names):
        raise AcceptanceError("RGB frames do not match the declared frame count")
    frames = []
    for path in paths:
        with Image.open(path) as image:
            if image.size != (width, height) or image.mode != "RGB":
                raise AcceptanceError(f"{path.name}: expected {width}x{height} RGB8")
            frames.append(np.array(image, dtype=np.uint8))
    return np.stack(frames)


def _load_mask_files(paths: list[Path], names: tuple[str, ...], width: int, height: int) -> Any:
    import numpy as np
    from PIL import Image  # pyright: ignore[reportMissingImports]

    if [path.name for path in paths] != list(names):
        raise AcceptanceError("Mask frames do not match the declared frame count")
    masks = []
    for path in paths:
        with Image.open(path) as image:
            if image.size != (width, height) or image.mode != "L":
                raise AcceptanceError(f"{path.name}: expected {width}x{height} gray8 mask")
            values = np.array(image, dtype=np.uint8)
        if not np.all((values == 0) | (values == 255)):
            raise AcceptanceError(f"{path.name}: mask values must be 0 or 255")
        masks.append(values != 0)
    return np.stack(masks)


def _load_repair_module() -> Any:
    path = Path(__file__).resolve().parents[2] / "prototype" / "video_restoration" / "repair.py"
    spec = importlib.util.spec_from_file_location("svm_acceptance_repair", path)
    if spec is None or spec.loader is None:
        raise AcceptanceError(f"Cannot load repair implementation at {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

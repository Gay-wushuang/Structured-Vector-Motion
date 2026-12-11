"""Controlled raster correspondence. Only frame-local geometry enters R0."""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path
from typing import Any

from svm import AdapterRequest, ArtifactKind, ArtifactStore, ProposalAcceptor, RevisionStore
from svm.adapters import TemporalCorrespondenceAdapter
from svm.adapters.temporal_correspondence import OBSERVATION_MEDIA_TYPE

from .pngio import read_png
from .util import AcceptanceError, canonical_bytes, read_json, resolve_inside


def _observe(path: Path, tick: int, probe: list[int]) -> tuple:
    import cv2
    import numpy as np

    width, height, color, pixels = read_png(path)
    if color != 0:
        raise AcceptanceError("Expected a grayscale raster")
    raster = np.frombuffer(pixels, dtype=np.uint8).reshape(height, width)
    _, _, stats, _ = cv2.connectedComponentsWithStats((raster == 200).astype(np.uint8))
    primitives = []
    for left, top, w, h, _ in stats[1:].tolist():
        primitives.append(
            {
                "observation_id": f"observation:{tick}-{left}-{top}",
                "bounds": [left, top, left + w, top + h],
                "fill": "#C8C8C8",
                "primitive_type": "rectangle",
            }
        )
    # Annotated amodal box supplies the witness for visibility only. Hidden
    # locations and subject labels are never supplied to correspondence.
    x, y, right, bottom = probe
    if right <= 0 or bottom <= 0 or x >= width or y >= height:
        state, reason = "OUT_OF_FRAME", "outside_canvas"
    elif any(item["bounds"] == probe for item in primitives):
        state, reason = "VISIBLE", None
    elif (raster[max(0, y) : min(height, bottom), max(0, x) : min(width, right)] == 96).all():
        state, reason = "OCCLUDED", "opaque_cover"
    else:
        state, reason = "UNKNOWN", "insufficient_evidence"
    return [width, height], {"tick": tick, "primitives": primitives}, state, reason


def produce_scene(case: dict, root: Path, empty_document: dict) -> dict[str, Any]:
    paths = [(item["role"], resolve_inside(root, item["path"])) for item in case["inputs"]]
    probe = read_json(next(path for role, path in paths if role == "visibility-probe"))
    files = {int(path.stem): path for role, path in paths if role == "raster-frame"}
    frames = {}
    samples = {}
    intervals = []
    for tick in probe["schedule"]:
        if tick in files:
            canvas, frames[tick], state, reason = _observe(
                files[tick], tick, probe["bounds"][str(tick)]
            )
        else:
            state, reason = "MISSING", "no_frame"
        if state == "VISIBLE":
            samples[tick] = next(
                p for p in frames[tick]["primitives"] if p["bounds"] == probe["bounds"][str(tick)]
            )
        elif (
            intervals
            and intervals[-1]["end_tick"] == tick - 1
            and intervals[-1]["state"] == state
            and intervals[-1]["reason"] == reason
        ):
            intervals[-1]["end_tick"] = tick
        else:
            intervals.append(
                {"start_tick": tick, "end_tick": tick, "state": state, "reason": reason}
            )

    store = RevisionStore.create(empty_document)
    artifacts = ArtifactStore()
    candidates = []
    # Include a pre/post probe over each gap without filling any interior tick.
    pairs = sorted(set(pairwise(frames)) | set(pairwise(samples)))
    for a, b in pairs:
        raw = artifacts.import_bytes(
            canonical_bytes(
                {
                    "schema_version": "svm-primitive-observations-0.1",
                    "canvas": canvas,
                    "frames": [frames[a], frames[b]],
                }
            ),
            media_type=OBSERVATION_MEDIA_TYPE,
            kind=ArtifactKind.REFERENCE,
        )
        req = AdapterRequest.from_store(
            store, store.head, ("document",), artifact_ids=(raw.artifact_id,)
        )
        proposal = TemporalCorrespondenceAdapter().propose(req, artifacts)
        ProposalAcceptor().accept(store, proposal, artifacts)
        evidence = artifacts.get(proposal.preview_artifacts[0].artifact_id)
        candidates.extend(json.loads(evidence.content)["candidates"])
    document = store.get_document(store.head)
    return {
        "outcome": "ACCEPTED",
        "samples": samples,
        "failure_intervals": intervals,
        "candidates": candidates,
        "frames": list(frames.values()),
        "identities": document.get("temporal_identities", []),
        "tracks": document["animation"]["content"],
    }

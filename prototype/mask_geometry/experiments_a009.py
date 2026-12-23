"""A-009 scratch experiments. All coordinates and selections are frame-local."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import mask_geometry as mg

from svm.adapters.opencv_analysis import OpenCVAnalysisAdapter
from svm.artifacts import ArtifactKind, ArtifactSnapshot, ArtifactStore
from svm.backends.polygon_set import canonicalize_polygon_set
from svm.evaluator import canonical_bytes
from svm.proposals import AdapterRequest


def candidate_supports(request: mg.MaskGeometryRequest) -> list[frozenset[mg.Pixel]]:
    """Partition a strict binary mask into disjoint pixel supports in raster order."""
    image = mg._binary_image(request)
    cv2, np = mg._opencv()
    _, labels = cv2.connectedComponents(image, connectivity=8, ltype=cv2.CV_32S)
    groups: dict[int, set[mg.Pixel]] = {}
    for y, x in zip(*np.nonzero(labels), strict=True):
        groups.setdefault(int(labels[y, x]), set()).add((int(x), int(y)))
    return [frozenset(pixels) for pixels in groups.values()]


def topology_preview(request: mg.MaskGeometryRequest) -> dict[str, Any]:
    """Measure the entire observed support, including holes. Never promote it."""
    polygons = []
    for pixels in candidate_supports(request):
        rings = mg._boundary_rings(pixels)
        # Within one connected manifold support the outer ring encloses every hole.
        exterior = max(rings, key=lambda ring: mg._ring_area((*ring, ring[0])))
        polygons.append({"exterior": exterior, "holes": [r for r in rings if r != exterior]})
    if not polygons:
        raise mg.MaskGeometryError("EMPTY_MASK", "No foreground to measure")
    return canonicalize_polygon_set(polygons)


@dataclass(frozen=True)
class FrameRecord:
    """Independent fixture manifest entry supplied by the experiment harness."""

    frame: mg.FrameSource
    analysis_artifact_id: str


def replay_analysis(
    source_png: bytes, threshold: int, polarity: str
) -> tuple[ArtifactSnapshot, ArtifactSnapshot, ArtifactSnapshot]:
    """Re-run the existing producer in a disposable in-memory store."""
    scratch = ArtifactStore()
    source = scratch.import_bytes(source_png, media_type="image/png", kind=ArtifactKind.REFERENCE)
    proposal = OpenCVAnalysisAdapter().propose(
        AdapterRequest(
            "a009-replay",
            {},
            (),
            artifact_ids=(source.artifact_id,),
            options={"threshold": threshold, "foreground": polarity, "connectivity": 8},
        ),
        scratch,
    )
    mask, analysis = (scratch.get(entry.artifact_id) for entry in proposal.preview_artifacts)
    return source, mask, analysis


def verify_replay(
    record: FrameRecord,
    source_png: bytes,
    analysis_bytes: bytes,
    request: mg.MaskGeometryRequest,
    claimed_result: dict[str, Any],
) -> None:
    mg._validate_request(request)
    if (
        record.frame != request.frame_source
        or record.analysis_artifact_id != request.analysis_artifact_id
    ):
        raise mg.MaskGeometryError(
            "FRAME_RECORD_MISMATCH", "Request differs from frozen frame record"
        )
    source, mask, analysis = replay_analysis(source_png, request.threshold, request.polarity)
    if source.artifact_id != record.frame.source_artifact_id:
        raise mg.MaskGeometryError("FRAME_BYTES_MISMATCH", "Source PNG differs from frame record")
    if analysis.artifact_id != record.analysis_artifact_id or analysis.content != analysis_bytes:
        raise mg.MaskGeometryError("ANALYSIS_MISMATCH", "Analysis differs from producer replay")
    if mask.content != request.mask_bytes:
        raise mg.MaskGeometryError("DERIVED_MASK_MISMATCH", "Mask differs from producer replay")
    if canonical_bytes(mg.mask_to_geometry(request)) != canonical_bytes(claimed_result):
        raise mg.MaskGeometryError("RESULT_MISMATCH", "Selection, geometry or provenance differs")

"""Isolated Mask -> Geometry reference prototype.

This module is an experiment. It is not SVM Core, not a public API, and not an
Adapter Proposal. It converts one explicitly selected, hole-free 8-connected
component of a binary mask into a canonical ``polygon_set`` whose boundary
follows pixel-square edges.

The prototype deliberately does not create Entities, Operations, output
bindings, Styles, Render Stack entries, Proposals, Revisions, Tracks, or
Temporal Identities. It also does not read or write a Document.

Input is an accepted-style binary mask Artifact (8-bit opaque grayscale PNG with
only 0 and 255 samples) plus caller-declared source analysis metadata. Selection
is either the mask's single connected component or the component containing an
explicit foreground seed. Multi-component masks without a seed fail closed.

Geometry convention: every foreground pixel ``(x, y)`` is the closed unit square
``[x, x+1] x [y, y+1]``. The output boundary follows pixel edges, not pixel
centers, so its area equals the selected pixel count and its bounds equal the
half-open pixel bounds ``[min_x, min_y, max_x+1, max_y+1]``. No DPI, y-flip,
half-pixel shift, or Document transform is applied.
"""

from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from typing import Any

from svm.backends.geometry import GeometryBackendError
from svm.backends.polygon_set import canonicalize_polygon_set

PROFILE_IDENTITY = "svm-mask-geometry-prototype@0.1"
ALGORITHM_IDENTITY = "svm-mask-support-polygon@0.1-prototype"
SCHEMA_VERSION = "svm-mask-geometry-prototype-0.1"
COORDINATE_CONVENTION = "pixel-square-edges@0.1"
MASK_CONVENTION = "binary-255-foreground@0.1"
CONNECTIVITY = 8
MIN_COMPONENT_PIXELS = 4
MAX_MASK_BYTES = 32 * 1024 * 1024
MAX_MASK_PIXELS = 16_000_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

Pixel = tuple[int, int]
Ring = tuple[Pixel, ...]


class MaskGeometryError(ValueError):
    """Fail-closed prototype error with a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class FrameSource:
    """Caller-declared frame locator. The prototype does not resolve it.

    ``source_artifact_id`` is the declared source frame/image Artifact ID.
    ``occurrence_id``, ``tick`` and ``frame_index`` are optional declared
    locators. This record never establishes or implies a Temporal Identity.
    """

    source_artifact_id: str
    occurrence_id: str | None = None
    tick: int | None = None
    frame_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_artifact_id": self.source_artifact_id,
            "occurrence_id": self.occurrence_id,
            "tick": self.tick,
            "frame_index": self.frame_index,
        }


@dataclass(frozen=True)
class MaskGeometryRequest:
    """Inputs for one isolated mask-to-geometry conversion.

    ``threshold`` and ``polarity`` describe the source grayscale analysis that
    produced the mask. They are recorded as declared provenance and are not
    re-derived from a source image by this prototype.
    """

    mask_bytes: bytes
    mask_artifact_id: str
    frame_source: FrameSource
    threshold: int
    polarity: str
    component_seed: tuple[int, int] | None = None
    expected_dimensions: tuple[int, int] | None = None
    expected_component_digest: str | None = None
    expected_mask_pixel_digest: str | None = None
    mask_media_type: str = "image/png"
    mask_convention: str = MASK_CONVENTION
    analysis_artifact_id: str | None = None


@dataclass(frozen=True)
class _Selection:
    width: int
    height: int
    component_count: int
    foreground_pixels: int
    label: int
    pixels: frozenset[Pixel]
    left: int
    top: int
    box_width: int
    box_height: int
    pixel_area: int
    mode: str
    seed: Pixel | None
    mask_pixel_digest: str
    component_digest: str
    ring: Ring


def mask_to_geometry(request: MaskGeometryRequest) -> dict[str, Any]:
    """Convert one selected mask component to a deterministic polygon_set.

    The returned dictionary is a prototype result record, not a Document, a
    Proposal, an Entity, or a public API object.
    """

    selection = _decode_and_select(request)
    try:
        geometry = canonicalize_polygon_set([{"exterior": selection.ring, "holes": []}])
    except GeometryBackendError as exc:
        raise MaskGeometryError("DEGENERATE_BOUNDARY", str(exc)) from exc

    polygons = geometry["polygons"]
    if len(polygons) != 1 or polygons[0]["holes"]:
        raise MaskGeometryError(
            "GEOMETRY_SELF_CHECK_FAILED",
            "prototype must emit exactly one hole-free polygon",
        )
    polygon_area = _ring_area(polygons[0]["exterior"])
    expected_bounds = [
        selection.left,
        selection.top,
        selection.left + selection.box_width,
        selection.top + selection.box_height,
    ]
    if (
        abs(polygon_area - selection.pixel_area) > 1e-9
        or list(geometry["bounds"]) != expected_bounds
    ):
        raise MaskGeometryError(
            "GEOMETRY_SELF_CHECK_FAILED",
            "polygon area or bounds do not match the selected pixel support",
        )

    coordinate_space = {
        "kind": "raster-pixel",
        "width": selection.width,
        "height": selection.height,
        "origin": "upper-left",
        "axes": "x-right-y-down",
        "unit": "pixel",
        "sample_convention": COORDINATE_CONVENTION,
        "transform": None,
        "note": "No DPI, y-flip, half-pixel shift, or Document transform is applied.",
    }
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "profile_identity": PROFILE_IDENTITY,
        "algorithm_identity": ALGORITHM_IDENTITY,
        "coordinate_space": coordinate_space,
        "mask": {
            "artifact_id": request.mask_artifact_id,
            "content_hash": _content_hash(request.mask_bytes),
            "media_type": request.mask_media_type,
            "width": selection.width,
            "height": selection.height,
            "pixel_digest": selection.mask_pixel_digest,
            "mask_convention": MASK_CONVENTION,
            "foreground_pixels": selection.foreground_pixels,
            "component_count": selection.component_count,
        },
        "source_analysis": {
            "threshold": request.threshold,
            "polarity": request.polarity,
            "analysis_artifact_id": request.analysis_artifact_id,
            "verification": "caller-declared; not resolved by this prototype",
        },
        "frame_source": request.frame_source.to_dict(),
        "selection": {
            "mode": selection.mode,
            "component_seed": list(selection.seed) if selection.seed is not None else None,
            "pixel_area": selection.pixel_area,
            "bounds": expected_bounds,
            "component_digest": selection.component_digest,
            "component_count": selection.component_count,
        },
        "geometry": geometry,
        "checks": {
            "polygon_count": 1,
            "hole_count": 0,
            "vertex_count": len(polygons[0]["exterior"]) - 1,
            "pixel_area": selection.pixel_area,
            "polygon_area": polygon_area,
            "area_matches": True,
            "bounds_match_pixel_bounds": True,
        },
    }

    geometry_payload = {
        "profile_identity": PROFILE_IDENTITY,
        "algorithm_identity": ALGORITHM_IDENTITY,
        "coordinate_space": coordinate_space,
        "mask_pixel_digest": selection.mask_pixel_digest,
        "component_digest": selection.component_digest,
        "pixel_area": selection.pixel_area,
        "geometry": geometry,
    }
    result_payload = {key: value for key, value in result.items() if key != "digests"}
    result["digests"] = {
        "geometry_digest": _canonical_digest(geometry_payload),
        "result_digest": _canonical_digest(result_payload),
    }
    return result


def verify_geometry_against_mask(
    request: MaskGeometryRequest, result: dict[str, Any]
) -> dict[str, Any]:
    """Independently compare a result polygon against the selected pixel support.

    This checks area, half-open bounds, and pixel-center membership. It is a
    review/test utility; it does not create or mutate geometry.
    """

    selection = _decode_and_select(request)
    geometry = result.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("kind") != "polygon_set":
        raise MaskGeometryError("VERIFICATION_FAILED", "result has no polygon_set")
    polygons = geometry.get("polygons")
    if not isinstance(polygons, list) or len(polygons) != 1:
        raise MaskGeometryError("VERIFICATION_FAILED", "result must contain one polygon")
    polygon = polygons[0]
    if not isinstance(polygon, dict) or polygon.get("holes"):
        raise MaskGeometryError("VERIFICATION_FAILED", "result must not contain holes")
    ring = polygon.get("exterior")
    if not isinstance(ring, list) or len(ring) < 4:
        raise MaskGeometryError("VERIFICATION_FAILED", "result exterior ring is invalid")

    expected_bounds = [
        selection.left,
        selection.top,
        selection.left + selection.box_width,
        selection.top + selection.box_height,
    ]
    if result.get("selection", {}).get("pixel_area") != selection.pixel_area:
        raise MaskGeometryError("VERIFICATION_FAILED", "selected pixel area drifted")
    if result.get("selection", {}).get("bounds") != expected_bounds:
        raise MaskGeometryError("VERIFICATION_FAILED", "selected bounds drifted")
    if result.get("selection", {}).get("component_digest") != selection.component_digest:
        raise MaskGeometryError("VERIFICATION_FAILED", "selected component digest drifted")
    if result.get("mask", {}).get("artifact_id") != request.mask_artifact_id:
        raise MaskGeometryError("VERIFICATION_FAILED", "mask artifact ID drifted")
    if result.get("mask", {}).get("pixel_digest") != selection.mask_pixel_digest:
        raise MaskGeometryError("VERIFICATION_FAILED", "mask pixel digest drifted")
    if list(geometry.get("bounds", [])) != expected_bounds:
        raise MaskGeometryError("VERIFICATION_FAILED", "polygon bounds do not match pixels")

    polygon_area = _ring_area(ring)
    if abs(polygon_area - selection.pixel_area) > 1e-9:
        raise MaskGeometryError("VERIFICATION_FAILED", "polygon area does not match pixels")

    selected_centers = 0
    for x, y in selection.pixels:
        if not _point_in_ring((x + 0.5, y + 0.5), ring):
            raise MaskGeometryError(
                "VERIFICATION_FAILED", f"selected pixel center ({x}, {y}) is outside"
            )
        selected_centers += 1

    background_centers = 0
    for y in range(
        max(0, selection.top - 1), min(selection.height, selection.top + selection.box_height + 1)
    ):
        for x in range(
            max(0, selection.left - 1),
            min(selection.width, selection.left + selection.box_width + 1),
        ):
            if (x, y) in selection.pixels:
                continue
            if _point_in_ring((x + 0.5, y + 0.5), ring):
                raise MaskGeometryError(
                    "VERIFICATION_FAILED", f"background pixel center ({x}, {y}) is inside"
                )
            background_centers += 1

    return {
        "verified": True,
        "pixel_area": selection.pixel_area,
        "polygon_area": polygon_area,
        "selected_centers_inside": selected_centers,
        "background_centers_outside": background_centers,
        "bounds": expected_bounds,
    }


def _binary_image(request: MaskGeometryRequest) -> Any:
    _validate_request(request)
    content = request.mask_bytes
    if len(content) > MAX_MASK_BYTES:
        raise MaskGeometryError("MASK_TOO_LARGE", "Mask exceeds the 32 MiB prototype limit")
    width, height, bit_depth, color_type, interlace = _png_header(content)
    if width * height > MAX_MASK_PIXELS:
        raise MaskGeometryError("MASK_TOO_LARGE", "Mask exceeds the 16 megapixel prototype limit")
    if bit_depth != 8 or color_type != 0 or interlace != 0:
        raise MaskGeometryError(
            "UNSUPPORTED_PNG_FORMAT",
            "Mask must be a non-interlaced 8-bit opaque grayscale PNG",
        )
    if request.expected_dimensions is not None and request.expected_dimensions != (width, height):
        raise MaskGeometryError(
            "DIMENSION_MISMATCH",
            f"declared dimensions {request.expected_dimensions} != mask {(width, height)}",
        )

    cv2, np = _opencv()
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.shape != (height, width) or image.dtype != np.uint8:
        raise MaskGeometryError("INVALID_PNG", "OpenCV could not decode the declared mask")
    if not bool(np.all((image == 0) | (image == 255))):
        raise MaskGeometryError("NON_BINARY_MASK", "Mask samples must be exactly 0 or 255")

    return image


def _decode_and_select(request: MaskGeometryRequest) -> _Selection:
    image = _binary_image(request)
    height, width = image.shape
    cv2, np = _opencv()
    foreground = image == 255
    foreground_pixels = int(np.count_nonzero(foreground))
    if foreground_pixels == 0:
        raise MaskGeometryError("EMPTY_MASK", "Mask has no foreground pixels")
    if foreground_pixels == width * height:
        raise MaskGeometryError("FULL_FOREGROUND_MASK", "Full foreground is treated as clipped")

    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        foreground.astype(np.uint8), connectivity=CONNECTIVITY, ltype=cv2.CV_32S
    )
    component_count = int(count) - 1
    if request.component_seed is None:
        if component_count > 1:
            raise MaskGeometryError(
                "MULTIPLE_COMPONENTS",
                "Multiple connected components require an explicit foreground seed",
            )
        label = 1
        mode = "single-component"
        seed = None
    else:
        seed_x, seed_y = request.component_seed
        if not (0 <= seed_x < width and 0 <= seed_y < height):
            raise MaskGeometryError("SEED_OUT_OF_BOUNDS", "Component seed is outside the mask")
        label = int(labels[seed_y, seed_x])
        if label == 0:
            raise MaskGeometryError("SEED_NOT_FOREGROUND", "Component seed is background")
        mode = "explicit-seed"
        seed = (seed_x, seed_y)

    left = int(stats[label, cv2.CC_STAT_LEFT])
    top = int(stats[label, cv2.CC_STAT_TOP])
    box_width = int(stats[label, cv2.CC_STAT_WIDTH])
    box_height = int(stats[label, cv2.CC_STAT_HEIGHT])
    pixel_area = int(stats[label, cv2.CC_STAT_AREA])
    if pixel_area < MIN_COMPONENT_PIXELS:
        raise MaskGeometryError(
            "DEGENERATE_COMPONENT",
            f"Component has {pixel_area} pixels; "
            f"prototype requires at least {MIN_COMPONENT_PIXELS}",
        )
    if left == 0 or top == 0 or left + box_width >= width or top + box_height >= height:
        raise MaskGeometryError(
            "BORDER_TOUCHING_COMPONENT",
            "Border-touching components are rejected as potentially clipped",
        )

    pixels = _pixels_for_label(labels, label, np)
    crop = (labels[top : top + box_height, left : left + box_width] == label).astype(np.uint8)
    four_count, _ = cv2.connectedComponents(crop, connectivity=4, ltype=cv2.CV_32S)
    if int(four_count) - 1 != 1:
        raise MaskGeometryError(
            "NON_MANIFOLD_SUPPORT",
            "Selected 8-connected component is not a single 4-connected support domain",
        )

    mask_pixel_digest = _mask_pixel_digest(image, width, height, np)
    component_digest = _component_digest(pixels, left, top, box_width, box_height)
    if (
        request.expected_mask_pixel_digest is not None
        and request.expected_mask_pixel_digest != mask_pixel_digest
    ):
        raise MaskGeometryError(
            "MASK_PIXEL_DIGEST_MISMATCH", "Declared mask pixel digest does not match bytes"
        )
    if (
        request.expected_component_digest is not None
        and request.expected_component_digest != component_digest
    ):
        raise MaskGeometryError(
            "COMPONENT_DIGEST_MISMATCH", "Declared component digest does not match selection"
        )

    rings = _boundary_rings(pixels)
    if len(rings) != 1:
        raise MaskGeometryError(
            "HOLE_NOT_SUPPORTED",
            "Selected component must have exactly one boundary ring and no holes",
        )
    _reject_enclosing_component(
        labels, stats, label, (left, top, left + box_width, top + box_height), np
    )
    return _Selection(
        width=width,
        height=height,
        component_count=component_count,
        foreground_pixels=foreground_pixels,
        label=label,
        pixels=pixels,
        left=left,
        top=top,
        box_width=box_width,
        box_height=box_height,
        pixel_area=pixel_area,
        mode=mode,
        seed=seed,
        mask_pixel_digest=mask_pixel_digest,
        component_digest=component_digest,
        ring=rings[0],
    )


def _validate_request(request: MaskGeometryRequest) -> None:
    if not isinstance(request, MaskGeometryRequest):
        raise MaskGeometryError("INVALID_REQUEST", "Request type is invalid")
    if not isinstance(request.mask_bytes, bytes) or not request.mask_bytes:
        raise MaskGeometryError("INVALID_REQUEST", "mask_bytes must be non-empty bytes")
    if not _is_prefixed_hex(request.mask_artifact_id, "artifact:"):
        raise MaskGeometryError("INVALID_REQUEST", "mask_artifact_id must be artifact:<sha256>")
    expected_artifact_id = "artifact:" + hashlib.sha256(request.mask_bytes).hexdigest()
    if request.mask_artifact_id != expected_artifact_id:
        raise MaskGeometryError(
            "MASK_ARTIFACT_ID_MISMATCH", "mask_artifact_id does not match mask bytes"
        )
    if request.mask_media_type != "image/png":
        raise MaskGeometryError("UNSUPPORTED_MEDIA_TYPE", "Mask media type must be image/png")
    if request.mask_convention != MASK_CONVENTION:
        raise MaskGeometryError(
            "UNSUPPORTED_MASK_CONVENTION",
            f"Only {MASK_CONVENTION} is supported; 0-foreground masks are not reinterpreted",
        )
    if not isinstance(request.frame_source, FrameSource):
        raise MaskGeometryError("INVALID_REQUEST", "frame_source must be a FrameSource")
    frame = request.frame_source
    if not isinstance(frame.source_artifact_id, str) or not frame.source_artifact_id:
        raise MaskGeometryError("INVALID_REQUEST", "frame source artifact ID is empty")
    if frame.occurrence_id is not None and (
        not isinstance(frame.occurrence_id, str) or not frame.occurrence_id
    ):
        raise MaskGeometryError("INVALID_REQUEST", "frame occurrence ID is invalid")
    for name, value in (("tick", frame.tick), ("frame_index", frame.frame_index)):
        if value is not None and (type(value) is not int or value < 0):
            raise MaskGeometryError("INVALID_REQUEST", f"frame {name} must be a non-negative int")
    if type(request.threshold) is not int or not 0 <= request.threshold <= 255:
        raise MaskGeometryError("INVALID_THRESHOLD", "threshold must be an integer in [0, 255]")
    if request.polarity not in {"dark", "light"}:
        raise MaskGeometryError("INVALID_POLARITY", "polarity must be dark or light")
    if request.component_seed is not None and (
        not isinstance(request.component_seed, tuple)
        or len(request.component_seed) != 2
        or any(type(value) is not int or value < 0 for value in request.component_seed)
    ):
        raise MaskGeometryError("INVALID_REQUEST", "component_seed must be two non-negative ints")
    if request.expected_dimensions is not None and (
        not isinstance(request.expected_dimensions, tuple)
        or len(request.expected_dimensions) != 2
        or any(type(value) is not int or value <= 0 for value in request.expected_dimensions)
    ):
        raise MaskGeometryError("INVALID_REQUEST", "expected_dimensions must be two positive ints")
    for name, value in (
        ("expected_component_digest", request.expected_component_digest),
        ("expected_mask_pixel_digest", request.expected_mask_pixel_digest),
    ):
        if value is not None and not _is_prefixed_hex(value, "sha256:"):
            raise MaskGeometryError("INVALID_REQUEST", f"{name} must be sha256:<hex>")
    if request.analysis_artifact_id is not None and (
        not isinstance(request.analysis_artifact_id, str) or not request.analysis_artifact_id
    ):
        raise MaskGeometryError("INVALID_REQUEST", "analysis_artifact_id is invalid")


def _png_header(content: bytes) -> tuple[int, int, int, int, int]:
    if len(content) < 29 or content[:8] != PNG_SIGNATURE or content[12:16] != b"IHDR":
        raise MaskGeometryError("INVALID_PNG", "Mask bytes must contain a PNG IHDR")
    width, height = struct.unpack(">II", content[16:24])
    if width == 0 or height == 0:
        raise MaskGeometryError("INVALID_DIMENSIONS", "PNG dimensions must be positive")
    bit_depth = content[24]
    color_type = content[25]
    compression = content[26]
    filter_method = content[27]
    interlace = content[28]
    if compression != 0 or filter_method != 0:
        raise MaskGeometryError("UNSUPPORTED_PNG_FORMAT", "Unsupported PNG compression or filter")
    offset = 8
    while offset + 12 <= len(content):
        length = struct.unpack(">I", content[offset : offset + 4])[0]
        end = offset + 12 + length
        if end > len(content):
            raise MaskGeometryError("INVALID_PNG", "PNG contains a truncated chunk")
        chunk_type = content[offset + 4 : offset + 8]
        if chunk_type == b"tRNS":
            raise MaskGeometryError("UNSUPPORTED_PNG_FORMAT", "PNG transparency is not supported")
        offset = end
        if chunk_type == b"IEND":
            break
    return width, height, bit_depth, color_type, interlace


def _opencv() -> tuple[Any, Any]:
    try:
        import cv2  # pyright: ignore[reportMissingImports]
        import numpy as np
    except ImportError as exc:
        raise MaskGeometryError(
            "MISSING_DEPENDENCY",
            "Mask geometry prototype requires the 'analysis' optional dependency",
        ) from exc
    return cv2, np


def _pixels_for_label(labels: Any, label: int, np: Any) -> frozenset[Pixel]:
    ys, xs = np.nonzero(labels == label)
    return frozenset(zip(xs.tolist(), ys.tolist(), strict=True))


def _boundary_rings(pixels: frozenset[Pixel] | set[Pixel]) -> list[Ring]:
    outgoing: dict[Pixel, list[Pixel]] = {}
    incoming: dict[Pixel, int] = {}

    def add_edge(start: Pixel, end: Pixel) -> None:
        outgoing.setdefault(start, []).append(end)
        incoming[end] = incoming.get(end, 0) + 1

    for x, y in pixels:
        # Directed pixel-square edges; canonicalization fixes the final winding.
        if (x, y - 1) not in pixels:
            add_edge((x, y), (x + 1, y))
        if (x + 1, y) not in pixels:
            add_edge((x + 1, y), (x + 1, y + 1))
        if (x, y + 1) not in pixels:
            add_edge((x + 1, y + 1), (x, y + 1))
        if (x - 1, y) not in pixels:
            add_edge((x, y + 1), (x, y))

    for vertex, ends in outgoing.items():
        if len(ends) != 1 or incoming.get(vertex, 0) != 1:
            raise MaskGeometryError(
                "NON_MANIFOLD_BOUNDARY", "Boundary vertex does not join exactly one in and out edge"
            )
    for vertex in incoming:
        if vertex not in outgoing:
            raise MaskGeometryError("NON_MANIFOLD_BOUNDARY", "Boundary contains a dangling edge")

    rings: list[Ring] = []
    visited: set[Pixel] = set()
    for start in sorted(outgoing):
        if start in visited:
            continue
        ring: list[Pixel] = []
        current = start
        while True:
            if current in visited:
                raise MaskGeometryError(
                    "NON_MANIFOLD_BOUNDARY", "Boundary does not form simple rings"
                )
            visited.add(current)
            ring.append(current)
            following = outgoing[current][0]
            if following == start:
                break
            if following not in outgoing:
                raise MaskGeometryError("NON_MANIFOLD_BOUNDARY", "Boundary ring is open")
            current = following
        rings.append(tuple(ring))
    if len(visited) != len(outgoing):
        raise MaskGeometryError("NON_MANIFOLD_BOUNDARY", "Boundary has multiple components")
    return rings


def _reject_enclosing_component(
    labels: Any,
    stats: Any,
    selected_label: int,
    selected_bounds: tuple[int, int, int, int],
    np: Any,
) -> None:
    for other in range(1, len(stats)):
        if other == selected_label:
            continue
        # OpenCV stats columns are left, top, width, height, area.
        left = int(stats[other, 0])
        top = int(stats[other, 1])
        width = int(stats[other, 2])
        height = int(stats[other, 3])
        other_bounds = (left, top, left + width, top + height)
        if not _strictly_contains(other_bounds, selected_bounds):
            continue
        other_pixels = _pixels_for_label(labels, other, np)
        try:
            other_rings = _boundary_rings(other_pixels)
        except MaskGeometryError as exc:
            raise MaskGeometryError(
                "ENCLOSING_COMPONENT_UNDECIDABLE",
                "Cannot determine whether another component encloses the selection",
            ) from exc
        if len(other_rings) > 1:
            raise MaskGeometryError(
                "NESTED_COMPONENT",
                "Selected component lies inside another component's hole",
            )


def _strictly_contains(outer: tuple[int, int, int, int], inner: tuple[int, int, int, int]) -> bool:
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and outer[2] >= inner[2]
        and outer[3] >= inner[3]
        and outer != inner
    )


def _component_digest(
    pixels: frozenset[Pixel], left: int, top: int, width: int, height: int
) -> str:
    digest = hashlib.sha256()
    digest.update(b"svm-component-pixel-set-v0.1\x00")
    digest.update(struct.pack(">II", width, height))
    for x, y in sorted(pixels, key=lambda point: (point[1], point[0])):
        digest.update(struct.pack(">II", x - left, y - top))
    return f"sha256:{digest.hexdigest()}"


def _mask_pixel_digest(image: Any, width: int, height: int, np: Any) -> str:
    digest = hashlib.sha256()
    digest.update(b"svm-mask-pixels-v0.1\x00")
    digest.update(struct.pack(">II", width, height))
    digest.update(np.ascontiguousarray(image, dtype=np.uint8).tobytes())
    return f"sha256:{digest.hexdigest()}"


def _ring_area(ring: list[list[float]] | Ring) -> float:
    points = list(ring[:-1])
    if len(points) < 3:
        raise MaskGeometryError("VERIFICATION_FAILED", "Ring has fewer than three vertices")
    return abs(
        0.5
        * sum(
            left[0] * right[1] - right[0] * left[1]
            for left, right in zip(points, points[1:] + points[:1], strict=True)
        )
    )


def _point_in_ring(point: tuple[float, float], ring: list[list[float]]) -> bool:
    x, y = point
    points = ring[:-1]
    inside = False
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        if (y1 > y) != (y2 > y):
            crossing = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < crossing:
                inside = not inside
    return inside


def _is_prefixed_hex(value: Any, prefix: str) -> bool:
    if not isinstance(value, str) or not value.startswith(prefix):
        return False
    body = value[len(prefix) :]
    return len(body) == 64 and all(character in "0123456789abcdef" for character in body)


def _content_hash(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def _canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f"sha256:{hashlib.sha256(encoded.encode('utf-8')).hexdigest()}"

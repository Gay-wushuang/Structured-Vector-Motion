"""A-011 native-contour and large-mask performance experiments.

The module compares OpenCV ``findContours`` (pixel-center boundary) with the
existing Python-set pixel-square boundary. It is an isolated prototype: no
Entity, Document, Render Stack, Track, or public API is created.

Native contours are measured as an alternative *evidence producer*, not as a
replacement for the existing geometry semantics. The experiment never changes
``mask_geometry.mask_to_geometry`` or ``topology_preview``.
"""

from __future__ import annotations

import statistics
import time
import tracemalloc
from typing import Any

import experiments_a010 as exp10
import mask_geometry as mg

from svm.backends.geometry import GeometryBackendError
from svm.backends.polygon_set import canonicalize_polygon_set

PYTHON_SET_FOREGROUND_LIMIT = 5_000_000
CHAIN_APPROX = "simple"


class A011Error(RuntimeError):
    pass


class A011ResourceLimit(A011Error):
    pass


def _validate_binary_mask(mask: Any) -> None:
    cv2, np = mg._opencv()
    if getattr(mask, "ndim", 0) != 2 or mask.dtype != np.uint8:
        raise A011Error("NATIVE_INVALID_MASK")
    if not bool(np.all((mask == 0) | (mask == 255))):
        raise A011Error("NON_BINARY_MASK")


def native_geometry(mask: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract a polygon_set with OpenCV ``findContours(RETR_TREE)``.

    Contour points are boundary-pixel centers, so the resulting area is the
    pixel-center polygon area, not the pixel-square support area.
    """
    cv2, np = mg._opencv()
    _validate_binary_mask(mask)
    foreground = int(np.count_nonzero(mask == 255))
    if foreground == 0:
        raise A011Error("EMPTY_MASK")
    contours, hierarchy = cv2.findContours(mask.copy(), cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None or not contours:
        raise A011Error("NATIVE_NO_CONTOURS")
    tree = hierarchy[0]
    depths = [_depth(index, tree) for index in range(len(contours))]
    raw_polygons: list[dict[str, Any]] = []
    raw_hole_counts: list[int] = []
    skipped_polygons = 0
    skipped_holes = 0
    for index, contour in enumerate(contours):
        if depths[index] % 2 != 0:
            continue
        exterior = contour.reshape(-1, 2).tolist()
        if len(exterior) < 3 or mg._ring_area((*exterior, exterior[0])) <= 0:
            skipped_polygons += 1
            continue
        holes = []
        degenerate_hole = False
        for child in _children(index, tree):
            if depths[child] != depths[index] + 1:
                continue
            hole = contours[child].reshape(-1, 2).tolist()
            if len(hole) < 3 or mg._ring_area((*hole, hole[0])) <= 0:
                skipped_holes += 1
                degenerate_hole = True
                continue
            holes.append(hole)
        if degenerate_hole:
            skipped_polygons += 1
            continue
        raw_polygons.append({"exterior": exterior, "holes": holes})
        raw_hole_counts.append(len(holes))
    polygons: list[dict[str, Any]] = []
    hole_counts: list[int] = []
    for polygon, count in zip(raw_polygons, raw_hole_counts, strict=True):
        try:
            canonical = canonicalize_polygon_set([polygon])
        except GeometryBackendError:
            skipped_polygons += 1
            continue
        polygons.append(canonical["polygons"][0])
        hole_counts.append(count)
    if not polygons:
        raise A011Error("NATIVE_DEGENERATE_CONTOUR")
    try:
        geometry = canonicalize_polygon_set(polygons)
    except GeometryBackendError as exc:
        raise A011Error(f"NATIVE_CANONICALIZE_FAILED: {exc}") from exc
    meta = {
        "contour_count": len(contours),
        "exterior_count": sum(1 for depth in depths if depth % 2 == 0),
        "hole_count": sum(1 for depth in depths if depth % 2 == 1),
        "polygon_count": len(polygons),
        "hole_counts": hole_counts,
        "max_depth": max(depths),
        "hierarchy_levels": max(depths) // 2 + 1,
        "foreground_pixels": foreground,
        "approx": CHAIN_APPROX,
        "skipped_polygons": skipped_polygons,
        "skipped_holes": skipped_holes,
    }
    return geometry, meta


def python_set_geometry(
    mask: Any, *, max_foreground: int = PYTHON_SET_FOREGROUND_LIMIT
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Existing Python-set pixel-square boundary, with a safety guard."""
    cv2, np = mg._opencv()
    _validate_binary_mask(mask)
    foreground = int(np.count_nonzero(mask == 255))
    if foreground > max_foreground:
        raise A011ResourceLimit(
            f"foreground {foreground} exceeds Python-set budget {max_foreground}"
        )
    _, labels = cv2.connectedComponents(mask, connectivity=8, ltype=cv2.CV_32S)
    groups: dict[int, set[mg.Pixel]] = {}
    for y, x in zip(*np.nonzero(labels), strict=True):
        groups.setdefault(int(labels[y, x]), set()).add((int(x), int(y)))
    polygons = []
    hole_counts = []
    for pixels in groups.values():
        rings = mg._boundary_rings(frozenset(pixels))
        exterior = max(rings, key=lambda ring: mg._ring_area((*ring, ring[0])))
        holes = [ring for ring in rings if ring != exterior]
        polygons.append({"exterior": exterior, "holes": holes})
        hole_counts.append(len(holes))
    if not polygons:
        raise A011Error("EMPTY_MASK")
    geometry = canonicalize_polygon_set(polygons)
    return geometry, {
        "polygon_count": len(polygons),
        "hole_counts": hole_counts,
        "foreground_pixels": foreground,
        "component_count": len(groups),
    }


def geometry_stats(geometry: dict[str, Any], mask: Any) -> dict[str, Any]:
    cv2, np = mg._opencv()
    foreground = int(np.count_nonzero(mask == 255))
    area = exp10.polygon_set_area(geometry)
    x, y, width, height = cv2.boundingRect(mask)
    pixel_bounds = [x, y, x + width, y + height]
    vertex_count = sum(
        len(polygon["exterior"]) - 1 + sum(len(hole) - 1 for hole in polygon["holes"])
        for polygon in geometry["polygons"]
    )
    return {
        "foreground_pixels": foreground,
        "polygon_area": area,
        "area_error": (area - foreground) / foreground if foreground else 0.0,
        "bounds": list(geometry["bounds"]),
        "pixel_bounds": pixel_bounds,
        "bounds_match": list(geometry["bounds"]) == [float(value) for value in pixel_bounds],
        "polygon_count": len(geometry["polygons"]),
        "vertex_count": vertex_count,
        "hole_counts": [len(polygon["holes"]) for polygon in geometry["polygons"]],
    }


def measure(function: Any) -> dict[str, Any]:
    tracemalloc.start()
    start = time.perf_counter()
    try:
        result = function()
    finally:
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return {"result": result, "seconds": elapsed, "peak_python_bytes": peak}


def solid_square(size: int, margin: int = 2) -> Any:
    _, np = mg._opencv()
    mask = np.zeros((size, size), dtype=np.uint8)
    mask[margin : size - margin, margin : size - margin] = 255
    return mask


def frame_with_object(size: int, object_size: int = 512, margin: int = 2) -> Any:
    _, np = mg._opencv()
    mask = np.zeros((size, size), dtype=np.uint8)
    mask[margin : margin + object_size, margin : margin + object_size] = 255
    return mask


def native_metrics(mask: Any, repeats: int = 1) -> dict[str, Any]:
    runs = [measure(lambda: native_geometry(mask)) for _ in range(repeats)]
    geometry, meta = runs[-1]["result"]
    stats = geometry_stats(geometry, mask)
    seconds = [run["seconds"] for run in runs]
    peaks = [run["peak_python_bytes"] for run in runs]
    return {
        **meta,
        **stats,
        "seconds": statistics.median(seconds),
        "seconds_min": min(seconds),
        "seconds_max": max(seconds),
        "peak_python_bytes": max(peaks),
        "raster_bytes": int(mask.nbytes),
    }


def python_set_metrics(mask: Any) -> dict[str, Any]:
    measured = measure(lambda: python_set_geometry(mask))
    geometry, meta = measured["result"]
    stats = geometry_stats(geometry, mask)
    return {
        **meta,
        **stats,
        "seconds": measured["seconds"],
        "peak_python_bytes": measured["peak_python_bytes"],
        "raster_bytes": int(mask.nbytes),
    }


def performance_rows(
    sizes: tuple[int, ...] = (512, 1024, 2048, 4096),
) -> list[dict[str, Any]]:
    rows = []
    for size in sizes:
        mask = solid_square(size)
        native = native_metrics(mask, repeats=5)
        row: dict[str, Any] = {
            "size": size,
            "shape": "solid-square",
            "native": native,
        }
        try:
            row["python_set"] = python_set_metrics(mask)
        except A011ResourceLimit as error:
            row["python_set"] = {"skipped": str(error)}
        if size == 4096:
            frame = frame_with_object(size, 512)
            row["python_set_frame_with_object"] = python_set_metrics(frame)
            row["native_frame_with_object"] = native_metrics(frame)
        rows.append(row)
    return rows


def comparison_at(size: int = 512) -> dict[str, Any]:
    mask = solid_square(size)
    native = native_metrics(mask)
    python_set = python_set_metrics(mask)
    return {
        "size": size,
        "native": native,
        "python_set": python_set,
        "area_delta": python_set["polygon_area"] - native["polygon_area"],
        "bounds_delta": [
            python_set["bounds"][index] - native["bounds"][index] for index in range(4)
        ],
    }


def hierarchy_fixture() -> dict[str, Any]:
    fixture = exp10.concentric_nesting()
    native = native_metrics(fixture["mask"])
    python_set = python_set_metrics(fixture["mask"])
    return {
        "expected_levels": fixture["levels"],
        "expected_pixels": fixture["expected_pixels"],
        "native": native,
        "python_set": python_set,
    }


def adhesion_fixture() -> dict[str, Any]:
    fixture = exp10.adhesion_fixture()
    native = native_metrics(fixture["mask"])
    python_set = python_set_metrics(fixture["mask"])
    return {
        "annotated_objects": 2,
        "native": native,
        "python_set": python_set,
        "object_count_error": 2 - native["polygon_count"],
    }


def border_fixture() -> dict[str, Any]:
    _, np = mg._opencv()
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[1:5, 0:4] = 255
    native = native_metrics(mask)
    python_set = python_set_metrics(mask)
    request = exp10.make_request(mask, exp10.load_annotations(), seed=(1, 1))
    try:
        mg.mask_to_geometry(request)
        strict_status = "accepted"
    except mg.MaskGeometryError as error:
        strict_status = error.code
    return {"native": native, "python_set": python_set, "strict_status": strict_status}


def thin_fixture() -> dict[str, Any]:
    _, np = mg._opencv()
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[3, 1:7] = 255
    try:
        native_geometry(mask)
        native_status = "accepted"
    except A011Error as error:
        native_status = str(error)
    python_set = python_set_metrics(mask)
    return {"native_status": native_status, "python_set": python_set}


def scene_comparison() -> dict[str, Any]:
    annotations = exp10.load_annotations()
    gray, _ = exp10.render_scene(annotations)
    mask = exp10.binary_mask(gray)
    native = native_metrics(mask)
    python_set = python_set_metrics(mask)
    return {
        "native": native,
        "python_set": python_set,
        "area_delta": python_set["polygon_area"] - native["polygon_area"],
        "vertex_delta": python_set["vertex_count"] - native["vertex_count"],
    }


def run_all(*, include_performance: bool = True) -> dict[str, Any]:
    return {
        "comparison_512": comparison_at(512),
        "hierarchy": hierarchy_fixture(),
        "adhesion": adhesion_fixture(),
        "border": border_fixture(),
        "thin": thin_fixture(),
        "scene": scene_comparison(),
        "performance": performance_rows() if include_performance else [],
    }


def _depth(index: int, hierarchy: Any) -> int:
    depth = 0
    parent = int(hierarchy[index][3])
    while parent != -1:
        depth += 1
        parent = int(hierarchy[parent][3])
    return depth


def _children(index: int, hierarchy: Any) -> list[int]:
    children = []
    child = int(hierarchy[index][2])
    while child != -1:
        children.append(child)
        child = int(hierarchy[child][0])
    return children

"""A-014 geometry completeness, producer selection, fallback and scaling.

This module is an isolated prototype. It verifies whether the pixel-edge
reference geometry and OpenCV native contour geometry are complete for the
input mask, chooses a producer only when its verification passes, and records
cross-resolution time and memory. It never creates a Document, Entity,
Operation, Proposal, Revision, Render Stack, Track, or public API object.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import experiments_a010 as exp10
import experiments_a011 as exp11
import experiments_a012 as exp12
import mask_geometry as mg

PIXEL_EDGE_FOREGROUND_LIMIT = 200_000
NATIVE_AREA_TOLERANCE = 0.01
COVERAGE_POINT_LIMIT = 50_000
BOUNDARY_TOLERANCE_PX = 0.5
NATIVE_HOLE_TOLERANCE_PX = 0.25
GEOMETRY_TOLERANCE = 1e-9


class A014Error(RuntimeError):
    pass


def _validate_mask(mask: Any) -> None:
    _, np = mg._opencv()
    if getattr(mask, "ndim", 0) != 2 or mask.dtype != np.uint8:
        raise A014Error("INVALID_MASK: 2D uint8 required")
    if not bool(np.all((mask == 0) | (mask == 255))):
        raise A014Error("NON_BINARY_MASK: samples must be 0 or 255")


def mask_facts(mask: Any) -> dict[str, Any]:
    """Deterministic structural facts used for warnings and policy decisions."""

    cv2, np = mg._opencv()
    height, width = mask.shape
    foreground = int(np.count_nonzero(mask == 255))
    border_touching = bool(
        np.any(mask[0, :] == 255)
        or np.any(mask[-1, :] == 255)
        or np.any(mask[:, 0] == 255)
        or np.any(mask[:, -1] == 255)
    )
    if foreground == 0:
        return {
            "width": width,
            "height": height,
            "foreground_pixels": 0,
            "foreground_ratio": 0.0,
            "empty": True,
            "full_foreground": False,
            "components4": 0,
            "components8": 0,
            "diagonal_touching": False,
            "min_component_pixels": 0,
            "max_component_pixels": 0,
            "degenerate_components": 0,
            "single_pixel_components": 0,
            "border_touching": border_touching,
        }
    count4, _ = cv2.connectedComponents(mask, connectivity=4)
    count8, labels8 = cv2.connectedComponents(mask, connectivity=8)
    sizes = [
        int(size)
        for label, size in enumerate(np.bincount(labels8.ravel()))
        if label != 0 and size > 0
    ]
    return {
        "width": width,
        "height": height,
        "foreground_pixels": foreground,
        "foreground_ratio": foreground / (width * height),
        "empty": False,
        "full_foreground": foreground == width * height,
        "components4": count4 - 1,
        "components8": count8 - 1,
        "diagonal_touching": (count4 - 1) != (count8 - 1),
        "min_component_pixels": min(sizes) if sizes else 0,
        "max_component_pixels": max(sizes) if sizes else 0,
        "degenerate_components": sum(1 for size in sizes if size < 4),
        "single_pixel_components": sum(1 for size in sizes if size == 1),
        "border_touching": border_touching,
    }


def _ring_points(
    ring: list[list[float]] | tuple[tuple[int, int], ...],
) -> list[tuple[float, float]]:
    points = [(float(point[0]), float(point[1])) for point in ring]
    if len(points) > 1 and points[0] == points[-1]:
        points = points[:-1]
    return points


def _orientation(
    point_a: tuple[float, float],
    point_b: tuple[float, float],
    point_c: tuple[float, float],
) -> int:
    value = (point_b[0] - point_a[0]) * (point_c[1] - point_a[1]) - (point_b[1] - point_a[1]) * (
        point_c[0] - point_a[0]
    )
    if abs(value) <= GEOMETRY_TOLERANCE:
        return 0
    return 1 if value > 0 else -1


def _on_segment(
    point_a: tuple[float, float],
    point_b: tuple[float, float],
    point_c: tuple[float, float],
) -> bool:
    return (
        min(point_a[0], point_b[0]) - GEOMETRY_TOLERANCE
        <= point_c[0]
        <= max(point_a[0], point_b[0]) + GEOMETRY_TOLERANCE
        and min(point_a[1], point_b[1]) - GEOMETRY_TOLERANCE
        <= point_c[1]
        <= max(point_a[1], point_b[1]) + GEOMETRY_TOLERANCE
    )


def _segments_intersect(
    point_a: tuple[float, float],
    point_b: tuple[float, float],
    point_c: tuple[float, float],
    point_d: tuple[float, float],
) -> bool:
    first = _orientation(point_a, point_b, point_c)
    second = _orientation(point_a, point_b, point_d)
    third = _orientation(point_c, point_d, point_a)
    fourth = _orientation(point_c, point_d, point_b)
    if first != second and third != fourth:
        return True
    if first == 0 and _on_segment(point_a, point_b, point_c):
        return True
    if second == 0 and _on_segment(point_a, point_b, point_d):
        return True
    if third == 0 and _on_segment(point_c, point_d, point_a):
        return True
    if fourth == 0 and _on_segment(point_c, point_d, point_b):
        return True
    return False


def _ring_is_simple(ring: list[list[float]] | tuple[tuple[int, int], ...]) -> bool:
    points = _ring_points(ring)
    count = len(points)
    if count < 3:
        return False
    if len(set(points)) != count:
        return False
    for index in range(count):
        point_a = points[index]
        point_b = points[(index + 1) % count]
        if point_a == point_b:
            return False
        for other in range(index + 1, count):
            if other in {index, (index + 1) % count}:
                continue
            if (other + 1) % count == index:
                continue
            point_c = points[other]
            point_d = points[(other + 1) % count]
            if _segments_intersect(point_a, point_b, point_c, point_d):
                return False
    return True


def _ring_checks(geometry: dict[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    ring_count = 0
    for polygon_index, polygon in enumerate(geometry["polygons"]):
        rings = [("exterior", polygon["exterior"])] + [("hole", hole) for hole in polygon["holes"]]
        for kind, ring in rings:
            ring_count += 1
            if not _ring_is_simple(ring):
                issues.append(f"polygons[{polygon_index}].{kind}")
    return {
        "ring_count": ring_count,
        "rings_simple": not issues,
        "ring_issues": issues,
    }


def _contour_array(ring: list[list[float]] | tuple[tuple[int, int], ...], np: Any) -> Any:
    points = _ring_points(ring)
    return np.asarray(points, dtype=np.float32).reshape(-1, 1, 2)


def _prepare_contours(geometry: dict[str, Any], np: Any) -> list[tuple[Any, list[Any]]]:
    return [
        (
            _contour_array(polygon["exterior"], np),
            [_contour_array(hole, np) for hole in polygon["holes"]],
        )
        for polygon in geometry["polygons"]
    ]


def _ring_distance(cv2: Any, contour: Any, point: tuple[float, float]) -> float:
    return float(cv2.pointPolygonTest(contour, point, True))


def _point_covered(
    cv2: Any,
    contours: list[tuple[Any, list[Any]]],
    point: tuple[float, float],
    *,
    strict: bool,
    exterior_tolerance: float,
    hole_tolerance: float,
) -> bool:
    for exterior, holes in contours:
        distance = _ring_distance(cv2, exterior, point)
        if strict:
            if distance <= exterior_tolerance:
                continue
        elif distance < -exterior_tolerance:
            continue
        if any(_ring_distance(cv2, hole, point) > hole_tolerance for hole in holes):
            continue
        return True
    return False


def _sample_step(total: int) -> int:
    if total <= COVERAGE_POINT_LIMIT:
        return 1
    return max(1, math.ceil(total / COVERAGE_POINT_LIMIT))


def _coverage(
    mask: Any,
    geometry: dict[str, Any],
    *,
    exterior_tolerance: float,
    hole_tolerance: float,
) -> dict[str, Any]:
    cv2, np = mg._opencv()
    height, width = mask.shape
    contours = _prepare_contours(geometry, np)
    foreground_y, foreground_x = np.nonzero(mask == 255)
    foreground_total = len(foreground_x)
    foreground_step = _sample_step(foreground_total)
    foreground_checked = 0
    missed = 0
    for index in range(0, foreground_total, foreground_step):
        point = (float(foreground_x[index]) + 0.5, float(foreground_y[index]) + 0.5)
        foreground_checked += 1
        if not _point_covered(
            cv2,
            contours,
            point,
            strict=False,
            exterior_tolerance=exterior_tolerance,
            hole_tolerance=hole_tolerance,
        ):
            missed += 1
    x0, y0, x1, y1 = geometry["bounds"]
    window_x0 = max(0, int(math.floor(x0)) - 1)
    window_y0 = max(0, int(math.floor(y0)) - 1)
    window_x1 = min(width, int(math.ceil(x1)) + 1)
    window_y1 = min(height, int(math.ceil(y1)) + 1)
    background_total = (window_x1 - window_x0) * (window_y1 - window_y0)
    background_step = _sample_step(background_total)
    background_checked = 0
    spurious = 0
    for y in range(window_y0, window_y1, background_step):
        for x in range(window_x0, window_x1, background_step):
            if mask[y, x] == 255:
                continue
            background_checked += 1
            if _point_covered(
                cv2,
                contours,
                (x + 0.5, y + 0.5),
                strict=True,
                exterior_tolerance=exterior_tolerance,
                hole_tolerance=hole_tolerance,
            ):
                spurious += 1
    return {
        "foreground_pixels": foreground_total,
        "foreground_checked": foreground_checked,
        "missed_foreground_centers": missed,
        "foreground_coverage": (1.0 - missed / foreground_checked if foreground_checked else 0.0),
        "background_checked": background_checked,
        "spurious_background_centers": spurious,
        "coverage_sampled": foreground_step > 1 or background_step > 1,
    }


def _hole_checks(geometry: dict[str, Any]) -> dict[str, Any]:
    """Check hole ownership only.

    A hole may legitimately contain a nested island polygon; foreground inside a
    hole is therefore verified by the global coverage check, not by rejecting
    every hole that contains a foreground pixel.
    """

    cv2, np = mg._opencv()
    contours = _prepare_contours(geometry, np)
    outside = 0
    for exterior, holes in contours:
        for hole in holes:
            for point in hole.reshape(-1, 2):
                if (
                    float(cv2.pointPolygonTest(exterior, (float(point[0]), float(point[1])), False))
                    <= 0
                ):
                    outside += 1
    return {
        "holes_outside_exterior": outside,
        "holes_ok": outside == 0,
    }


def _pixel_bounds(mask: Any) -> list[int]:
    cv2, _ = mg._opencv()
    x, y, width, height = cv2.boundingRect(mask)
    return [x, y, x + width, y + height]


def _vertex_count(geometry: dict[str, Any]) -> int:
    return sum(
        len(polygon["exterior"]) - 1 + sum(len(hole) - 1 for hole in polygon["holes"])
        for polygon in geometry["polygons"]
    )


def verify_pixel_edge(mask: Any, geometry: dict[str, Any]) -> dict[str, Any]:
    foreground = int((mask == 255).sum())
    area = exp10.polygon_set_area(geometry)
    bounds = list(geometry["bounds"])
    expected_bounds = [float(value) for value in _pixel_bounds(mask)]
    ring_checks = _ring_checks(geometry)
    coverage = _coverage(
        mask,
        geometry,
        exterior_tolerance=0.0,
        hole_tolerance=0.0,
    )
    holes = _hole_checks(geometry)
    area_error = (area - foreground) / foreground if foreground else 0.0
    failures: list[str] = []
    if not ring_checks["rings_simple"]:
        failures.append("PIXEL_EDGE_SELF_TOUCHING_RING")
    if abs(area - foreground) > GEOMETRY_TOLERANCE:
        failures.append("PIXEL_EDGE_AREA_MISMATCH")
    if bounds != expected_bounds:
        failures.append("PIXEL_EDGE_BOUNDS_MISMATCH")
    if coverage["missed_foreground_centers"]:
        failures.append("PIXEL_EDGE_COVERAGE_INCOMPLETE")
    if coverage["spurious_background_centers"]:
        failures.append("PIXEL_EDGE_SPURIOUS_BACKGROUND")
    if not holes["holes_ok"]:
        failures.append("PIXEL_EDGE_HOLE_INCONSISTENT")
    return {
        **ring_checks,
        **coverage,
        **holes,
        "polygon_area": area,
        "foreground_pixels": foreground,
        "area_error": area_error,
        "area_matches": abs(area - foreground) <= GEOMETRY_TOLERANCE,
        "vertex_count": _vertex_count(geometry),
        "bounds": bounds,
        "pixel_bounds": expected_bounds,
        "bounds_match": bounds == expected_bounds,
        "ok": not failures,
        "failures": failures,
    }


def verify_native(
    mask: Any,
    geometry: dict[str, Any],
    meta: dict[str, Any],
    *,
    area_tolerance: float = NATIVE_AREA_TOLERANCE,
) -> dict[str, Any]:
    foreground = int((mask == 255).sum())
    area = exp10.polygon_set_area(geometry)
    ring_checks = _ring_checks(geometry)
    coverage = _coverage(
        mask,
        geometry,
        exterior_tolerance=BOUNDARY_TOLERANCE_PX,
        hole_tolerance=NATIVE_HOLE_TOLERANCE_PX,
    )
    holes = _hole_checks(geometry)
    area_error = (area - foreground) / foreground if foreground else 0.0
    polygon_holes = sum(len(polygon["holes"]) for polygon in geometry["polygons"])
    expected_holes = int(meta["hole_count"]) - int(meta["skipped_holes"])
    failures: list[str] = []
    if not ring_checks["rings_simple"]:
        failures.append("NATIVE_SELF_TOUCHING_RING")
    if int(meta["skipped_polygons"]) or int(meta["skipped_holes"]):
        failures.append("NATIVE_SKIPPED_CONTOURS")
    if coverage["missed_foreground_centers"] or coverage["spurious_background_centers"]:
        failures.append("NATIVE_COVERAGE_INCOMPLETE")
    if abs(area_error) > area_tolerance:
        failures.append("NATIVE_AREA_CONVENTION")
    if polygon_holes != expected_holes:
        failures.append("NATIVE_HOLE_COUNT_MISMATCH")
    if not holes["holes_ok"]:
        failures.append("NATIVE_HOLE_INCONSISTENT")
    return {
        **ring_checks,
        **coverage,
        **holes,
        "polygon_area": area,
        "foreground_pixels": foreground,
        "area_error_vs_foreground": area_error,
        "area_convention_ok": abs(area_error) <= area_tolerance,
        "area_tolerance": area_tolerance,
        "vertex_count": _vertex_count(geometry),
        "bounds": list(geometry["bounds"]),
        "pixel_bounds": _pixel_bounds(mask),
        "polygon_holes": polygon_holes,
        "expected_holes": expected_holes,
        "skipped_polygons": int(meta["skipped_polygons"]),
        "skipped_holes": int(meta["skipped_holes"]),
        "contour_count": int(meta["contour_count"]),
        "ok": not failures,
        "failures": failures,
    }


def _geometry_digest(geometry: dict[str, Any]) -> str:
    payload = json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _candidate_error(error: Exception) -> str:
    code = getattr(error, "code", None)
    if isinstance(code, str):
        return code
    return str(error)


def select_geometry(
    mask: Any,
    *,
    profile: str = "balanced",
    pixel_edge_foreground_limit: int = PIXEL_EDGE_FOREGROUND_LIMIT,
    native_area_tolerance: float = NATIVE_AREA_TOLERANCE,
) -> dict[str, Any]:
    """Choose a producer only when its independent completeness check passes."""

    if profile not in {"exact", "balanced", "native-evidence"}:
        raise A014Error(f"UNKNOWN_PROFILE: {profile}")
    _validate_mask(mask)
    facts = mask_facts(mask)
    warnings: list[str] = []
    if facts["degenerate_components"]:
        warnings.append("DEGENERATE_COMPONENTS")
    if facts["single_pixel_components"]:
        warnings.append("SINGLE_PIXEL_COMPONENTS")
    if facts["diagonal_touching"]:
        warnings.append("DIAGONAL_TOUCH")
    if facts["components8"] > 1:
        warnings.append("MULTIPLE_COMPONENTS")
    if facts["components8"] > 100:
        warnings.append("HIGH_COMPONENT_COUNT")
    result: dict[str, Any] = {
        "profile": profile,
        "decision": "REJECT",
        "reasons": [],
        "warnings": warnings,
        "mask_facts": facts,
        "candidates": {},
    }
    if facts["empty"]:
        result["reasons"] = [{"producer": "policy", "code": "EMPTY_MASK"}]
        return result
    if facts["full_foreground"]:
        result["reasons"] = [{"producer": "policy", "code": "FULL_FOREGROUND_MASK"}]
        return result
    if facts["border_touching"]:
        result["reasons"] = [{"producer": "policy", "code": "BORDER_TOUCHING_COMPONENT"}]
        return result

    if profile in {"exact", "balanced"}:
        if facts["foreground_pixels"] > pixel_edge_foreground_limit:
            result["candidates"]["pixel_edge"] = {
                "status": "SKIPPED",
                "code": "PIXEL_EDGE_RESOURCE_LIMIT",
                "foreground_limit": pixel_edge_foreground_limit,
            }
        else:
            try:
                geometry, meta = exp11.python_set_geometry(
                    mask, max_foreground=pixel_edge_foreground_limit
                )
                verification = verify_pixel_edge(mask, geometry)
                result["candidates"]["pixel_edge"] = {
                    "status": "ACCEPTED" if verification["ok"] else "REJECTED",
                    "code": None if verification["ok"] else "PIXEL_EDGE_INCOMPLETE",
                    "checks": verification,
                    "meta": meta,
                    "geometry_digest": _geometry_digest(geometry),
                }
            except (mg.MaskGeometryError, exp11.A011Error) as error:
                result["candidates"]["pixel_edge"] = {
                    "status": "REJECTED",
                    "code": _candidate_error(error),
                }

    if profile in {"native-evidence", "balanced"}:
        try:
            geometry, meta = exp11.native_geometry(mask)
            verification = verify_native(mask, geometry, meta, area_tolerance=native_area_tolerance)
            result["candidates"]["native"] = {
                "status": "ACCEPTED" if verification["ok"] else "REJECTED",
                "code": None if verification["ok"] else "NATIVE_INCOMPLETE",
                "checks": verification,
                "meta": meta,
                "geometry_digest": _geometry_digest(geometry),
            }
        except exp11.A011Error as error:
            result["candidates"]["native"] = {
                "status": "REJECTED",
                "code": _candidate_error(error),
            }

    pixel_accepted = result["candidates"].get("pixel_edge", {}).get("status") == "ACCEPTED"
    native_accepted = result["candidates"].get("native", {}).get("status") == "ACCEPTED"
    if profile == "exact":
        chosen = "pixel_edge" if pixel_accepted else None
    elif profile == "native-evidence":
        chosen = "native" if native_accepted else None
    else:
        chosen = "pixel_edge" if pixel_accepted else ("native" if native_accepted else None)
    if chosen is not None:
        result["decision"] = chosen.upper()
        result["selected"] = {
            "producer": chosen,
            "geometry_digest": result["candidates"][chosen]["geometry_digest"],
        }
        return result
    for producer in ("pixel_edge", "native"):
        candidate = result["candidates"].get(producer)
        if candidate is not None:
            result["reasons"].append({"producer": producer, "code": candidate["code"]})
    return result


def _l_shape_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((10, 10), dtype=np.uint8)
    mask[1:8, 1:4] = 255
    mask[6:8, 1:8] = 255
    return mask


def _border_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[0:4, 0:4] = 255
    return mask


def _single_pixel_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[3, 3] = 255
    return mask


def _two_components_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((10, 12), dtype=np.uint8)
    mask[1:5, 1:5] = 255
    mask[5:9, 7:11] = 255
    return mask


def _interior_high_noise_mask(size: int = 256, density: float = 0.03) -> Any:
    mask = exp12.high_noise_mask(size, density)
    mask[:2, :] = 0
    mask[-2:, :] = 0
    mask[:, :2] = 0
    mask[:, -2:] = 0
    return mask


def fixture_matrix() -> dict[str, Any]:
    _, np = mg._opencv()
    return {
        "solid-16": exp11.solid_square(16),
        "l-shape": _l_shape_mask(),
        "two-components": _two_components_mask(),
        "diagonal-contact": exp12.diagonal_contact_mask(),
        "one-pixel-noise": exp12.one_pixel_noise_mask(),
        "thin-line-1x6": exp12.thin_line_mask(),
        "complex-holes-41": exp10.concentric_nesting()["mask"],
        "high-noise-256": _interior_high_noise_mask(256, 0.03),
        "border-touching": _border_mask(),
        "single-pixel": _single_pixel_mask(),
        "empty": np.zeros((8, 8), dtype=np.uint8),
        "full-foreground": np.full((8, 8), 255, dtype=np.uint8),
    }


def cross_resolution_rows(
    sizes: tuple[int, ...] = (128, 256, 512),
    native_only: tuple[int, ...] = (1024,),
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for size in (*sizes, *native_only):
        mask = exp11.solid_square(size)
        native_measured = exp12.measure_with_rss(
            lambda mask=mask: exp11.native_geometry(mask), interval=0.002
        )
        native_geometry, native_meta = native_measured["result"]
        native_stats = exp11.geometry_stats(native_geometry, mask)
        row: dict[str, Any] = {
            "size": size,
            "foreground_pixels": native_stats["foreground_pixels"],
            "native": {
                "seconds": native_measured["seconds"],
                "tracemalloc_peak": native_measured["tracemalloc_peak"],
                "baseline_rss": native_measured["baseline_rss"],
                "peak_rss": native_measured["peak_rss"],
                "rss_delta": native_measured["rss_delta"],
                "area_error": native_stats["area_error"],
                "polygon_area": native_stats["polygon_area"],
                "polygon_count": native_stats["polygon_count"],
                "vertex_count": native_stats["vertex_count"],
                "skipped_polygons": native_meta["skipped_polygons"],
            },
        }
        if size in sizes:
            try:
                pixel_measured = exp12.measure_with_rss(
                    lambda mask=mask: exp11.python_set_geometry(mask), interval=0.05
                )
                pixel_geometry, pixel_meta = pixel_measured["result"]
                pixel_stats = exp11.geometry_stats(pixel_geometry, mask)
                row["pixel_edge"] = {
                    "seconds": pixel_measured["seconds"],
                    "tracemalloc_peak": pixel_measured["tracemalloc_peak"],
                    "baseline_rss": pixel_measured["baseline_rss"],
                    "peak_rss": pixel_measured["peak_rss"],
                    "rss_delta": pixel_measured["rss_delta"],
                    "area_error": pixel_stats["area_error"],
                    "polygon_area": pixel_stats["polygon_area"],
                    "polygon_count": pixel_stats["polygon_count"],
                    "vertex_count": pixel_stats["vertex_count"],
                    "component_count": pixel_meta["component_count"],
                }
            except (mg.MaskGeometryError, exp11.A011Error) as error:
                row["pixel_edge"] = {"status": _candidate_error(error)}
        rows.append(row)
    return rows


def run_all() -> dict[str, Any]:
    fixtures = fixture_matrix()
    return {
        "profile": "a014-producer-selection@0.1",
        "fixtures": {name: select_geometry(mask) for name, mask in fixtures.items()},
        "cross_resolution": cross_resolution_rows(),
    }


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2, sort_keys=True))

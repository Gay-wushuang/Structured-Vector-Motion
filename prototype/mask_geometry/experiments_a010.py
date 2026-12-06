"""A-010 naturalistic-scene and measurement experiments.

This module is still an isolated prototype. It creates a deterministic
naturalistic synthetic scene with hand-authored annotations, measures the
difference between visible pixel support, complete object contours, object
identity and layer membership, and records resource use. It never creates a
Document, Entity, Render Stack entry, or B/C interface change.

A real photograph can be added later with the same annotation schema. The
current offline harness renders the naturalistic synthetic scene because no
licensed real photograph is available in the repository; the source kind is
recorded as ``naturalistic-synthetic`` and is never presented as a real photo.
"""

from __future__ import annotations

import hashlib
import json
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path
from typing import Any

import experiments_a009 as exp9
import fixtures as fixture_data
import mask_geometry as mg

DATA_DIR = Path(__file__).resolve().parent / "data" / "a010"
ANNOTATIONS_PATH = DATA_DIR / "annotations.json"
SCENE_SEED = 20261203
THRESHOLD = 128
POLARITY = "dark"


def load_annotations() -> dict[str, Any]:
    with ANNOTATIONS_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def render_scene(annotations: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """Render a deterministic naturalistic scene and last-writer visibility.

    The returned visibility masks are fixture ground truth. The binary mask is
    the only input seen by the prototype; visibility and layer membership are
    never inferred from it.
    """
    cv2, np = mg._opencv()
    width = int(annotations["image"]["width"])
    height = int(annotations["image"]["height"])
    rng = np.random.default_rng(SCENE_SEED)
    background = 168.0 + 12.0 * _noise(rng, height, width, 24) + 5.0 * _noise(rng, height, width, 8)
    image = np.clip(background, 0, 255).astype(np.float32)
    objects = sorted(annotations["objects"], key=lambda item: (int(item["layer"]), str(item["id"])))
    painters = np.zeros((height, width), dtype=np.int32)
    paint_ids: dict[int, str] = {}
    for index, obj in enumerate(objects, start=1):
        offset = tuple(int(value) for value in obj.get("draw_offset", (0, 0)))
        mask = _rasterize_object(obj, width, height, offset)
        texture = 9.0 * _noise(rng, height, width, 12) + 3.0 * _noise(rng, height, width, 4)
        image[mask] = float(obj["base_gray"]) + texture[mask]
        painters[mask] = index
        paint_ids[index] = str(obj["id"])
    image = cv2.GaussianBlur(image, (3, 3), 0)
    image = image + 1.5 * rng.normal(0.0, 1.0, (height, width)).astype(np.float32)
    gray = np.clip(image, 0, 255).astype(np.uint8)
    visible_masks = {object_id: painters == index for index, object_id in paint_ids.items()}
    return gray, visible_masks


def scene_gray(annotations: dict[str, Any]) -> Any:
    return render_scene(annotations)[0]


def scene_png(annotations: dict[str, Any]) -> bytes:
    cv2, _ = mg._opencv()
    success, encoded = cv2.imencode(".png", scene_gray(annotations))
    if not success:
        raise RuntimeError("OpenCV failed to encode the A-010 scene")
    return encoded.tobytes()


def binary_mask(gray: Any) -> Any:
    _, np = mg._opencv()
    return np.where(gray < THRESHOLD, 255, 0).astype(np.uint8)


def mask_png(mask: Any) -> bytes:
    cv2, _ = mg._opencv()
    success, encoded = cv2.imencode(".png", mask)
    if not success:
        raise RuntimeError("OpenCV failed to encode the A-010 mask")
    return encoded.tobytes()


def frame_source(
    annotations: dict[str, Any], source_artifact_id: str, frame_index: int = 0
) -> mg.FrameSource:
    occurrence = annotations["frame_occurrences"][frame_index]
    return mg.FrameSource(
        source_artifact_id=source_artifact_id,
        occurrence_id=str(occurrence["occurrence_id"]),
        tick=int(occurrence["tick"]),
        frame_index=int(occurrence["frame_index"]),
    )


def make_request(
    mask: Any,
    annotations: dict[str, Any],
    *,
    seed: tuple[int, int] | None,
    frame_index: int = 0,
    source_artifact_id: str | None = None,
    analysis_artifact_id: str | None = None,
) -> mg.MaskGeometryRequest:
    height, width = mask.shape
    content = mask_png(mask)
    source_id = source_artifact_id or (
        "artifact:" + hashlib.sha256(scene_png(annotations)).hexdigest()
    )
    return mg.MaskGeometryRequest(
        mask_bytes=content,
        mask_artifact_id="artifact:" + hashlib.sha256(content).hexdigest(),
        frame_source=frame_source(annotations, source_id, frame_index),
        threshold=THRESHOLD,
        polarity=POLARITY,
        component_seed=seed,
        expected_dimensions=(width, height),
        analysis_artifact_id=analysis_artifact_id,
    )


def object_full_mask(
    obj: dict[str, Any], width: int, height: int, offset: tuple[int, int] = (0, 0)
) -> Any:
    return _rasterize_object(obj, width, height, offset)


def object_complete_area(obj: dict[str, Any]) -> float:
    area = _polygon_area(obj["polygon"])
    for hole in obj.get("holes", []):
        area -= _polygon_area(hole)
    return abs(area)


def object_complete_pixels(obj: dict[str, Any], width: int, height: int) -> int:
    annotation_pixels = int(object_full_mask(obj, width, height).sum())
    xs = [point[0] for point in obj["polygon"]]
    ys = [point[1] for point in obj["polygon"]]
    left, top = min(xs), min(ys)
    right, bottom = max(xs), max(ys)
    local_width = int(right - left)
    local_height = int(bottom - top)
    if local_width <= 0 or local_height <= 0:
        return annotation_pixels
    local = {
        "polygon": [[point[0] - left, point[1] - top] for point in obj["polygon"]],
        "holes": [
            [[point[0] - left, point[1] - top] for point in hole] for hole in obj.get("holes", [])
        ],
    }
    off_image = int(_rasterize_object(local, local_width, local_height, (0, 0)).sum())
    return max(annotation_pixels, off_image)


def object_metrics(
    annotations: dict[str, Any], visible_masks: dict[str, Any], foreground: Any
) -> list[dict[str, Any]]:
    height, width = foreground.shape
    rows = []
    for obj in annotations["objects"]:
        object_id = str(obj["id"])
        full = object_full_mask(obj, width, height)
        render_visible = visible_masks[object_id]
        complete_area = object_complete_area(obj)
        complete_pixels = object_complete_pixels(obj, width, height)
        foreground_overlap = full & foreground
        visible_pixels = int(render_visible.sum())
        raw_fraction = float(visible_pixels) / complete_pixels if complete_pixels else 0.0
        rows.append(
            {
                "id": object_id,
                "layer": int(obj["layer"]),
                "visibility": obj["visibility"],
                "annotation_pixels": int(full.sum()),
                "complete_polygon_area": complete_area,
                "complete_pixels": complete_pixels,
                "visible_pixels": visible_pixels,
                "visible_fraction_of_complete": min(1.0, raw_fraction),
                "visible_fraction_raw": raw_fraction,
                "visible_fraction_of_clipped_annotation": (
                    float(visible_pixels) / int(full.sum()) if full.sum() else 0.0
                ),
                "foreground_overlap_pixels": int(foreground_overlap.sum()),
                "foreground_overlap_includes_occluders": bool(
                    foreground_overlap.sum() > visible_pixels
                ),
                "hole_count": len(obj.get("holes", [])),
            }
        )
    return rows


def rasterize_geometry(geometry: dict[str, Any], width: int, height: int) -> Any:
    _, np = mg._opencv()
    canvas = np.zeros((height, width), dtype=bool)
    for polygon in geometry["polygons"]:
        ring = polygon["exterior"]
        holes = polygon["holes"]
        xs = [point[0] for point in ring[:-1]]
        ys = [point[1] for point in ring[:-1]]
        x0 = max(0, int(min(xs)))
        y0 = max(0, int(min(ys)))
        x1 = min(width, int(max(xs)) + 1)
        y1 = min(height, int(max(ys)) + 1)
        for y in range(y0, y1):
            for x in range(x0, x1):
                point = (x + 0.5, y + 0.5)
                if not mg._point_in_ring(point, ring):
                    continue
                if any(mg._point_in_ring(point, hole) for hole in holes):
                    continue
                canvas[y, x] = True
    return canvas


def polygon_set_area(geometry: dict[str, Any]) -> float:
    return sum(
        mg._ring_area(polygon["exterior"]) - sum(mg._ring_area(hole) for hole in polygon["holes"])
        for polygon in geometry["polygons"]
    )


def geometry_metrics(geometry: dict[str, Any], target: Any) -> dict[str, float | int]:
    raster = rasterize_geometry(geometry, target.shape[1], target.shape[0])
    target_bool = target.astype(bool)
    intersection = int((raster & target_bool).sum())
    union = int((raster | target_bool).sum())
    target_pixels = int(target_bool.sum())
    polygon_area = polygon_set_area(geometry)
    return {
        "target_pixels": target_pixels,
        "polygon_area": polygon_area,
        "intersection": intersection,
        "coverage": float(intersection) / target_pixels if target_pixels else 0.0,
        "iou": float(intersection) / union if union else 0.0,
        "area_error": (abs(polygon_area - target_pixels) / target_pixels if target_pixels else 0.0),
    }


def candidate_containing_seed(
    request: mg.MaskGeometryRequest, seed: tuple[int, int]
) -> frozenset[mg.Pixel] | None:
    for support in exp9.candidate_supports(request):
        if seed in support:
            return support
    return None


def selection_order_stability(
    request: mg.MaskGeometryRequest, seed: tuple[int, int]
) -> dict[str, Any]:
    supports = exp9.candidate_supports(request)
    orders = [
        supports,
        list(reversed(supports)),
        supports[1:] + supports[:1],
    ]
    selected = []
    for order in orders:
        match = next((support for support in order if seed in support), None)
        selected.append(match)
    support = selected[0]
    support_digest = (
        "sha256:"
        + hashlib.sha256(
            json.dumps(sorted(support), separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if support is not None
        else None
    )
    return {
        "candidate_count": len(supports),
        "stable": all(item == support for item in selected) and support is not None,
        "support_pixels": len(support) if support is not None else 0,
        "support_digest": support_digest,
    }


def digest_ambiguity() -> dict[str, Any]:
    case = next(item for item in fixture_data.CASES if item.name == "same_shape_two_positions")
    request = fixture_data.make_request(case)
    supports = exp9.candidate_supports(request)
    digests = []
    for support in supports:
        xs = [point[0] for point in support]
        ys = [point[1] for point in support]
        left, top = min(xs), min(ys)
        width = max(xs) - left + 1
        height = max(ys) - top + 1
        digests.append(mg._component_digest(support, left, top, width, height))
    return {
        "candidate_count": len(supports),
        "same_digest_count": len(digests) - len(set(digests)),
        "digest_only_ambiguous": len(set(digests)) < len(digests),
        "seed_unique": selection_order_stability(request, case.seed or (0, 0))["stable"],
    }


def concentric_nesting(size: int = 41) -> dict[str, Any]:
    """Build four separated levels: three rings and one island, plus extra holes."""
    _, np = mg._opencv()
    mask = np.zeros((size, size), dtype=np.uint8)
    mask[2:38, 2:38] = 255
    mask[6:34, 6:34] = 0
    mask[8:32, 8:32] = 255
    mask[12:28, 12:28] = 0
    mask[14:26, 14:26] = 255
    mask[18:22, 18:22] = 0
    mask[19:21, 19:21] = 255
    # Two small holes inside the outermost ring, away from the nested rings.
    mask[3:5, 20:22] = 0
    mask[35:37, 20:22] = 0
    return {
        "mask": mask,
        "size": size,
        "levels": 4,
        "outer_holes": 3,
        "expected_pixels": int((mask == 255).sum()),
    }


def solid_square(size: int, margin: int = 2) -> Any:
    _, np = mg._opencv()
    mask = np.zeros((size, size), dtype=np.uint8)
    mask[margin : size - margin, margin : size - margin] = 255
    return mask


def adhesion_fixture() -> dict[str, Any]:
    """Two solid objects joined by a one-pixel bridge; one accepted component."""
    _, np = mg._opencv()
    mask = np.zeros((8, 10), dtype=np.uint8)
    mask[1:4, 1:4] = 255
    mask[2, 4] = 255
    mask[1:4, 5:8] = 255
    left = np.zeros_like(mask)
    left[1:4, 1:4] = 255
    right = np.zeros_like(mask)
    right[1:4, 5:8] = 255
    return {"mask": mask, "left": left, "right": right}


def measure_call(function: Any) -> dict[str, Any]:
    tracemalloc.start()
    start = time.perf_counter()
    result = function()
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"result": result, "seconds": elapsed, "peak_python_bytes": peak}


def large_mask_metrics(sizes: tuple[int, ...] = (256, 512, 1024)) -> list[dict[str, Any]]:
    annotations = load_annotations()
    rows = []
    for size in sizes:
        mask = solid_square(size)
        request = make_request(mask, annotations, seed=None)
        conversion = measure_call(lambda request=request: mg.mask_to_geometry(request))
        topology = measure_call(lambda request=request: exp9.topology_preview(request))
        rows.append(
            {
                "size": size,
                "raster_bytes": int(mask.nbytes),
                "conversion_seconds": conversion["seconds"],
                "conversion_peak_python_bytes": conversion["peak_python_bytes"],
                "topology_seconds": topology["seconds"],
                "topology_peak_python_bytes": topology["peak_python_bytes"],
                "polygon_area": conversion["result"]["checks"]["polygon_area"],
                "vertex_count": conversion["result"]["checks"]["vertex_count"],
                "topology_polygons": len(topology["result"]["polygons"]),
            }
        )
    return rows


def frame_table_metrics() -> dict[str, Any]:
    annotations = load_annotations()
    source_png = scene_png(annotations)
    source, mask, analysis = exp9.replay_analysis(source_png, THRESHOLD, "dark")
    other_png = fixture_data.encode_rows(
        next(item for item in fixture_data.CASES if item.name == "single_rect").rows
    )
    other_mask = fixture_data.encode_rows(
        next(item for item in fixture_data.CASES if item.name == "l_shape").rows
    )
    records = []
    geometry_digests = set()
    result_digests = set()
    detected = 0
    injected = 0
    for occurrence in annotations["frame_occurrences"]:
        frame = mg.FrameSource(
            source_artifact_id=source.artifact_id,
            occurrence_id=str(occurrence["occurrence_id"]),
            tick=int(occurrence["tick"]),
            frame_index=int(occurrence["frame_index"]),
        )
        request = mg.MaskGeometryRequest(
            mask_bytes=mask.content,
            mask_artifact_id=mask.artifact_id,
            frame_source=frame,
            threshold=THRESHOLD,
            polarity="dark",
            component_seed=(70, 300),
            expected_dimensions=(
                int(annotations["image"]["width"]),
                int(annotations["image"]["height"]),
            ),
            analysis_artifact_id=analysis.artifact_id,
        )
        result = mg.mask_to_geometry(request)
        record = exp9.FrameRecord(frame, analysis.artifact_id)
        exp9.verify_replay(record, source_png, analysis.content, request, result)
        geometry_digests.add(result["digests"]["geometry_digest"])
        result_digests.add(result["digests"]["result_digest"])
        records.append((record, request, result))
        injections = [
            ("source_png", {"source_png": other_png}),
            ("analysis_bytes", {"analysis_bytes": analysis.content + b" "}),
            (
                "tick",
                {"request": replace(request, frame_source=replace(frame, tick=frame.tick + 91))},
            ),
            (
                "frame_index",
                {
                    "request": replace(
                        request, frame_source=replace(frame, frame_index=frame.frame_index + 91)
                    )
                },
            ),
            (
                "occurrence_id",
                {
                    "request": replace(
                        request, frame_source=replace(frame, occurrence_id="a010:wrong")
                    )
                },
            ),
            (
                "source_artifact_id",
                {
                    "request": replace(
                        request,
                        frame_source=replace(
                            frame, source_artifact_id=fixture_data.artifact_id(other_png)
                        ),
                    )
                },
            ),
            ("threshold", {"request": replace(request, threshold=129)}),
            (
                "polarity",
                {
                    "request": replace(
                        request, polarity="light" if request.polarity == "dark" else "dark"
                    )
                },
            ),
            (
                "mask",
                {
                    "request": replace(
                        request,
                        mask_bytes=other_mask,
                        mask_artifact_id=fixture_data.artifact_id(other_mask),
                    )
                },
            ),
        ]
        for _, changes in injections:
            injected += 1
            args = {
                "record": record,
                "source_png": source_png,
                "analysis_bytes": analysis.content,
                "request": request,
                "claimed_result": result,
            }
            args.update(changes)
            try:
                exp9.verify_replay(**args)
            except mg.MaskGeometryError:
                detected += 1
        # A swapped frame record must also be detected.
        injected += 1
        try:
            swapped = replace(frame, occurrence_id="a010:swapped", tick=frame.tick + 1)
            exp9.verify_replay(
                replace(record, frame=swapped),
                source_png,
                analysis.content,
                request,
                result,
            )
        except mg.MaskGeometryError:
            detected += 1
    return {
        "frames": len(records),
        "geometry_digest_count": len(geometry_digests),
        "result_digest_count": len(result_digests),
        "injected": injected,
        "detected": detected,
        "detection_rate": detected / injected if injected else 0.0,
    }


def _is_out_of_profile(obj: dict[str, Any], adhesion_ids: set[str]) -> bool:
    return obj["visibility"] != "full" or str(obj["id"]) in adhesion_ids or bool(obj.get("nested"))


def run_all(*, include_large: bool = True) -> dict[str, Any]:
    annotations = load_annotations()
    gray, visible_masks = render_scene(annotations)
    visible = binary_mask(gray)
    source_id = "artifact:" + hashlib.sha256(scene_png(annotations)).hexdigest()
    objects = object_metrics(annotations, visible_masks, visible == 255)
    seeds = {
        "leaf-alone": (70, 300),
        "leaf-left": (70, 90),
        "leaf-right": (250, 160),
        "leaf-top": (170, 35),
        "leaf-cropped": (460, 240),
        "island-a": (155, 172),
    }
    accepted = []
    rejected = []
    for object_id, seed in seeds.items():
        request = make_request(visible, annotations, seed=seed, source_artifact_id=source_id)
        try:
            result = mg.mask_to_geometry(request)
            accepted.append(
                {
                    "id": object_id,
                    "bounds": result["selection"]["bounds"],
                    "pixel_area": result["selection"]["pixel_area"],
                    "checks": result["checks"],
                }
            )
        except mg.MaskGeometryError as error:
            rejected.append({"id": object_id, "code": error.code})
    support = candidate_containing_seed(
        make_request(visible, annotations, seed=seeds["leaf-left"], source_artifact_id=source_id),
        seeds["leaf-left"],
    )
    component_count = len(
        exp9.candidate_supports(
            make_request(visible, annotations, seed=None, source_artifact_id=source_id)
        )
    )
    nesting = concentric_nesting()
    nesting_request = make_request(nesting["mask"], annotations, seed=None)
    nesting_geometry = exp9.topology_preview(nesting_request)
    nesting_metrics = geometry_metrics(nesting_geometry, nesting["mask"])
    nesting_metrics.update(
        {
            "polygons": len(nesting_geometry["polygons"]),
            "hole_counts": [len(polygon["holes"]) for polygon in nesting_geometry["polygons"]],
            "levels": nesting["levels"],
            "expected_pixels": nesting["expected_pixels"],
        }
    )
    crop_rows = []
    width = int(annotations["image"]["width"])
    height = int(annotations["image"]["height"])
    adhesion_ids = {
        str(object_id) for group in annotations["adhesion_groups"] for object_id in group
    }
    _, np = mg._opencv()
    for crop in annotations["crop_windows"]:
        x0, y0, x1, y1 = crop["box"]
        cropped_gray = gray[y0:y1, x0:x1]
        cropped_mask = binary_mask(cropped_gray)
        cropped_source = "artifact:" + hashlib.sha256(cv2_encode(cropped_gray)).hexdigest()
        crop_row = {"id": crop["id"], "box": crop["box"], "objects": []}
        for obj in annotations["objects"]:
            full = object_full_mask(obj, width, height)[y0:y1, x0:x1]
            visible_crop = full & (cropped_mask == 255)
            if not bool(visible_crop.any()):
                continue
            ys, xs = np.nonzero(visible_crop)
            local_seed = (int(xs[0]), int(ys[0]))
            request = make_request(
                cropped_mask,
                annotations,
                seed=local_seed,
                source_artifact_id=cropped_source,
            )
            try:
                mg.mask_to_geometry(request)
                status = "accepted"
            except mg.MaskGeometryError as error:
                status = error.code
            crop_row["objects"].append(
                {
                    "id": obj["id"],
                    "status": status,
                    "visible_pixels": int(visible_crop.sum()),
                    "out_of_profile": _is_out_of_profile(obj, adhesion_ids),
                }
            )
        crop_rows.append(crop_row)
    frame_metrics = frame_table_metrics()
    adhesion = adhesion_fixture()
    adhesion_request = make_request(adhesion["mask"], annotations, seed=(2, 2))
    adhesion_result = mg.mask_to_geometry(adhesion_request)
    adhesion_raster = rasterize_geometry(
        adhesion_result["geometry"], adhesion["mask"].shape[1], adhesion["mask"].shape[0]
    )
    left_pixels = int((adhesion["left"] > 0).sum())
    right_pixels = int((adhesion["right"] > 0).sum())
    adhesion_metrics = geometry_metrics(adhesion_result["geometry"], adhesion["mask"])
    adhesion_metrics.update(
        {
            "accepted": True,
            "annotated_objects": 2,
            "geometry_count": 1,
            "object_count_error": 1,
            "left_coverage": float((adhesion_raster & (adhesion["left"] > 0)).sum()) / left_pixels,
            "right_coverage": float((adhesion_raster & (adhesion["right"] > 0)).sum())
            / right_pixels,
            "false_complete_acceptance": 1,
            "out_of_profile_cases": 1,
            "out_of_profile_accepts": 1,
            "false_acceptance_rate": 1.0,
        }
    )
    selection_out = [obj for obj in annotations["objects"] if _is_out_of_profile(obj, adhesion_ids)]
    accepted_ids = {str(item["id"]) for item in accepted}
    selection_accepts = sum(1 for obj in selection_out if str(obj["id"]) in accepted_ids)
    crop_cases = sum(
        1 for row in crop_rows for item in row["objects"] if bool(item["out_of_profile"])
    )
    crop_accepts = sum(
        1
        for row in crop_rows
        for item in row["objects"]
        if bool(item["out_of_profile"]) and item["status"] == "accepted"
    )
    acceptance = {
        "selection_out_of_profile_cases": len(selection_out),
        "selection_out_of_profile_accepts": selection_accepts,
        "selection_false_acceptance_rate": (
            selection_accepts / len(selection_out) if selection_out else 0.0
        ),
        "selection_rejection_rate": (
            1.0 - selection_accepts / len(selection_out) if selection_out else 0.0
        ),
        "crop_out_of_profile_cases": crop_cases,
        "crop_out_of_profile_accepts": crop_accepts,
        "crop_false_acceptance_rate": crop_accepts / crop_cases if crop_cases else 0.0,
        "crop_rejection_rate": 1.0 - crop_accepts / crop_cases if crop_cases else 0.0,
        "adhesion_fixture_out_of_profile_cases": 1,
        "adhesion_fixture_out_of_profile_accepts": 1,
        "adhesion_fixture_false_acceptance_rate": 1.0,
    }
    return {
        "scene": {
            "width": int(annotations["image"]["width"]),
            "height": int(annotations["image"]["height"]),
            "source_kind": annotations["image"]["source_kind"],
            "foreground_pixels": int((visible == 255).sum()),
            "component_count": component_count,
            "objects": objects,
        },
        "selection": {"accepted": accepted, "rejected": rejected},
        "acceptance": acceptance,
        "adhesion": {
            "leaf_left_support_pixels": len(support) if support is not None else 0,
            "annotated_objects_in_component": ["leaf-left", "leaf-right", "leaf-top"],
            "fixture": adhesion_metrics,
        },
        "nesting": nesting_metrics,
        "crops": crop_rows,
        "stability": selection_order_stability(
            make_request(
                visible, annotations, seed=seeds["leaf-left"], source_artifact_id=source_id
            ),
            seeds["leaf-left"],
        ),
        "digest": digest_ambiguity(),
        "large": large_mask_metrics() if include_large else [],
        "frames": frame_metrics,
    }


def cv2_encode(image: Any) -> bytes:
    cv2, _ = mg._opencv()
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise RuntimeError("OpenCV failed to encode an A-010 image")
    return encoded.tobytes()


def _noise(rng: Any, height: int, width: int, cell: int) -> Any:
    cv2, np = mg._opencv()
    small_height = max(2, height // cell)
    small_width = max(2, width // cell)
    small = rng.normal(0.0, 1.0, (small_height, small_width)).astype(np.float32)
    return cv2.resize(small, (width, height), interpolation=cv2.INTER_CUBIC)


def _rasterize_object(obj: dict[str, Any], width: int, height: int, offset: tuple[int, int]) -> Any:
    cv2, np = mg._opencv()
    delta = np.array(offset, dtype=np.int32)
    mask = np.zeros((height, width), dtype=np.uint8)
    polygon = np.array(obj["polygon"], dtype=np.int32) + delta
    cv2.fillPoly(mask, [polygon], 255)
    for hole in obj.get("holes", []):
        hole_points = np.array(hole, dtype=np.int32) + delta
        cv2.fillPoly(mask, [hole_points], 0)
    return mask.astype(bool)


def _polygon_area(points: list[list[float]] | list[tuple[float, float]]) -> float:
    closed = list(points)
    if closed and tuple(closed[0]) != tuple(closed[-1]):
        closed.append(closed[0])
    return abs(
        0.5
        * sum(
            left[0] * right[1] - right[0] * left[1]
            for left, right in zip(closed[:-1], closed[1:], strict=True)
        )
    )

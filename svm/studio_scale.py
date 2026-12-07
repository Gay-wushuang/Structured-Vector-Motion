"""Conservative numeric bounds for Studio Group transforms."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from .evaluator import Evaluator
from .scene import EvaluatedScene

_RANGE_ERROR = "无法证明对象组缩放在全部时间和重开取景时均可渲染"
_PRIMITIVE_AXES = {
    "ellipse": (("cx", "rx"), ("cy", "ry")),
    "rectangle": (("x", "width"), ("y", "height")),
}
_PRIMITIVE_OPERATIONS = {"CreateEllipse": "ellipse", "CreateRectangle": "rectangle"}
_ChannelValues = dict[tuple[str, str, str], list[float]]


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError(_RANGE_ERROR)
    return value


def _upper(value: float) -> float:
    return _finite(math.nextafter(value, math.inf))


def _sum(*values: float) -> float:
    total = 0.0
    for value in values:
        total = _upper(total + value)
    return total


def _product(left: float, right: float) -> float:
    return _upper(left * right)


def _svg_number_bound(value: float) -> float:
    # Covers rounding to 12 significant digits in Scene and SVG serialization.
    return _product(value, 1.00000000001)


def _extent_with_matrix(extent: float, row_sum: float, offset: float) -> float:
    # Include affine coefficients as well as transformed geometry coordinates.
    return _sum(_product(row_sum, max(1.0, extent)), offset)


def _track_values(track: dict[str, Any]) -> list[float]:
    # Core holds the endpoints and interpolates between them without overshoot.
    return [_finite(float(frame["value"])) for frame in track["keyframes"]]


def _channel_magnitude(
    channels: _ChannelValues, kind: str, identity: str, prop: str, base: float
) -> float:
    return max(abs(value) for value in channels.get((kind, identity, prop), [float(base)]))


def _group_affine_bound(
    identity: str, transform: dict[str, Any], channels: _ChannelValues
) -> tuple[float, float]:
    scale = _channel_magnitude(channels, "group", identity, "scale", transform["scale"])
    ox, oy = map(abs, map(float, transform["origin"]))
    tx, ty = (
        _channel_magnitude(channels, "group", identity, f"translate.{axis}", base)
        for axis, base in zip(("x", "y"), transform["translate"], strict=True)
    )
    # Bound both rows of t + origin - A*origin, where |a,b,c,d| <= scale.
    offset = _sum(max(_sum(tx, ox), _sum(ty, oy)), _product(scale, ox), _product(scale, oy))
    return _svg_number_bound(_svg_number_bound(scale)), _svg_number_bound(_svg_number_bound(offset))


def _camera_affine_bound(camera: dict[str, Any], channels: _ChannelValues) -> tuple[float, float]:
    scale = _channel_magnitude(channels, "camera", "presentation", "scale", camera["scale"])
    x, y = (
        _channel_magnitude(channels, "camera", "presentation", f"position.{axis}", base)
        for axis, base in zip(("x", "y"), camera["position"], strict=True)
    )
    # The outer transform is A*p - A*position.
    offset = _sum(_product(scale, x), _product(scale, y))
    return _svg_number_bound(_svg_number_bound(scale)), _svg_number_bound(_svg_number_bound(offset))


def check_group_affine_envelope(document: dict[str, Any], group_id: str) -> None:
    """Bound the edited Group matrix and its composition with the outer Camera."""
    try:
        channels: _ChannelValues = {}
        for track in document["animation"]["content"]:
            target = track["target"]
            if target.get("group") == group_id:
                channels[("group", group_id, target["property"])] = _track_values(track)
            elif "camera" in target:
                channels[("camera", target["camera"], target["property"])] = _track_values(track)
        group = next(group for group in document["groups"] if group["id"] == group_id)
        coefficient, offset = _group_affine_bound(group_id, group["transform"], channels)
        camera = document["presentation"].get("camera")
        if camera is not None:
            camera_coefficient, camera_offset = _camera_affine_bound(camera, channels)
            matrix_term = _product(camera_coefficient, coefficient)
            offset_term = _product(camera_coefficient, offset)
            _sum(matrix_term, matrix_term)
            _sum(offset_term, offset_term, camera_offset)
    except (OverflowError, ValueError) as exc:
        raise ValueError("无法证明对象组关键帧的组合变换在全部时间均有限") from exc


def _geometry_extent(geometry: dict[str, Any], stroke: float) -> float:
    kind = geometry["kind"]
    if kind in _PRIMITIVE_AXES:
        return max(
            _sum(
                _svg_number_bound(abs(float(geometry[position]))),
                _svg_number_bound(abs(float(geometry[size]))),
                stroke,
            )
            for position, size in _PRIMITIVE_AXES[kind]
        )
    if kind in {"path", "refined_path"}:
        return _geometry_extent(geometry["source"], stroke)
    if kind == "polygon_set":
        extent = max(
            abs(float(value))
            for polygon in geometry["polygons"]
            for ring in (polygon["exterior"], *polygon["holes"])
            for point in ring
            for value in point
        )
        return _sum(_svg_number_bound(max(extent, *map(abs, geometry["bounds"]))), stroke)
    if kind == "transform":
        a, b, c, d, e, f = (_svg_number_bound(abs(float(value))) for value in geometry["matrix"])
        return _extent_with_matrix(
            _geometry_extent(geometry["source"], stroke), max(_sum(a, c), _sum(b, d)), max(e, f)
        )
    if kind == "clip":
        return max(
            _geometry_extent(geometry["content"], stroke), _geometry_extent(geometry["clip"], 0)
        )
    # In particular, a path's fit bounds alone do not bound its SVG operands.
    raise ValueError(f"{_RANGE_ERROR}（几何类型 {kind}）")


def check_scale_envelope(
    document: dict[str, Any], scene_at: Callable[[int], EvaluatedScene]
) -> EvaluatedScene:
    """Bound every tick; use the opening scene only to obtain static source geometry."""
    try:
        return _check_scale_envelope(document, scene_at)
    except OverflowError as exc:
        raise ValueError(_RANGE_ERROR) from exc


def _check_scale_envelope(
    document: dict[str, Any], scene_at: Callable[[int], EvaluatedScene]
) -> EvaluatedScene:
    channels: _ChannelValues = {}
    animated_operations: set[str] = set()
    for track in document["animation"]["content"]:
        target = track["target"]
        if "entity" in target:
            continue
        if "operation" in target:
            key = ("operation", target["operation"], target["parameter"])
            animated_operations.add(target["operation"])
        elif "group" in target:
            key = ("group", target["group"], target["property"])
        else:
            key = ("camera", target["camera"], target["property"])
        channels[key] = _track_values(track)

    operations = document["construction"]["operations"]
    if any(
        Evaluator._split_slot(slot)[0] in animated_operations
        for op in operations
        for slot in op["inputs"].values()
    ):
        raise ValueError(f"{_RANGE_ERROR}（构造动画带有下游操作）")
    animated_geometry: dict[str, float] = {}
    for op in operations:
        identity = op["id"]
        if identity not in animated_operations:
            continue
        kind = _PRIMITIVE_OPERATIONS.get(op["type"])
        if kind is None:
            raise ValueError(f"{_RANGE_ERROR}（构造动画类型 {op['type']}）")
        params = op["parameters"]
        for _, size in _PRIMITIVE_AXES[kind]:
            if min(channels.get(("operation", identity, size), [params[size]])) <= 0:
                raise ValueError(f"{_RANGE_ERROR}（构造动画包含非正尺寸）")
        animated_geometry[identity] = max(
            _sum(
                _svg_number_bound(
                    _channel_magnitude(channels, "operation", identity, position, params[position])
                ),
                _svg_number_bound(
                    _channel_magnitude(channels, "operation", identity, size, params[size])
                ),
            )
            for position, size in _PRIMITIVE_AXES[kind]
        )

    groups: dict[str, tuple[float, float]] = {}
    for group in document.get("groups", []):
        transform = group.get("transform")
        if transform is None:
            continue
        coefficient, offset = _group_affine_bound(group["id"], transform, channels)
        bound = _product(2.0, coefficient), offset
        for member in group["members"]:
            groups[member] = bound

    camera = document["presentation"].get("camera")
    camera_matrix = None
    if camera is not None:
        coefficient, offset = _camera_affine_bound(camera, channels)
        camera_matrix = _product(2.0, coefficient), offset

    scene = scene_at(0)
    bindings = {
        binding["entity"]: Evaluator._split_slot(binding["slot"])[0]
        for binding in document["construction"]["output_bindings"]
        if binding["property"] == "geometry"
    }
    for entity in scene.entities:
        geometry = entity.geometry
        group_matrix = groups.get(entity.entity_id)
        stroke = _svg_number_bound(entity.style.stroke_width if entity.style else 0.01)
        animated = animated_geometry.get(bindings[entity.entity_id])
        if animated is None:
            source = geometry["source"] if group_matrix is not None else geometry
            extent = _geometry_extent(source, stroke)
        else:
            extent = _sum(animated, stroke)
        if group_matrix is not None:
            extent = _extent_with_matrix(extent, *group_matrix)
        if camera_matrix is not None:
            extent = _extent_with_matrix(extent, *camera_matrix)
        # With coordinates in [-E, E] and E >= 1, _fit's width and height
        # are at most 2.4E after padding, and its origins are at most 1.2E.
        # Also leave room for adding a box dimension to its origin and for
        # subtracting fitted extremes. The pixel aspect ratio is at most 1.
        _product(8.0, max(1.0, extent))
    return scene

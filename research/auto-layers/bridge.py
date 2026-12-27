"""Turn a layer candidate into a preview, or explicitly accept an isolated copy.

Each fill becomes an independently editable entity. Compound CreatePath contours
use SVG nonzero winding, so the source must wind holes opposite to their shell.
Opacity is per path, including each corresponding shadow, not a compositing group.
No project handles, user-supplied operations, external locators or files are accepted.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from svm.artifacts import ArtifactStore
from svm.cli import _validate_schema
from svm.evaluator import Evaluator, Quality, canonical_bytes
from svm.motion import MotionEvaluator
from svm.path_bounds import canonical_path_bounds
from svm.proposals import GeneratorProvenance, Proposal, ProposalAcceptor
from svm.renderers import SVGRenderer, SVGRenderOptions
from svm.revisions import (
    AddKeyframeChange,
    AppendReferencesChange,
    AppendSceneFragmentChange,
    CreateStyleTrackChange,
    RevisionStore,
    Transaction,
)
from svm.scene import build_evaluated_scene
from svm.studio import MAX_TICK, _empty

# editor/studio/studio.js fileInput checks UTF-8 file size before JSON.parse.
MAX_PROJECT_BYTES = 512 * 1024
_LIMIT = "Studio 工程超过 512 KiB，请减少路径或简化轮廓后重试。"
_TOKEN = re.compile(
    r"[MLQCZ]|[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[ \n\t\r]+|,"
)
_ARITY = {"M": 2, "L": 2, "Q": 4, "C": 6}


def _fields(value: Any, keys: str) -> None:
    if type(value) is not dict or value.keys() != set(keys.split()):
        raise ValueError(f"候选字段必须恰好为 {keys}")


def _number(value: Any, *, opacity: bool = False) -> None:
    if type(value) not in (float, int) or not -1e9 <= value <= 1e9:
        raise ValueError("无效或越界的坐标")
    if opacity and not 0 <= value <= 1:
        raise ValueError("不透明度必须在 0 到 1 之间")


def _color(value: Any) -> None:
    if type(value) is not str or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
        raise ValueError("填色必须是六位 RGB 十六进制值")


def _bounds(d: str) -> list[float]:
    """Check all command arities and subpath closures before using the Core parser."""
    pos = count = segments = 0
    command = ""
    comma = False
    while pos < len(d):
        match = _TOKEN.match(d, pos)
        if not match:
            raise ValueError("仅支持绝对坐标 M L Q C Z")
        token = match[0]
        pos = match.end()
        if token.isspace():
            continue
        if token == ",":
            if comma or not count:
                raise ValueError("无效的路径分隔符")
            comma = True
        elif token in _ARITY or token == "Z":
            if comma or (token == "M") != (command == ""):
                raise ValueError("每条子路径都必须从 M 开始并以 Z 闭合")
            if command:
                arity = _ARITY[command]
                if not count or count % arity:
                    raise ValueError("路径命令缺少坐标")
                segments += count // arity - int(command == "M")
            if token == "Z":
                if not segments:
                    raise ValueError("不支持空轮廓")
                command = ""
                segments = 0
            else:
                command = token
            count = 0
        else:
            if not command:
                raise ValueError("路径坐标缺少命令")
            _number(float(token))
            comma = False
            count += 1
    if command or not d.strip():
        raise ValueError("路径必须闭合")
    bounds = list(canonical_path_bounds(d))
    if bounds[0] == bounds[2] or bounds[1] == bounds[3]:
        raise ValueError("路径须具有非零宽高")
    return bounds


def _translate(key: str, source: str, x: float, y: float) -> dict:
    return {
        "id": key,
        "type": "Transform",
        "inputs": {"geometry": source + ".geometry"},
        "parameters": {"matrix": [1, 0, 0, 1, x, y]},
    }


def _layer(layer: dict) -> AppendSceneFragmentChange:
    _fields(layer, "id name paths x y visible opacity shadow")
    name, lid = layer["name"], layer["id"]
    if type(lid) is not str or not re.fullmatch("[a-z0-9]+", lid):
        raise ValueError("图层 ID 仅支持小写英文字母和数字")
    if type(name) is not str or not name.strip() or re.search(r"[\x00-\x1f\ufffe\uffff]", name):
        raise ValueError("无效的图层名")
    if type(layer["visible"]) is not bool:
        raise ValueError("图层可见性必须为布尔值")
    x, y = layer["x"], layer["y"]
    _number(x)
    _number(y)
    _number(layer["opacity"], opacity=True)
    alpha = layer["opacity"] if layer["visible"] else 0
    shadow = layer["shadow"]
    if shadow is not None:
        _fields(shadow, "dx dy color opacity")
        _number(shadow["dx"])
        _number(shadow["dy"])
        _number(shadow["opacity"], opacity=True)
        _color(shadow["color"])
    paths = layer["paths"]
    if type(paths) is not list or not paths:
        raise ValueError("每个图层至少需要一条路径")

    if len(paths) * (len(name.encode()) + len(lid) + 100) > MAX_PROJECT_BYTES:
        raise ValueError(_LIMIT)
    entities, operations, bindings, styles = [], [], [], []
    faces, shades = [], []

    def paint(key: str, label: str, source: str, color: str, opacity: float) -> str:
        entity = "entity:" + key
        entities.append({"id": entity, "name": label})
        bindings.append({"entity": entity, "property": "geometry", "slot": source + ".geometry"})
        styles.append(
            dict(entity=entity, fill=color, stroke="none", stroke_width=0, opacity=opacity)
        )
        return entity

    for index, path in enumerate(paths):
        _fields(path, "d color")
        _color(path["color"])
        d = path["d"]
        if type(d) is not str:
            raise ValueError("路径须为字符串")
        label = name if len(paths) == 1 else f"{name} · {index + 1}"
        key = f"{lid}-{index}"
        source = f"op:{key}"
        operations.append(
            dict(id=source, type="CreatePath", inputs={}, parameters={"d": d, "bounds": _bounds(d)})
        )
        if x or y:
            operations.append(_translate(source + "-move", source, x, y))
            source += "-move"
        faces.append(paint(key, label, source, path["color"], alpha))
        if shadow is not None:
            offset = f"op:{key}-shade"
            operations.append(_translate(offset, source, shadow["dx"], shadow["dy"]))
            shades.append(
                paint(
                    key + "-shade",
                    label + " · 投影",
                    offset,
                    shadow["color"],
                    alpha * shadow["opacity"],
                )
            )
    return AppendSceneFragmentChange(
        tuple(entities), tuple(operations), tuple(bindings), tuple(shades + faces), tuple(styles)
    )


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"证据中不允许非有限数值 {value}")


_STATIC = "请切换为静态工程。"
_IDENTITY = (1, 0, 0, 1, 0, 0)


def _time_grid(scene: dict, motion: dict, recorded: dict) -> tuple[list[int], int]:
    if not isinstance(motion, dict) or not isinstance(recorded, dict):
        raise ValueError("缺少动画来源")
    for key in ("used", "source", "observations", "reference"):
        default = 0 if key == "reference" else None
        if canonical_bytes(motion.get(key, default)) != canonical_bytes(recorded.get(key, default)):
            raise ValueError("运动记录与预览证据不一致")
    n = motion.get("used")
    source = motion.get("source")
    if (
        type(n) is not int
        or not 2 <= n <= 24
        or motion.get("reference", 0) != 0
        or not isinstance(source, dict)
    ):
        raise ValueError("动画要求以首帧为参考，且包含 2–24 帧")
    for key in ("width", "height"):
        if source.get(key, scene[key]) != scene[key]:
            raise ValueError("视频与工程尺寸不符")
    pts = source.get("pts")
    if not isinstance(pts, list) or len(pts) < n:
        raise ValueError("运动时间戳缺失")
    for p in pts[:n]:
        _number(p)
    # Match the SVG preview's final hold. Keep a 1 ms integer grid in Studio.
    ticks = [round((p - pts[0]) * 1000) for p in pts[:n]]
    end = round((pts[n - 1] - pts[0] + pts[n - 1] - pts[n - 2]) * 1000) - 1
    if any(ticks[i] <= ticks[i - 1] for i in range(1, n)) or not ticks[-1] <= end <= MAX_TICK:
        raise ValueError("时间戳在毫秒网格上重复、逆序或超出 Studio 时间范围")
    return ticks, end


def _pair(value: Any) -> tuple[float, float]:
    if type(value) is not list or len(value) != 2:
        raise ValueError("缺少二维运动坐标")
    _number(value[0])
    _number(value[1])
    return value[0], value[1]


def _matrices(layer: dict, motion: dict, n: int) -> list[tuple]:
    if not isinstance(motion, dict):
        raise ValueError("不支持的运动记录")
    values = motion.get("values")
    if type(values) is not list or len(values) != n:
        raise ValueError("运动姿态与帧数不符")
    if motion.get("type") == "translate":
        matrices = [(1, 0, 0, 1, *_pair(v)) for v in values]
    elif motion.get("type") == "similarity":
        matrices = []
        x, y = layer["x"], layer["y"]
        for v in values:
            if type(v) is not list or len(v) != 4:
                raise ValueError("需要四个相似变换系数")
            for c in v:
                _number(c)
            a, b, tx, ty = v
            if math.hypot(a, b) < 1e-9:
                raise ValueError("不支持退化相似变换")
            matrices.append((a, b, -b, a, tx + (1 - a) * x + b * y, ty - b * x + (1 - a) * y))
    elif motion.get("type") == "rotate":
        x, y = _pair(motion.get("center"))
        # The static geometry already has the user's outer offset and shadow.
        # Rotate around the shifted pivot so the user's offset stays in screen space.
        x += layer["x"]
        y += layer["y"]
        matrices = []
        for angle in values:
            _number(angle)
            rad = math.radians(angle)
            a, b = math.cos(rad), math.sin(rad)
            m = (a, b, -b, a, x - a * x + b * y, y - b * x - a * y)
            matrices.append(tuple(round(c, 12) for c in m))
    else:
        raise ValueError("动画只支持平移、旋转或相似变换")
    if matrices[0] != _IDENTITY:
        raise ValueError("参考帧必须无位移、无旋转且缩放为 1")
    return matrices


def _pose(
    fragment: AppendSceneFragmentChange, matrix: tuple, index: int
) -> AppendSceneFragmentChange:
    """Copy only bindings, styles and transforms. Source paths stay shared."""
    suffix = f"-f{index}"
    operations = []
    bindings = []
    for binding in fragment.output_bindings:
        entity = binding["entity"] + suffix
        op = "op:" + entity.removeprefix("entity:")
        operations.append(
            dict(
                id=op,
                type="Transform",
                inputs={"geometry": binding["slot"]},
                parameters={"matrix": list(matrix)},
            )
        )
        bindings.append(dict(entity=entity, property="geometry", slot=op + ".geometry"))
    return AppendSceneFragmentChange(
        tuple(
            {"id": e["id"] + suffix, "name": f"{e['name']} · {index + 1}"}
            for e in fragment.entities
        ),
        tuple(operations),
        tuple(bindings),
        tuple(e + suffix for e in fragment.render_entries),
        tuple({**s, "entity": s["entity"] + suffix, "fill": "none"} for s in fragment.styles),
    )


def _animate(scene: dict, motion: dict, recorded: dict, fragments: list) -> list:
    ticks, end = _time_grid(scene, motion, recorded)
    observations = motion.get("observations")
    if type(observations) is not dict or observations.keys() != {
        layer["id"] for layer in scene["layers"]
    }:
        raise ValueError("运动记录与图层不匹配")
    result = []
    moving = False
    entities = 0
    for layer, fragment in zip(scene["layers"], fragments, strict=True):
        record = observations[layer["id"]]
        if type(record) is not dict or "motion" not in record:
            raise ValueError("缺少图层运动记录")
        if record["motion"] is None:
            result.append(fragment)
            continue
        poses = _matrices(layer, record["motion"], len(ticks))
        if len(set(poses)) == 1:
            result.append(fragment)
            continue
        moving |= layer["visible"] and layer["opacity"] > 0
        entities += len(fragment.entities) * len(set(poses))
        if entities * 400 > MAX_PROJECT_BYTES:
            raise ValueError(_LIMIT)
        for matrix in dict.fromkeys(poses):
            first = poses.index(matrix)
            pose = fragment if not first else _pose(fragment, matrix, first)
            result.append(pose)
            for style, source in zip(pose.styles, fragment.styles, strict=True):
                entity = style["entity"]
                slug = entity.removeprefix("entity:")
                track = "track:" + slug
                result.append(CreateStyleTrackChange(track, entity, "fill", 1000))
                previous = None
                for tick, active in zip(ticks, poses, strict=True):
                    fill = source["fill"] if matrix == active else "none"
                    if fill != previous:
                        result.append(
                            AddKeyframeChange(track, f"keyframe:{slug}-{tick}", tick, fill)
                        )
                        previous = fill
                if matrix == poses[-1] and end > result[-1].tick:
                    result.append(AddKeyframeChange(track, f"keyframe:{slug}-{end}", end, previous))
    if not moving:
        raise ValueError("没有可见且可用的运动姿态")
    return result


def propose(
    scene: dict, evidence: bytes, *, accept: bool = False, motion: dict | None = None
) -> dict:
    """Preview a still or measured poses. Accept only into a new private memory store.

    Save the returned document using canonical_bytes, without pretty-printing.
    The digest is the hex SHA-256 of those exact bytes in either mode.
    """
    try:
        return _propose(scene, evidence, accept, motion)
    except ValueError as exc:
        if motion is None:
            raise
        raise ValueError(f"{exc} {_STATIC}") from exc


def _propose(scene: dict, evidence: bytes, accept: bool, motion: dict | None) -> dict:
    if type(accept) is not bool:
        raise ValueError("accept 必须为显式布尔值")
    _fields(scene, "width height layers")
    width, height = scene["width"], scene["height"]
    if not all(type(n) is int and 0 < n <= 1_000_000 for n in (width, height)):
        raise ValueError("画布宽高须为有效正整数")
    layers = scene["layers"]
    if type(layers) is not list or not layers:
        raise ValueError("候选没有可导入的图层")
    if type(evidence) is not bytes:
        raise ValueError("需要 UTF-8 JSON 证据字节")
    recorded = json.loads(evidence.decode("utf-8"), parse_constant=_reject_nonfinite)
    # Reject impossible payloads before any curve parsing or scene expansion.
    if len(canonical_bytes(scene)) > MAX_PROJECT_BYTES:
        raise ValueError(_LIMIT)
    fragments = []
    ids = set()
    size = 0
    for layer in layers:
        fragment = _layer(layer)
        if layer["id"] in ids:
            raise ValueError("图层 ID 重复")
        ids.add(layer["id"])
        fragments.append(fragment)
        size += len(canonical_bytes([fragment.entities, fragment.operations, fragment.styles]))
        if size > MAX_PROJECT_BYTES:
            raise ValueError(_LIMIT)

    changes = fragments if motion is None else _animate(scene, motion, recorded, fragments)
    artifacts = ArtifactStore()
    reference = artifacts.import_bytes(evidence, media_type="application/json").document_reference()
    initial = _empty()
    initial["document_id"] = f"document:auto-layers-{width}x{height}"
    if motion is not None:
        initial["document_id"] = f"document:studio-authored-auto-layers-{width}x{height}"
    store = RevisionStore.create(initial)
    base = store.head
    transaction = Transaction(
        "transaction:auto-layers",
        (AppendReferencesChange((reference,)), *changes),
        "Import proposed still-frame layers into a separate Studio project"
        if motion is None
        else "Author proposed poses in a separate Studio project",
    )
    proposal = Proposal(
        "proposal:auto-layers",
        base,
        GeneratorProvenance(
            "research:auto-layers",
            "0.1",
            "svm-core",
            "static-paths@0.1" if motion is None else "layer-poses@0.1",
        ),
        transaction,
        required_artifact_ids=(reference["id"],),
    )
    authority = ProposalAcceptor()
    preview = authority.validate(store, proposal, artifacts)
    if store.head != base or len(store.revisions) != 1:
        raise RuntimeError("Preview changed the base revision")
    packed = canonical_bytes(preview)
    if len(packed) > MAX_PROJECT_BYTES:
        raise ValueError(_LIMIT)
    _validate_schema(preview)
    frame = (
        build_evaluated_scene(preview, Evaluator(preview))
        if motion is None
        else MotionEvaluator(preview).evaluate(0, Quality.FINAL).scene
    )
    svg = SVGRenderer(
        SVGRenderOptions(width=width, height=height, view_box=(0, 0, width, height))
    ).render(frame)
    revision = document = None
    if accept:
        revision = authority.accept(store, proposal, artifacts).revision_id
        document = store.get_document(revision)
        if canonical_bytes(document) != packed:
            raise RuntimeError("Accepted document differed from its validated preview")
    return {
        "document": document,
        "svg": svg,
        "base": base,
        "revision": revision,
        "digest": hashlib.sha256(packed).hexdigest(),
    }

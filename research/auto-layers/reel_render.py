"""Strictly path-only reel rendering. Media pixels never enter the renderer."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from pathlib import Path

import numpy as np

SCHEMA = "svm-vector-reel/1"
EDIT_SCHEMA = "svm-reel-edits/1"
CLASSIFICATION = "experimental-only-not-svm-evidence"
MAX_BYTES = 5 * 1024 * 1024
_ID = re.compile(r"[a-z][a-z0-9]{0,40}")
_TRACK = re.compile(r"t[0-9]{1,8}")
_PATH = re.compile(r"M[MLQCZ0-9.\- ]+Z")
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")


def valid_track(key: str) -> bool:
    return _TRACK.fullmatch(key) is not None


def pack(data) -> bytes:
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(root: Path, i: int, drawing: dict) -> str:
    raw = pack(drawing)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"第 {i + 1} 帧超出矢量预算")
    blob = gzip.compress(raw, compresslevel=3, mtime=0)
    with (root / "frames" / f"{i}.json.gz").open("xb") as f:
        f.write(blob)
    return digest(blob)


def load(root: Path, i: int, sha: str) -> dict:
    p = root / "frames" / f"{i}.json.gz"
    if (
        p.is_symlink()
        or p.stat().st_size > MAX_BYTES + 4096
        or p.parent.resolve() != (root.resolve() / "frames")
    ):
        raise ValueError("矢量文件路径或大小异常")
    data = p.read_bytes()
    if digest(data) != sha:
        raise ValueError("帧文件已修改")
    import io

    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("帧解压超出预算")
    return json.loads(raw)


def validate(record: dict, spec: dict) -> list[dict]:
    if (
        type(record) is not dict
        or set(record) != {"schema", "project", "edits"}
        or record["schema"] != EDIT_SCHEMA
        or record["project"] != spec["id"]
        or type(record["edits"]) is not list
        or len(record["edits"]) > 1000
    ):
        raise ValueError("编辑记录与当前工程不匹配或超出限制")
    expected = set("id start end x y visible opacity color".split())
    allowed = expected | {"colors", "track", "tint"}
    for e in record["edits"]:
        if type(e) is not dict or not expected <= set(e) <= allowed:
            raise ValueError("无效编辑字段")
        if (
            not isinstance(e["id"], str)
            or not _ID.fullmatch(e["id"])
            or any(type(e[k]) is not int for k in ("start", "end", "x", "y"))
            or not 0 <= e["start"] <= e["end"] < len(spec["pts"])
            or abs(e["x"]) > spec["width"]
            or abs(e["y"]) > spec["height"]
            or type(e["visible"]) is not bool
            or type(e["opacity"]) not in (int, float)
            or not 0 <= e["opacity"] <= 1
            or (e["color"] is not None and not _COLOR.fullmatch(str(e["color"])))
        ):
            raise ValueError("图层范围、坐标或颜色无效")
        if e["id"] == spec.get("garment", {}).get("id") and (e["x"] or e["y"] or "colors" in e):
            raise ValueError("上衣换色仅支持原位整层着色")
        if "track" in e:
            key = e["track"]
            if type(key) is not str or not valid_track(key) or "colors" in e:
                raise ValueError("对象轨迹无效")
            indices = [
                i
                for i, f in enumerate(spec.get("frames", []))
                if f.get("tracks", {}).get(e["id"]) == key
            ]
            if len(indices) < 2 or indices[0] != e["start"] or indices[-1] != e["end"]:
                raise ValueError("对象范围必须与当前工程内的整条候选轨迹一致")
        if "tint" in e and (
            e["color"] is not None or type(e["tint"]) is not str or not _COLOR.fullmatch(e["tint"])
        ):
            raise ValueError("保留明暗的改色参数无效")
        colors = e.get("colors", {})
        if (
            type(colors) is not dict
            or (colors and e["start"] != e["end"])
            or any(
                not re.fullmatch(r"0|[1-9][0-9]{0,3}", k) or not _COLOR.fullmatch(str(v))
                for k, v in colors.items()
            )
        ):
            raise ValueError("单路径颜色仅能用于当前帧")
        if "frames" in spec:
            counts = [
                spec["frames"][i]["paints"].get(e["id"], 0) for i in range(e["start"], e["end"] + 1)
            ]
            if not any(counts) or any(int(k) >= counts[0] for k in colors):
                raise ValueError("选定范围没有指定图层或填色")
    return record["edits"]


def tint(original: str, target: str) -> str:
    """Match the browser's positive half-up rounding, keep neutral details."""
    rgb = bytes.fromhex(original[1:])
    level = max(rgb)
    weight = min(1.0, (level - min(rgb)) / 48)
    values = [
        int(a * (1 - weight) + b * level / 255 * weight + 0.5)
        for a, b in zip(rgb, bytes.fromhex(target[1:]), strict=True)
    ]
    return "#" + bytes(values).hex().upper()


def fabric(color: str, light: int) -> str:
    """255 is the requested swatch. Higher exposure interpolates towards white."""
    if type(light) is not int or not 0 <= light <= 510:
        raise ValueError("衣料曝光参数无效")
    scale = min(light, 510 - light)
    white = max(light - 255, 0)
    return (
        "#"
        + bytes(white + (v * scale + 127) // 255 for v in bytes.fromhex(color[1:])).hex().upper()
    )


def svg(data: dict, w: int, h: int, i: int, edits: list[dict]) -> bytes:
    membership = {layer["id"]: layer.get("track") for layer in data["layers"]}
    active = {
        e["id"]: e
        for e in edits
        if e["start"] <= i <= e["end"]
        and ("track" not in e or membership.get(e["id"]) == e["track"])
    }
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
    ]
    seen = set()
    for layer in data["layers"]:
        key = layer["id"]
        if key in seen or not _ID.fullmatch(key):
            raise ValueError("图层编号重复或格式错误")
        seen.add(key)
        e = active.get(key, {})
        garment = layer.get("effect") == "fabric"
        # Inactive adjustment masks contribute no paint or edges to the base.
        if garment and not (e.get("tint") or e.get("color")):
            continue
        if not e.get("visible", True):
            continue
        parts.append(f'<g id="{key}" transform="translate({e.get("x", 0)} {e.get("y", 0)})">')
        for j, path in enumerate(layer["paths"]):
            color = e.get("colors", {}).get(str(j)) or e.get("color")
            if garment and e.get("tint"):
                color = fabric(e["tint"], path["light"])
            if not color:
                color = tint(path["color"], e["tint"]) if e.get("tint") else path["color"]
            d = path["d"]
            if not _COLOR.fullmatch(color) or not _PATH.fullmatch(d):
                raise ValueError("仅支持十六进制填色与绝对闭合路径")
            parts.append(f'<path fill="{color}" opacity="{e.get("opacity", 1)}" d="{d}"/>')
        parts.append("</g>")
    return ("".join(parts) + "</svg>").encode()


def raster(xml: bytes, w: int, h: int, out_w: int, out_h: int) -> np.ndarray:
    import pymupdf as pdf

    with pdf.open(stream=xml, filetype="svg") as document:
        pix = document[0].get_pixmap(matrix=pdf.Matrix(out_w / w, out_h / h), alpha=False)
        if (pix.width, pix.height, pix.n) != (out_w, out_h, 3):
            raise ValueError("渲染尺寸不一致")
        return np.frombuffer(pix.samples, np.uint8).reshape(out_h, out_w, 3)[:, :, ::-1].copy()

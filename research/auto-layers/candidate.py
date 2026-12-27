"""Read-only candidate, review and explicit standalone Studio hand-off."""

from __future__ import annotations

import base64
import copy
import hashlib
import math
import re
import secrets
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2 as cv
from bridge import propose
from media import decode
from pipeline import analyze, packed


def thumbnails(frames):
    for i, f in enumerate(frames):
        mime = "jpeg" if i else "png"
        args = [cv.IMWRITE_JPEG_QUALITY, 86] if i else [cv.IMWRITE_PNG_COMPRESSION, 1]
        ok, buf = cv.imencode("." + mime, f, args)
        if not ok:
            raise ValueError("帧预览生成失败")
        yield "data:image/" + mime + ";base64," + base64.b64encode(buf).decode("ascii")


def read(path: Path, start: float, count: int, model: bool = True) -> tuple[dict, list[str]]:
    t = time.monotonic()
    frames, metadata = decode(path, start, count)
    result = analyze(frames, metadata, use_model=model)
    result["elapsed"] = round(time.monotonic() - t, 3)
    return result, list(thumbnails(frames[: result["evidence"]["used"]]))


def controls(scene):
    return [
        {k: copy.deepcopy(layer[k]) for k in ("id", "x", "y", "visible", "opacity", "shadow")}
        | {"colors": [p["color"] for p in layer["paths"]]}
        for layer in scene["layers"]
    ]


def apply(scene: dict, edits: list) -> dict:
    allowed = {layer["id"]: layer for layer in scene["layers"]}
    if type(edits) is not list or len(edits) != len(allowed):
        raise ValueError("图层数量不匹配")
    result = []
    for edit in edits:
        if type(edit) is not dict or set(edit) != set(
            "id x y visible opacity shadow colors".split()
        ):
            raise ValueError("无效的图层参数")
        lid = edit["id"]
        if not isinstance(lid, str) or lid not in allowed:
            raise ValueError("重复或未知图层")
        layer = copy.deepcopy(allowed.pop(lid))
        colors = edit["colors"]
        if not isinstance(colors, list) or len(colors) != len(layer["paths"]):
            raise ValueError("填色与轮廓不匹配")
        for path, fill in zip(layer["paths"], colors, strict=True):
            if not isinstance(fill, str) or not re.fullmatch("#[0-9a-fA-F]{6}", fill):
                raise ValueError("填色无效")
            path["color"] = fill
        if edit["shadow"] is not None and layer["shadow"] is None:
            raise ValueError("无法添加未经检测的投影")
        for k in ("x", "y"):
            if type(edit[k]) not in (int, float) or not abs(edit[k]) <= max(
                scene["width"], scene["height"]
            ):
                raise ValueError("图层偏移越界")
        for k in ("x", "y", "visible", "opacity", "shadow"):
            layer[k] = edit[k]
        result.append(layer)
    if not any(layer["visible"] and layer["opacity"] for layer in result):
        raise ValueError("请至少保留一个可见图层")
    return {**scene, "layers": result}


def has_motion(scene, evidence):
    return evidence["used"] > 1 and any(
        layer["visible"]
        and layer["opacity"] > 0
        and (m := evidence["observations"][layer["id"]]["motion"])
        and any(p != m["values"][0] for p in m["values"][1:])
        for layer in scene["layers"]
    )


def animation(scene, evidence):
    """Experimental animation of measured poses. This does not author SVM Tracks."""
    w, h = scene["width"], scene["height"]
    root = ET.Element(
        "svg",
        xmlns="http://www.w3.org/2000/svg",
        width=str(w),
        height=str(h),
        viewBox=f"0 0 {w} {h}",
    )
    ET.SubElement(root, "title").text = "SVM · 观测运动候选"
    data = evidence["source"]
    pts = data["pts"][: evidence["used"]]
    last = (pts[-1] - pts[-2]) if len(pts) > 1 else 1 / data["fps"]
    duration = pts[-1] - pts[0] + last
    times = [str((p - pts[0]) / duration) for p in pts] + ["1"]
    for layer in scene["layers"]:
        if not layer["visible"]:
            continue
        key = layer["id"]
        g = ET.SubElement(root, "g", id=key, transform=f"translate({layer['x']} {layer['y']})")
        ET.SubElement(g, "title").text = layer["name"]
        motion = evidence["observations"][key]["motion"]
        if motion and len(pts) > 1:
            poses = motion["values"]
            if motion["type"] == "similarity":
                transforms = [
                    ("translate", [[v[2], v[3]] for v in poses]),
                    ("rotate", [[math.degrees(math.atan2(v[1], v[0]))] for v in poses]),
                    ("scale", [[math.hypot(v[0], v[1])] for v in poses]),
                ]
            elif motion["type"] == "rotate":
                transforms = [("rotate", [[v, *motion["center"]] for v in poses])]
            else:
                transforms = [("translate", poses)]
            for kind, args in transforms:
                g = ET.SubElement(g, "g")
                values = [" ".join(map(str, v)) for v in args]
                ET.SubElement(
                    g,
                    "animateTransform",
                    attributeName="transform",
                    type=kind,
                    dur=f"{duration:.9f}s",
                    repeatCount="indefinite",
                    calcMode="discrete",
                    values=";".join(values + [values[-1]]),
                    keyTimes=";".join(times),
                )
        shadow = layer["shadow"]
        if shadow:
            shade = ET.SubElement(g, "g", transform=f"translate({shadow['dx']} {shadow['dy']})")
            for item in layer["paths"]:
                ET.SubElement(
                    shade,
                    "path",
                    d=item["d"],
                    fill=shadow["color"],
                    opacity=str(shadow["opacity"] * layer["opacity"]),
                )
        for item in layer["paths"]:
            ET.SubElement(g, "path", d=item["d"], fill=item["color"], opacity=str(layer["opacity"]))
    return ET.tostring(root, encoding="unicode")


class Review:
    """One pending preview. Never accept geometry or arbitrary Changes from the browser."""

    def __init__(self, result):
        self.result = result
        self.pending = None
        self.accepted = None

    def preview(self, edits, *, include_motion=False):
        self.pending = None
        if type(include_motion) is not bool:
            raise ValueError("请明确选择静态或动画工程")
        scene = apply(self.result["scene"], edits)
        data = self.result["evidence"]
        moving = has_motion(scene, data)
        if include_motion and not moving:
            raise ValueError("没有可见且可用的运动姿态，请预览静态工程。")
        motion = data if include_motion else None
        evidence = packed({**data, "edits": edits, "useMotion": include_motion})
        reply = propose(scene, evidence, motion=motion)
        ticket = secrets.token_hex(20)
        self.pending = (ticket, scene, evidence, reply["digest"], motion)
        return dict(
            ticket=ticket,
            svg=reply["svg"],
            digest=reply["digest"],
            animation=animation(scene, data) if moving else None,
            useMotion=include_motion,
            evidenceHash=hashlib.sha256(evidence).hexdigest(),
            base=reply["base"],
        )

    def accept(self, ticket):
        if not self.pending or not isinstance(ticket, str) or ticket != self.pending[0]:
            raise ValueError("预览已过期，请重新预览。")
        _, scene, evidence, digest, motion = self.pending
        self.pending = None
        reply = propose(scene, evidence, accept=True, motion=motion)
        if reply["digest"] != digest:
            raise RuntimeError("预览与接受结果不一致")
        self.accepted = reply
        return {
            "document": reply["document"],
            "digest": digest,
            "revision": reply["revision"],
            "evidence": evidence.decode("utf8"),
        }

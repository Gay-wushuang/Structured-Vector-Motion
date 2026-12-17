"""Layered, fully opaque raster clips with a separately scored occurrence ledger."""

from __future__ import annotations

from PIL import Image, ImageDraw

from .fixtures import CaseSpec, StagedFile, _json_file
from .pngio import encode_png


def scene_case(split: str) -> CaseSpec:
    validation = split == "validation"
    case_id = "B-N-13" if validation else "B-N-03"
    # Both rectangles have identical size and colour. Labels are scorer-only.
    # Tuple fields are subject x, companion x, and the independently scripted event.
    poses = [
        (10, 78, "VISIBLE"),
        (14, 72, "VISIBLE"),
        (72, 14, "VISIBLE"),
        (68, 76, "VISIBLE"),
        (22, 76, "VISIBLE"),
        (39, 23, "OCCLUDED"),
        (42, 24, "OCCLUDED"),
    ]
    if validation:
        poses += [(40, 25, "OCCLUDED"), (70, 23, "VISIBLE")]
    else:
        poses += [(25, 74, "VISIBLE")]
    poses += [
        (108, 34, "OUT_OF_FRAME"),
        (113, 38, "OUT_OF_FRAME"),
        (0, 0, "MISSING"),
        (27, 71, "VISIBLE"),
    ]
    width, height = (112, 52) if validation else (100, 48)
    y = 19 if validation else 13
    size = 4
    files = []
    probes = {}
    owners = {}
    visible = []
    for tick, (x, companion, state) in enumerate(poses):
        if state == "MISSING":
            continue
        if validation:
            x, companion = width - x - size - 8, width - companion - size - 8
        image = Image.new("L", (width, height))
        draw = ImageDraw.Draw(image)
        for actor_x in (x, companion):
            draw.rectangle((actor_x, y, actor_x + size - 1, y + size - 1), fill=200)
        if state == "OCCLUDED":
            draw.rectangle((x - 1, y - 1, x + size, y + size), fill=96)
        probes[str(tick)] = [x, y, x + size, y + size]
        if state == "VISIBLE":
            visible.append(tick)
            owners[f"observation:{tick}-{x}-{y}"] = "subject"
        owners[f"observation:{tick}-{companion}-{y}"] = "companion"
        files.append(
            StagedFile(
                f"frames/{tick}.png",
                "raster-frame",
                "image/png",
                content=encode_png(width, height, 0, image.tobytes()),
            )
        )
    end = 7 if validation else 6
    intervals = [
        {"start_tick": 5, "end_tick": end, "state": "OCCLUDED", "reason": "opaque_cover"},
        {
            "start_tick": end + 2,
            "end_tick": end + 3,
            "state": "OUT_OF_FRAME",
            "reason": "outside_canvas",
        },
        {"start_tick": end + 4, "end_tick": end + 4, "state": "MISSING", "reason": "no_frame"},
    ]
    truth = {
        "owners": owners,
        "visible": visible,
        "failure_intervals": intervals,
        "occlusion_probe": [4, end + 1],
        "crossing": [1, 2],
        "ambiguity": [2, 3],
        "decoy_probe": [4, 5],
    }
    files.append(
        _json_file(
            "probe.json",
            "visibility-probe",
            {"schedule": list(range(len(poses))), "bounds": probes},
        )
    )
    return CaseSpec(
        case_id,
        "mirrored-decoy-return" if validation else "crossing-clear-return",
        2203 if validation else 2103,
        {"producer": "layered-raster-correspondence"},
        tuple(files),
        (_json_file("motion.json", "truth", truth),),
        "ACCEPT",
        ("B-M1", "B-M6a", "B-M6b", "B-M7", "B-M8", "B-M9"),
    )

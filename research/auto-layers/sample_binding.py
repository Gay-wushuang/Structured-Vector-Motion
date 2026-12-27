"""Keep the source pins for the two authored shot presets outside version control."""

from pathlib import Path
from re import fullmatch
from typing import Literal

PRIVATE = Path(__file__).resolve().parents[2] / "build" / "auto-layers" / "private"


def require_source(preset: Literal["ink", "wardrobe"], digest: str) -> None:
    """Require an independently reviewed local pin, never one supplied by a project."""
    pin = PRIVATE / f"{preset}.sha256"
    try:
        with pin.open("rb") as stream:
            data = stream.read(68)
    except OSError as exc:
        raise ValueError(f"缺少本机样片绑定 {pin.name}，请使用通用研究入口") from exc
    match = fullmatch(rb"([0-9a-f]{64})(?:\r?\n)?", data)
    if not match or digest != match[1].decode("ascii"):
        raise ValueError("样片摘要无效或与本机审核记录不符")

"""Minimal deterministic PNG codec used by acceptance fixtures and scorers.

Only non-interlaced 8-bit grayscale/RGB/RGBA images are supported.  The module
deliberately avoids Pillow so fixture bytes and decoded pixels do not depend on
the production renderer or the tracing extras.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CHANNELS = {0: 1, 2: 3, 6: 4}


class PngError(ValueError):
    pass


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
    )


def encode_png(width: int, height: int, color_type: int, pixels: bytes) -> bytes:
    channels = _CHANNELS.get(color_type)
    if channels is None:
        raise PngError(f"Unsupported color type {color_type}")
    if width <= 0 or height <= 0:
        raise PngError("PNG dimensions must be positive")
    if len(pixels) != width * height * channels:
        raise PngError("PNG pixel payload does not match its dimensions")
    stride = width * channels
    raw = b"".join(b"\x00" + pixels[row * stride : (row + 1) * stride] for row in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return b"".join(
        (
            PNG_SIGNATURE,
            _chunk(b"IHDR", header),
            _chunk(b"IDAT", zlib.compress(raw, 6)),
            _chunk(b"IEND", b""),
        )
    )


def write_png(path: Path, width: int, height: int, color_type: int, pixels: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode_png(width, height, color_type, pixels))


def _paeth(left: int, above: int, upper_left: int) -> int:
    estimate = left + above - upper_left
    left_distance = abs(estimate - left)
    above_distance = abs(estimate - above)
    upper_left_distance = abs(estimate - upper_left)
    if left_distance <= above_distance and left_distance <= upper_left_distance:
        return left
    if above_distance <= upper_left_distance:
        return above
    return upper_left


def _unfilter(raw: bytes, width: int, height: int, channels: int) -> bytes:
    stride = width * channels
    expected = height * (stride + 1)
    if len(raw) != expected:
        raise PngError("PNG scanline payload has an unexpected length")
    output = bytearray(stride * height)
    offset = 0
    for row in range(height):
        filter_type = raw[offset]
        offset += 1
        line = raw[offset : offset + stride]
        offset += stride
        previous_start = (row - 1) * stride
        current_start = row * stride
        for column in range(stride):
            left = output[current_start + column - channels] if column >= channels else 0
            above = output[previous_start + column] if row else 0
            upper_left = (
                output[previous_start + column - channels] if row and column >= channels else 0
            )
            value = line[column]
            if filter_type == 0:
                reconstructed = value
            elif filter_type == 1:
                reconstructed = value + left
            elif filter_type == 2:
                reconstructed = value + above
            elif filter_type == 3:
                reconstructed = value + ((left + above) >> 1)
            elif filter_type == 4:
                reconstructed = value + _paeth(left, above, upper_left)
            else:
                raise PngError(f"Unsupported PNG filter type {filter_type}")
            output[current_start + column] = reconstructed & 0xFF
    return bytes(output)


def decode_png(data: bytes) -> tuple[int, int, int, bytes]:
    if not data.startswith(PNG_SIGNATURE):
        raise PngError("Bytes are not a PNG image")
    offset = len(PNG_SIGNATURE)
    width = height = color_type = None
    bit_depth = compression = filter_method = interlace = None
    compressed = bytearray()
    saw_end = False
    while offset + 8 <= len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        kind = data[offset + 4 : offset + 8]
        payload_start = offset + 8
        payload_end = payload_start + length
        if payload_end + 4 > len(data):
            raise PngError("Truncated PNG chunk")
        payload = data[payload_start:payload_end]
        expected_crc = struct.unpack(">I", data[payload_end : payload_end + 4])[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != expected_crc:
            raise PngError(f"PNG chunk {kind!r} has an invalid CRC")
        if kind == b"IHDR":
            if length != 13:
                raise PngError("PNG IHDR has an invalid length")
            width, height, bit_depth, color_type, compression, filter_method, interlace = (
                struct.unpack(">IIBBBBB", payload)
            )
        elif kind == b"IDAT":
            compressed.extend(payload)
        elif kind == b"tRNS":
            raise PngError("PNG alpha/transparency is unsupported")
        elif kind == b"IEND":
            saw_end = True
            break
        offset = payload_end + 4
    if width is None or height is None or color_type is None or not saw_end:
        raise PngError("PNG is missing IHDR or IEND")
    channels = _CHANNELS.get(color_type)
    if channels is None:
        raise PngError(f"Unsupported PNG color type {color_type}")
    if (bit_depth, compression, filter_method, interlace) != (8, 0, 0, 0):
        raise PngError("Only non-interlaced 8-bit PNG images are supported")
    try:
        raw = zlib.decompress(bytes(compressed))
    except zlib.error as error:
        raise PngError(f"PNG IDAT cannot be decompressed: {error}") from error
    return width, height, color_type, _unfilter(raw, width, height, channels)


def read_png(path: Path) -> tuple[int, int, int, bytes]:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise PngError(f"Cannot read {path}: {error}") from error
    return decode_png(data)


def pixel_sha256_bytes(data: bytes) -> str:
    _, _, _, pixels = decode_png(data)
    return "sha256:" + hashlib.sha256(pixels).hexdigest()


def pixel_sha256_file(path: Path) -> str:
    _, _, _, pixels = read_png(path)
    return "sha256:" + hashlib.sha256(pixels).hexdigest()


def gray_payload(width: int, height: int, foreground: bytes) -> bytes:
    """Convert a 0/255 foreground mask into opaque grayscale background/foreground."""
    if len(foreground) != width * height:
        raise PngError("Mask length does not match its dimensions")
    return bytes(0 if value else 255 for value in foreground)

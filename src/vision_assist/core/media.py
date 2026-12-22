"""Still image reading and atomic file writing."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import cv2
import numpy as np

from vision_assist.core.errors import MediaError
from vision_assist.frames import Frame

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg")


def read_image(path: Path) -> Frame:
    """Decode an image to 8-bit RGB. EXIF orientation is applied and alpha is dropped."""
    try:
        frame = decode_image(path.read_bytes())
    except OSError as error:
        raise MediaError(f"cannot read {path}: {error.strerror}") from error
    if frame is None:
        raise MediaError(f"cannot decode {path}")
    return frame


def write_image(path: Path, frame: Frame) -> None:
    """Encode `frame` in the format that the suffix of `path` names."""
    data = encode_image(frame, path.suffix.lower())
    if data is None:
        raise MediaError(f"cannot encode {path}")
    write_atomic(path, data)


def decode_image(data: bytes) -> Frame | None:
    """Decode image bytes to 8-bit RGB. Return None if they are not a readable image."""
    try:
        decoded = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR_RGB)
    except cv2.error:
        return None
    return None if decoded is None else np.asarray(decoded, dtype=np.uint8)


def encode_image(frame: Frame, suffix: str) -> bytes | None:
    """Encode `frame` in the format of `suffix`. Return None if that format cannot hold it."""
    try:
        encoded, data = cv2.imencode(suffix, cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    except cv2.error:
        return None
    return data.tobytes() if encoded else None


def write_atomic(path: Path, data: bytes) -> None:
    """Write `data` to `path` so that the file is either complete or untouched."""
    with atomic_path(path) as temp:
        temp.write_bytes(data)


@contextmanager
def atomic_path(path: Path) -> Iterator[Path]:
    """Yield a temporary path that replaces `path` on success and is removed on failure."""
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        try:
            yield temp
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    except OSError as error:
        raise MediaError(f"cannot write {path}: {error.strerror}") from error

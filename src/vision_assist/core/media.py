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
        data = np.frombuffer(path.read_bytes(), dtype=np.uint8)
        decoded = cv2.imdecode(data, cv2.IMREAD_COLOR_RGB)
    except OSError as error:
        raise MediaError(f"cannot read {path}: {error.strerror}") from error
    except cv2.error as error:
        raise MediaError(f"cannot decode {path}") from error
    if decoded is None:
        raise MediaError(f"cannot decode {path}")
    return np.asarray(decoded, dtype=np.uint8)


def write_image(path: Path, frame: Frame) -> None:
    """Encode `frame` in the format that the suffix of `path` names."""
    try:
        encoded, data = cv2.imencode(path.suffix.lower(), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    except cv2.error as error:
        raise MediaError(f"cannot encode {path}") from error
    if not encoded:
        raise MediaError(f"cannot encode {path}")
    write_atomic(path, data.tobytes())


def write_atomic(path: Path, data: bytes) -> None:
    """Write `data` to `path` so that the file is either complete or untouched."""
    with atomic_path(path) as temp:
        temp.write_bytes(data)


@contextmanager
def atomic_path(path: Path) -> Iterator[Path]:
    """Yield a temporary path that replaces `path` on success and is deleted on failure."""
    temp = path.with_name(f".{path.stem}.{os.getpid()}.tmp{path.suffix}")
    try:
        try:
            yield temp
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    except OSError as error:
        raise MediaError(f"cannot write {path}: {error.strerror}") from error

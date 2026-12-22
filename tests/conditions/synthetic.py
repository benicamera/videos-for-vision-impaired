from collections.abc import Sequence
from itertools import pairwise

import numpy as np

from vision_assist.frames import Frame

SEVERITIES = (0.0, 0.25, 0.5, 0.75, 1.0)


def grey(level: int, size: int = 64) -> Frame:
    return np.full((size, size, 3), level, dtype=np.uint8)


def noise(height: int = 48, width: int = 64) -> Frame:
    return np.random.default_rng(0).integers(0, 256, (height, width, 3), dtype=np.uint8)


def lamp(background: int = 0) -> Frame:
    """A white disc, a tenth of the frame wide."""
    y, x = np.ogrid[:256, :256]
    frame = grey(background, size=256)
    frame[np.hypot(y - 128, x - 128) < 13] = 255
    return frame


def rises(values: Sequence[float]) -> bool:
    return all(a < b for a, b in pairwise(values))

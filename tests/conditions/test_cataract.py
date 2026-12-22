from collections.abc import Sequence
from itertools import pairwise

import numpy as np
import pytest

from vision_assist.conditions.registry import CONDITIONS
from vision_assist.frames import Frame

SEVERITIES = (0.0, 0.25, 0.5, 0.75, 1.0)

simulate = CONDITIONS["cataract"].simulate


def grey(level: int, size: int = 64) -> Frame:
    return np.full((size, size, 3), level, dtype=np.uint8)


def noise() -> Frame:
    return np.random.default_rng(0).integers(0, 256, (48, 64, 3), dtype=np.uint8)


def edge() -> Frame:
    """Dark left half, light right half, both too dim to cause glare."""
    frame = grey(60, size=256)
    frame[:, 128:] = 200
    return frame


def lamp() -> Frame:
    """A white disc, a tenth of the frame wide, on black."""
    y, x = np.ogrid[:256, :256]
    frame = grey(0, size=256)
    frame[np.hypot(y - 128, x - 128) < 13] = 255
    return frame


def rises(values: Sequence[float]) -> bool:
    return all(a < b for a, b in pairwise(values))


def test_severity_zero_returns_an_identical_copy() -> None:
    frame = noise()
    result = simulate(frame, 0.0)
    assert np.array_equal(result, frame)
    assert not np.shares_memory(result, frame)


def test_same_input_gives_the_same_output() -> None:
    assert np.array_equal(simulate(noise(), 0.6), simulate(noise(), 0.6))


@pytest.mark.parametrize("severity", SEVERITIES)
def test_input_is_not_modified(severity: float) -> None:
    frame = noise()
    simulate(frame, severity)
    assert np.array_equal(frame, noise())


def test_contrast_falls_with_severity() -> None:
    contrasts = []
    for severity in SEVERITIES:
        result = simulate(edge(), severity).astype(float)
        dark, light = result[:, :32].mean(), result[:, -32:].mean()
        contrasts.append((light - dark) / (light + dark))
    assert rises(contrasts[::-1])


def test_edges_get_wider_with_severity() -> None:
    widths = []
    for severity in SEVERITIES:
        row = simulate(edge(), severity)[128, :, 0].astype(float)
        progress = (row - row[0]) / (row[-1] - row[0])
        widths.append(int(np.count_nonzero((progress > 0.05) & (progress < 0.95))))
    assert rises(widths)


def test_white_turns_warmer_with_severity() -> None:
    blues = []
    for severity in SEVERITIES[1:]:
        red, green, blue = simulate(grey(255), severity)[32, 32].tolist()
        assert red > green > blue
        blues.append(blue)
    assert rises(blues[::-1])


def test_halo_around_a_lamp_grows_with_severity() -> None:
    halos = []
    for severity in SEVERITIES:
        result = simulate(lamp(), severity).astype(float)
        beside_lamp, corner = result[128, 128 + 26], result[0, 0]
        halos.append((beside_lamp - corner).mean())
    assert halos[0] == 0
    assert rises(halos)
    assert halos[-1] > 20


def test_glare_fades_in_with_brightness() -> None:
    levels = [simulate(grey(level), 1.0)[32, 32].astype(int) for level in range(200, 256)]
    steps = np.diff(levels, axis=0)
    assert steps.min() >= 0
    assert steps.max() <= 3


def test_dark_scenes_lose_a_larger_share_of_light_than_bright_ones() -> None:
    night, day = (simulate(grey(level), 1.0).mean() / level for level in (40, 180))
    assert night < 0.9 * day


@pytest.mark.parametrize("severity", SEVERITIES)
def test_result_does_not_depend_on_resolution(severity: float) -> None:
    small = lamp()
    small[:, :64] = 200
    large = small.repeat(4, axis=0).repeat(4, axis=1)
    reduced = simulate(large, severity).reshape(256, 4, 256, 4, 3).mean(axis=(1, 3))
    assert np.abs(reduced - simulate(small, severity)).mean() < 0.5

from collections.abc import Callable, Sequence
from itertools import pairwise

import numpy as np
import pytest

from vision_assist.conditions.registry import CONDITIONS
from vision_assist.frames import Frame

SEVERITIES = (0.0, 0.25, 0.5, 0.75, 1.0)

simulate = CONDITIONS["cataract"].simulate
enhance = CONDITIONS["cataract"].enhance

Transform = Callable[[Frame, float], Frame]

both = pytest.mark.parametrize("transform", [simulate, enhance], ids=["simulate", "enhance"])


def grey(level: int, size: int = 64) -> Frame:
    return np.full((size, size, 3), level, dtype=np.uint8)


def noise() -> Frame:
    return np.random.default_rng(0).integers(0, 256, (48, 64, 3), dtype=np.uint8)


def edge(dark: int = 60, light: int = 200) -> Frame:
    """Dark left half, light right half, both too dim to cause glare."""
    frame = grey(dark, size=256)
    frame[:, 128:] = light
    return frame


def lamp(background: int = 0) -> Frame:
    """A white disc, a tenth of the frame wide."""
    y, x = np.ogrid[:256, :256]
    frame = grey(background, size=256)
    frame[np.hypot(y - 128, x - 128) < 13] = 255
    return frame


def rises(values: Sequence[float]) -> bool:
    return all(a < b for a, b in pairwise(values))


def halo(frame: Frame) -> float:
    """How much brighter a `lamp` frame is just outside the disc than in the corner."""
    pixels = frame.astype(float)
    return float((pixels[128, 128 + 26] - pixels[0, 0]).mean())


def edge_width(frame: Frame) -> int:
    """How many pixels an `edge` frame takes to get from its left level to its right one."""
    row = frame[128, :, 0].astype(float)
    progress = (row - row[0]) / (row[-1] - row[0])
    return int(np.count_nonzero((progress > 0.05) & (progress < 0.95)))


def distance(a: Frame, b: Frame) -> float:
    return float(np.abs(a.astype(float) - b).mean())


@both
def test_severity_zero_returns_an_identical_copy(transform: Transform) -> None:
    frame = noise()
    result = transform(frame, 0.0)
    assert np.array_equal(result, frame)
    assert not np.shares_memory(result, frame)


@both
def test_same_input_gives_the_same_output(transform: Transform) -> None:
    assert np.array_equal(transform(noise(), 0.6), transform(noise(), 0.6))


@both
@pytest.mark.parametrize("severity", SEVERITIES)
def test_input_is_not_modified(transform: Transform, severity: float) -> None:
    frame = noise()
    transform(frame, severity)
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
        widths.append(edge_width(simulate(edge(), severity)))
    assert rises(widths)


def test_white_turns_warmer_with_severity() -> None:
    blues = []
    for severity in SEVERITIES[1:]:
        red, green, blue = simulate(grey(255), severity)[32, 32].tolist()
        assert red > green > blue
        blues.append(blue)
    assert rises(blues[::-1])


def test_halo_around_a_lamp_grows_with_severity() -> None:
    halos = [halo(simulate(lamp(), severity)) for severity in SEVERITIES]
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


@both
@pytest.mark.parametrize("severity", SEVERITIES)
def test_result_does_not_depend_on_resolution(transform: Transform, severity: float) -> None:
    small = lamp()
    small[:, :64] = 200
    large = small.repeat(4, axis=0).repeat(4, axis=1)
    reduced = transform(large, severity).reshape(256, 4, 256, 4, 3).mean(axis=(1, 3))
    assert np.abs(reduced - transform(small, severity)).mean() < 0.5


@pytest.mark.parametrize("severity", SEVERITIES[1:])
@pytest.mark.parametrize(
    ("frame", "share_left"),
    [
        (np.full((64, 64, 3), (150, 110, 80), dtype=np.uint8), 0.1),
        # Part of the contrast loss cannot be offset, as neither side can leave the display range.
        (edge(), 0.8),
        (lamp(background=60), 0.2),
    ],
    ids=["flat colour", "edge", "lamp"],
)
def test_enhancing_first_brings_the_simulated_view_closer_to_the_original(
    frame: Frame, share_left: float, severity: float
) -> None:
    unaided = distance(simulate(frame, severity), frame)
    aided = distance(simulate(enhance(frame, severity), severity), frame)
    assert aided < share_left * unaided


@pytest.mark.parametrize("severity", SEVERITIES[1:])
def test_enhancing_first_shrinks_the_simulated_halo(severity: float) -> None:
    frame = lamp(background=60)
    unaided = halo(simulate(frame, severity))
    aided = halo(simulate(enhance(frame, severity), severity))
    assert aided < 0.3 * unaided


# At 0.25 the blur is too small to measure in whole pixels.
@pytest.mark.parametrize("severity", SEVERITIES[2:])
def test_enhancing_first_narrows_the_simulated_edge(severity: float) -> None:
    # A stronger edge would be enhanced past the glare threshold, and glare widens it again.
    frame = edge(dark=90, light=130)
    unaided = edge_width(simulate(frame, severity))
    aided = edge_width(simulate(enhance(frame, severity), severity))
    assert aided < unaided

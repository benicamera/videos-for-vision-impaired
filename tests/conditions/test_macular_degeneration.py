import numpy as np
import pytest
from synthetic import SEVERITIES, grey, noise, rises

from vision_assist.conditions.registry import CONDITIONS

simulate = CONDITIONS["macular-degeneration"].simulate


def test_detail_in_the_centre_falls_with_severity() -> None:
    details = [simulate(noise(256, 256), s)[120:136, 120:136].std() for s in SEVERITIES]
    assert rises(details[::-1])


def test_affected_area_grows_with_severity() -> None:
    frame = noise(256, 256)
    areas = [int((simulate(frame, s) != frame).any(axis=2).sum()) for s in SEVERITIES]
    assert rises(areas)
    assert areas[-1] > 3 * areas[1]


@pytest.mark.parametrize(("height", "width"), [(64, 160), (160, 64)])
def test_only_the_centre_changes(height: int, width: int) -> None:
    frame = noise(height, width)
    changed = (simulate(frame, 1.0) != frame).any(axis=2)
    y, x = np.ogrid[:height, :width]
    distance = np.hypot(y - (height - 1) / 2, x - (width - 1) / 2)
    assert changed[distance < 16].mean() > 0.9
    assert not changed[distance > 32].any()


def test_centre_of_a_plain_frame_gets_darker_but_not_black() -> None:
    levels = [int(simulate(grey(200), s)[32, 32].max()) for s in SEVERITIES]
    assert rises(levels[::-1])
    assert levels[-1] > 50


def test_colour_in_the_centre_fades_with_severity() -> None:
    red = grey(40)
    red[..., 0] = 200
    saturations = []
    for severity in SEVERITIES:
        centre = simulate(red, severity)[32, 32].astype(float)
        saturations.append(np.ptp(centre) / centre.max())
    assert rises(saturations[::-1])


def test_a_straight_line_beside_the_scotoma_bends_more_with_severity() -> None:
    frame = grey(0, size=512)
    frame[128:131] = 255
    bends = []
    for severity in (0.0, 0.5, 0.75, 1.0):
        line = simulate(frame, severity)[..., 0].argmax(axis=0)
        bends.append(int(np.ptp(line)))
    assert bends[0] == 0
    assert rises(bends)


def test_very_wide_images_work() -> None:
    frame = np.full((8, 40_000, 3), 200, dtype=np.uint8)
    result = simulate(frame, 1.0)
    assert result.shape == frame.shape
    assert result[4, 20_000].max() < 200


@pytest.mark.parametrize("shape", [(1, 1), (1, 5), (5, 1)])
def test_tiny_images_work(shape: tuple[int, int]) -> None:
    height, width = shape
    result = simulate(np.full((height, width, 3), 200, dtype=np.uint8), 1.0)
    assert result.shape == (height, width, 3)
    assert result[height // 2, width // 2].max() < 200

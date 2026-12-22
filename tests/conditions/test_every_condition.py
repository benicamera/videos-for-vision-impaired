from collections.abc import Callable

import numpy as np
import pytest
from synthetic import SEVERITIES, lamp, noise

from vision_assist.conditions.base import EnhanceableCondition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.frames import Frame

Transform = Callable[[Frame, float], Frame]

TRANSFORMS: dict[str, Transform] = {
    f"simulate {name}": condition.simulate for name, condition in CONDITIONS.items()
} | {
    f"enhance {name}": condition.enhance
    for name, condition in CONDITIONS.items()
    if isinstance(condition, EnhanceableCondition)
}

pytestmark = pytest.mark.parametrize("transform", TRANSFORMS.values(), ids=TRANSFORMS.keys())


def test_severity_zero_returns_an_identical_copy(transform: Transform) -> None:
    frame = noise()
    result = transform(frame, 0.0)
    assert np.array_equal(result, frame)
    assert not np.shares_memory(result, frame)


def test_same_input_gives_the_same_output(transform: Transform) -> None:
    assert np.array_equal(transform(noise(), 0.6), transform(noise(), 0.6))


@pytest.mark.parametrize("severity", SEVERITIES)
def test_input_is_not_modified(transform: Transform, severity: float) -> None:
    frame = noise()
    transform(frame, severity)
    assert np.array_equal(frame, noise())


@pytest.mark.parametrize("severity", SEVERITIES)
def test_result_does_not_depend_on_resolution(transform: Transform, severity: float) -> None:
    small = lamp()
    small[:, :64] = 200
    large = small.repeat(4, axis=0).repeat(4, axis=1)
    reduced = transform(large, severity).reshape(256, 4, 256, 4, 3).mean(axis=(1, 3))
    assert np.abs(reduced - transform(small, severity)).mean() < 0.5

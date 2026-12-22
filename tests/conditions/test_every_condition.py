import numpy as np
import pytest
from synthetic import SEVERITIES, lamp, noise

from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS

pytestmark = pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())


def test_severity_zero_returns_an_identical_copy(condition: Condition) -> None:
    frame = noise()
    result = condition.simulate(frame, 0.0)
    assert np.array_equal(result, frame)
    assert not np.shares_memory(result, frame)


def test_same_input_gives_the_same_output(condition: Condition) -> None:
    assert np.array_equal(condition.simulate(noise(), 0.6), condition.simulate(noise(), 0.6))


@pytest.mark.parametrize("severity", SEVERITIES)
def test_input_is_not_modified(condition: Condition, severity: float) -> None:
    frame = noise()
    condition.simulate(frame, severity)
    assert np.array_equal(frame, noise())


@pytest.mark.parametrize("severity", SEVERITIES)
def test_result_does_not_depend_on_resolution(condition: Condition, severity: float) -> None:
    small = lamp()
    small[:, :64] = 200
    large = small.repeat(4, axis=0).repeat(4, axis=1)
    reduced = condition.simulate(large, severity).reshape(256, 4, 256, 4, 3).mean(axis=(1, 3))
    assert np.abs(reduced - condition.simulate(small, severity)).mean() < 0.5

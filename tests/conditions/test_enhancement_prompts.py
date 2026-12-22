import re

import pytest

from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS

# FLUX has no negative prompts: naming what to leave out can bring it in.
NEGATIVE = re.compile(r"\b(no|not|never|none|without|avoid|don't)\b", re.IGNORECASE)


@pytest.mark.parametrize("severity", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())
def test_prompt_is_accepted_by_flux_and_phrased_positively(
    condition: Condition, severity: float
) -> None:
    prompt = condition.enhancement_prompt(severity)
    assert 1 <= len(prompt) <= 4096
    assert not NEGATIVE.search(prompt)


@pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())
def test_prompt_depends_on_severity(condition: Condition) -> None:
    assert len({condition.enhancement_prompt(severity) for severity in (0.0, 0.5, 1.0)}) == 3


def test_every_condition_has_its_own_prompt() -> None:
    prompts = {condition.enhancement_prompt(0.5) for condition in CONDITIONS.values()}
    assert len(prompts) == len(CONDITIONS)

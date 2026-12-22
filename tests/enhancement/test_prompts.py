import re

import pytest

from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.enhancement.prompts import FOCUS_PROMPT

# FLUX has no negative prompts: naming what to leave out can bring it in.
NEGATIVE = re.compile(r"\b(no|not|never|none|without|avoid|don't)\b", re.IGNORECASE)

PROMPTS = {"focus": FOCUS_PROMPT} | {
    f"{name} {look} {severity}": prompt
    for name, condition in CONDITIONS.items()
    for severity in (0.0, 0.5, 1.0)
    for look, prompt in condition.enhancement_prompts(severity).items()
}


@pytest.mark.parametrize("prompt", PROMPTS.values(), ids=PROMPTS.keys())
def test_prompt_is_accepted_by_flux_and_phrased_positively(prompt: str) -> None:
    assert 1 <= len(prompt) <= 4096
    assert not NEGATIVE.search(prompt)


def test_every_condition_look_and_strength_has_its_own_prompt() -> None:
    assert len(set(PROMPTS.values())) == len(PROMPTS)


@pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())
def test_every_condition_has_a_photo_look(condition: Condition) -> None:
    assert "photo" in condition.enhancement_prompts(0.5)


def test_macular_degeneration_also_has_an_outline_look() -> None:
    assert set(CONDITIONS["macular-degeneration"].enhancement_prompts(0.5)) == {"photo", "outline"}

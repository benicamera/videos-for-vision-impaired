import re

import pytest

from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.core.media import read_image
from vision_assist.enhancement.prompts import FOCUS_PROMPT

# FLUX has no negative prompts: naming what to leave out can bring it in.
NEGATIVE = re.compile(r"\b(no|not|never|none|without|avoid|don't)\b", re.IGNORECASE)

PROMPTS = {"focus": FOCUS_PROMPT} | {
    f"{name} {look} {severity}{' focus' if focus else ''}": prompt
    for name, condition in CONDITIONS.items()
    for severity in (0.0, 0.5, 1.0)
    for focus in (False, True)
    for look, prompt in condition.enhancement_prompts(severity, focus=focus).items()
}


@pytest.mark.parametrize("prompt", PROMPTS.values(), ids=PROMPTS.keys())
def test_prompt_is_accepted_by_flux_and_phrased_positively(prompt: str) -> None:
    assert 1 <= len(prompt) <= 4096
    assert not NEGATIVE.search(prompt)


def test_every_condition_look_and_strength_has_its_own_prompt() -> None:
    assert len(set(PROMPTS.values())) == len(PROMPTS)


def test_each_condition_has_its_looks() -> None:
    looks = {name: list(c.enhancement_prompts(0.5)) for name, c in CONDITIONS.items()}
    assert looks == {"cataract": ["photo"], "macular-degeneration": ["outline"]}


@pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())
def test_only_focus_asks_to_remove_something(condition: Condition) -> None:
    plain = condition.enhancement_prompts(0.5)
    focused = condition.enhancement_prompts(0.5, focus=True)
    assert plain.keys() == focused.keys()
    assert not any("Remove" in prompt for prompt in plain.values())
    assert all("Remove clutter" in prompt for prompt in focused.values())


@pytest.mark.parametrize("prompt", PROMPTS.values(), ids=PROMPTS.keys())
def test_only_focus_zooms_and_lets_the_framing_change(prompt: str) -> None:
    focused = "Remove clutter" in prompt
    assert ("Zoom in" in prompt) == focused
    assert ("the framing, the motion" in prompt) != focused


@pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())
def test_prompt_with_styles_numbers_the_images_as_they_are_sent(condition: Condition) -> None:
    style = condition.style
    assert len(style.images) == 3
    for prompt in condition.enhancement_prompts(1, focus=True).values():
        clip, image = style.prompt_for_clip(prompt), style.prompt_for_image(prompt)
        assert "Use video 1 as the base" in clip and "Images 1 to 3 are style" in clip
        assert "Use image 1 as the base" in image and "Images 2 to 4 are style" in image
        for complete in (clip, image):
            assert complete.endswith(prompt)
            assert len(complete) <= 4096
            assert not NEGATIVE.search(complete)


@pytest.mark.parametrize("condition", CONDITIONS.values(), ids=CONDITIONS.keys())
def test_style_images_can_be_read(condition: Condition) -> None:
    for image in condition.style.images:
        assert min(read_image(image).shape[:2]) >= 256

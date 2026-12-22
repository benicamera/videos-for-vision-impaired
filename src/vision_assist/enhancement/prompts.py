"""The parts of FLUX prompts that do not depend on a condition.

FLUX has no negative prompts, so every prompt ends with what stays.
"""

_REMOVE_DISTRACTIONS = (
    "Focus the scene on its main action. "
    "Remove clutter, bystanders, and background objects that are unrelated to the main action, "
    "and fill the space they leave with a plain, calm continuation of the background. "
    "Soften the remaining background so that the main action stands out clearly."
)

FOCUS_PROMPT = (
    f"{_REMOVE_DISTRACTIONS} "
    "Keep the people and objects of the main action exactly as in the source: their faces, "
    "their appearance, their position, and their motion. "
    "Keep the wording of on-screen text, the framing, and the timing exactly as in the source."
)
"""Removes distractions and changes nothing else about the main action."""


def edit_prompt(look: str, *, focus: bool) -> str:
    """Complete `look`, the changes to make. With `focus`, distractions are removed too."""
    if focus:
        return (
            f"{_REMOVE_DISTRACTIONS} {look} "
            "Keep everything else about the main action exactly as in the source: its people, "
            "their faces, its objects, the wording of on-screen text, the framing, the motion, "
            "and the timing."
        )
    return (
        f"{look} "
        "Keep everything else exactly as in the source: the people, their faces, the objects, "
        "the wording of on-screen text, the framing, the motion, and the timing."
    )

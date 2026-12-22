"""The parts of FLUX prompts that do not depend on a condition.

FLUX has no negative prompts, so every prompt ends with what stays.
"""

_REMOVE_DISTRACTIONS = (
    "Focus the scene on its main action. "
    "Remove clutter, bystanders, and background objects that are unrelated to the main action, "
    "and fill the space they leave with a plain, calm continuation of the background. "
    "Soften the remaining background so that the main action stands out clearly."
)

_ZOOM_ON_ACTION = (
    "Zoom in on the main action with a closer framing, so that it fills most of the picture. "
    "Follow it with a smooth, steady camera that keeps all of it in view."
)

FOCUS_PROMPT = (
    f"{_REMOVE_DISTRACTIONS} {_ZOOM_ON_ACTION} "
    "Keep the people and objects of the main action exactly as in the source: their faces, "
    "their appearance, and their motion. "
    "Keep the wording of on-screen text and the timing exactly as in the source."
)
"""Removes distractions and zooms in on the main action, which otherwise stays as it is."""


def edit_prompt(look: str, *, focus: bool) -> str:
    """Complete `look`, the changes to make. With `focus`, also remove distractions and zoom in."""
    if focus:
        return (
            f"{_REMOVE_DISTRACTIONS} {_ZOOM_ON_ACTION} {look} "
            "Keep everything else about the main action exactly as in the source: its people, "
            "their faces, its objects, the wording of on-screen text, the motion, and the timing."
        )
    return (
        f"{look} "
        "Keep everything else exactly as in the source: the people, their faces, the objects, "
        "the wording of on-screen text, the framing, the motion, and the timing."
    )

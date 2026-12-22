"""FLUX prompts that do not depend on a condition."""

FOCUS_PROMPT = (
    "Focus the scene on its main action. "
    "Remove clutter, bystanders, and background objects that are unrelated to the main action, "
    "and fill the space they leave with a plain, calm continuation of the background. "
    "Soften the remaining background so that the main action stands out clearly. "
    "Keep the people and objects of the main action exactly as in the source: their faces, "
    "their appearance, their position, and their motion. "
    "Keep the wording of on-screen text, the framing, and the timing exactly as in the source."
)
"""Removes distractions. Unlike the prompts of a condition, it takes content out of the picture."""

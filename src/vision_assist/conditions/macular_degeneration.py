"""Macular degeneration: damage to the centre of the retina that takes away central vision."""

from collections.abc import Mapping
from math import sqrt

from vision_assist.conditions.base import DISCLAIMER, lerp, strength
from vision_assist.enhancement.prompts import edit_prompt
from vision_assist.frames import Frame
from vision_assist.simulation.filters import (
    desaturate,
    gaussian_blur,
    mix,
    radial_mask,
    to_linear,
    to_srgb,
    warp,
)

_WARP_SEED = 0


class MacularDegeneration:
    name = "macular-degeneration"
    description = (
        "A dim, blurred patch hides the centre. Around it, lines bend and contrast and colour fade."
    )
    disclaimer = DISCLAIMER

    def simulate(self, frame: Frame, severity: float) -> Frame:
        result = frame.copy()
        if severity == 0:
            return result
        # The effect fits in the central square. Working on that alone keeps the pattern the same
        # for every aspect ratio and keeps long images under the size limit of cv2.remap.
        height, width = frame.shape[:2]
        side = min(height, width)
        top, left = (height - side) // 2, (width - side) // 2
        centre = result[top : top + side, left : left + side]
        centre[:] = _simulate_square(centre, severity)
        return result

    def enhancement_prompts(self, severity: float, *, focus: bool = False) -> Mapping[str, str]:
        return {
            "photo": edit_prompt(
                f"Apply a {strength(severity)} visibility enhancement to the whole scene, as a "
                "realistic photograph with natural materials and lighting. "
                "Make the edges of people and objects crisp and high in contrast. "
                "Brighten each main subject and darken the background directly behind it, so that "
                "it stands out clearly. "
                "Calm the fine texture in the background. "
                "Make the colours richer.",
                focus=focus,
            ),
            "outline": edit_prompt(
                f"Apply a {strength(severity)} visibility restyle to the whole scene. "
                "Draw bold outlines around people and objects, and make thin lines thicker. "
                "Render the scene in large, simple shapes, with smooth surfaces in place of fine "
                "texture. "
                "Separate each subject from its background with a clear step between light and "
                "dark. "
                "Make the colours richer.",
                focus=focus,
            ),
        }


def _simulate_square(frame: Frame, severity: float) -> Frame:
    radius = lerp(0.05, 0.30, severity)
    affected = radial_mask(frame.shape, radius=1.2 * radius, softness=0.9 * radius)
    scotoma = radial_mask(frame.shape, radius=radius, softness=radius)
    x = warp(to_linear(frame), affected, amplitude=0.03 * severity, scale=0.12, seed=_WARP_SEED)
    x = mix(x, gaussian_blur(x, sigma=0.04), affected * 0.6 * severity)
    x = mix(x, desaturate(x), affected * 0.6 * severity)
    fill = 0.35 * desaturate(gaussian_blur(x, sigma=0.08))
    x = mix(x, fill, scotoma * sqrt(severity))
    return to_srgb(x)

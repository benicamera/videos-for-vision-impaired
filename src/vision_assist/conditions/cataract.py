"""Cataract: a clouded lens that scatters light."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from vision_assist.conditions.base import DISCLAIMER, STYLES, lerp, strength
from vision_assist.enhancement.prompts import edit_prompt
from vision_assist.enhancement.styles import Style
from vision_assist.frames import Frame
from vision_assist.simulation.filters import (
    adjust_contrast,
    bloom,
    gaussian_blur,
    remove_bloom,
    shadow_crush,
    sharpen,
    tint,
    to_linear,
    to_srgb,
)

_GLARE_THRESHOLD = 0.8
_GLARE_RADIUS = 0.05


@dataclass(frozen=True)
class _Lens:
    """Filter parameters of a clouded lens. `simulate` applies them and `enhance` inverts them."""

    gain: tuple[float, float, float]
    contrast: float
    blur_sigma: float
    glare_strength: float
    gamma: float

    @classmethod
    def at(cls, severity: float) -> Self:
        return cls(
            gain=(1.0, lerp(1.0, 0.82, severity), lerp(1.0, 0.45, severity)),
            contrast=lerp(1.0, 0.55, severity),
            blur_sigma=0.012 * severity,
            glare_strength=0.6 * severity,
            gamma=lerp(1.0, 1.2, severity),
        )


class Cataract:
    name = "cataract"
    description = "A clouded lens adds blur, haze, a yellow tint, glare, and darker shadows."
    disclaimer = DISCLAIMER
    style = Style.from_folder(
        STYLES / "cataract",
        "their crisp edges and high local contrast, their neutral whites, their clear, saturated "
        "colours, and their readable shadows",
    )

    def simulate(self, frame: Frame, severity: float) -> Frame:
        if severity == 0:
            return frame.copy()
        lens = _Lens.at(severity)
        light = tint(to_linear(frame), lens.gain)
        x = adjust_contrast(light, lens.contrast)
        x = gaussian_blur(x, lens.blur_sigma)
        # Glare comes from the light entering the eye. Contrast loss would pull it below threshold.
        x = bloom(x, light, _GLARE_THRESHOLD, _GLARE_RADIUS, lens.glare_strength)
        x = shadow_crush(x, lens.gamma)
        return to_srgb(x)

    def enhance(self, frame: Frame, severity: float) -> Frame:
        """Undo the steps of `simulate` in reverse order, as far as the display range allows."""
        if severity == 0:
            return frame.copy()
        lens = _Lens.at(severity)
        target = to_linear(frame)
        x = shadow_crush(target, 1 / lens.gamma)
        # The glare to remove depends on the enhanced frame, which is not known yet. The original
        # frame stands in for it.
        light = tint(target, lens.gain)
        x = remove_bloom(x, light, _GLARE_THRESHOLD, _GLARE_RADIUS, lens.glare_strength)
        x = sharpen(x, lens.blur_sigma)
        x = adjust_contrast(x, 1 / lens.contrast)
        red, green, blue = lens.gain
        return to_srgb(tint(x, (1 / red, 1 / green, 1 / blue)))

    def enhancement_prompts(self, severity: float, *, focus: bool = False) -> Mapping[str, str]:
        return {
            "photo": edit_prompt(
                f"Apply a {strength(severity)} visibility restyle to the whole scene. "
                "Raise the local contrast and make every edge crisp and well defined. "
                "Render blues and greens clear and saturated, and whites neutral. "
                "Tone down glare and bright highlights so that the detail inside them is visible. "
                "Lift the shadows so that dark areas are easy to read.",
                focus=focus,
            )
        }

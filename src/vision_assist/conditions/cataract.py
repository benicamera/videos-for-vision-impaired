"""Cataract: a clouded lens that scatters light."""

from vision_assist.conditions.base import DISCLAIMER
from vision_assist.frames import Frame
from vision_assist.simulation.filters import (
    adjust_contrast,
    bloom,
    gaussian_blur,
    shadow_crush,
    tint,
    to_linear,
    to_srgb,
)


class Cataract:
    name = "cataract"
    description = "A clouded lens adds blur, haze, a yellow tint, glare, and darker shadows."
    disclaimer = DISCLAIMER

    def simulate(self, frame: Frame, severity: float) -> Frame:
        if severity == 0:
            return frame.copy()
        light = tint(
            to_linear(frame), gain=(1.0, _at(severity, 1.0, 0.82), _at(severity, 1.0, 0.45))
        )
        x = adjust_contrast(light, factor=_at(severity, 1.0, 0.55))
        x = gaussian_blur(x, sigma=0.012 * severity)
        # Glare comes from the light entering the eye. Contrast loss would pull it below threshold.
        x = bloom(x, source=light, threshold=0.8, radius=0.05, strength=0.6 * severity)
        x = shadow_crush(x, gamma=_at(severity, 1.0, 1.2))
        return to_srgb(x)


def _at(severity: float, none: float, full: float) -> float:
    """Interpolate a parameter between its values at severity 0 and 1."""
    return none + (full - none) * severity

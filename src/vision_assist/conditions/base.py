"""The interfaces that conditions implement, and what conditions share."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from vision_assist.enhancement.styles import Style
from vision_assist.frames import Frame

DISCLAIMER = (
    "Simulations are approximations for awareness and design purposes. "
    "Real experience varies widely between individuals and is not captured by a single slider. "
    "This tool is not a medical device and must not be used for diagnosis."
)

STYLES = Path(__file__).parent / "styles"


class Condition(Protocol):
    name: str
    description: str
    disclaimer: str
    style: Style
    """What every FLUX edit for this condition gets as style references."""

    def simulate(self, frame: Frame, severity: float) -> Frame:
        """Return a new frame as seen at `severity`, from 0 (unchanged) to 1 (strongest)."""
        ...

    def enhancement_prompts(self, severity: float, *, focus: bool = False) -> Mapping[str, str]:
        """Return the FLUX edit prompts that offset this condition, by the name of their look.
        The first look is the default.

        With `focus`, they also remove distractions and zoom in on the main action.
        """
        ...


@runtime_checkable
class EnhanceableCondition(Condition, Protocol):
    def enhance(self, frame: Frame, severity: float) -> Frame:
        """Return a new frame that offsets what `simulate` does at the same `severity`."""
        ...


def lerp(none: float, full: float, severity: float) -> float:
    """Interpolate a parameter between its values at severity 0 and 1."""
    return none + (full - none) * severity


def strength(severity: float) -> str:
    """Return the word that tells FLUX how far to go at `severity`."""
    return ("subtle", "moderate", "strong")[min(int(severity * 3), 2)]

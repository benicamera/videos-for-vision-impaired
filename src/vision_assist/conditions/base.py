"""The interfaces that conditions implement, and what conditions share."""

from typing import Protocol, runtime_checkable

from vision_assist.frames import Frame

DISCLAIMER = (
    "Simulations are approximations for awareness and design purposes. "
    "Real experience varies widely between individuals and is not captured by a single slider. "
    "This tool is not a medical device and must not be used for diagnosis."
)


class Condition(Protocol):
    name: str
    description: str
    disclaimer: str

    def simulate(self, frame: Frame, severity: float) -> Frame:
        """Return a new frame as seen at `severity`, from 0 (unchanged) to 1 (strongest)."""
        ...


@runtime_checkable
class EnhanceableCondition(Condition, Protocol):
    def enhance(self, frame: Frame, severity: float) -> Frame:
        """Return a new frame that offsets what `simulate` does at the same `severity`."""
        ...


def lerp(none: float, full: float, severity: float) -> float:
    """Interpolate a parameter between its values at severity 0 and 1."""
    return none + (full - none) * severity

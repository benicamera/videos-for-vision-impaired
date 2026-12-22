"""The interface that every condition implements."""

from typing import Protocol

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

    def enhance(self, frame: Frame, severity: float) -> Frame:
        """Return a new frame that offsets what `simulate` does at the same `severity`."""
        ...

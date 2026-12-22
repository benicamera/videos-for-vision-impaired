"""The JSON report written beside every output."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from vision_assist.core.media import write_atomic


class RunReport(BaseModel):
    """Everything needed to reproduce a run."""

    input: Path
    output: Path
    condition: str
    severity: float
    tool_version: str
    disclaimer: str


class EnhancementReport(RunReport):
    """A run report that also names what produced the enhancement."""

    backend: Literal["classic"] = "classic"


class FluxReport(RunReport):
    """A run report of a FLUX edit. FLUX has no seed here, so a rerun gives another result."""

    backend: Literal["bfl"] = "bfl"
    look: str
    focus: bool
    style_images: list[str]
    prompt: str


def write_report(report: RunReport) -> None:
    """Write `report` to `<output>.report.json`."""
    path = report.output.with_name(f"{report.output.name}.report.json")
    write_atomic(path, f"{report.model_dump_json(indent=2)}\n".encode())

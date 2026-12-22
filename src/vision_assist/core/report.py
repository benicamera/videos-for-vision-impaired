"""The JSON report written beside every output."""

from pathlib import Path

from pydantic import BaseModel

from vision_assist.core.media import write_atomic


class SimulationReport(BaseModel):
    """Everything needed to reproduce a simulation."""

    input: Path
    output: Path
    condition: str
    severity: float
    tool_version: str
    disclaimer: str


def write_report(report: SimulationReport) -> None:
    """Write `report` to `<output>.report.json`."""
    path = report.output.with_name(f"{report.output.name}.report.json")
    write_atomic(path, f"{report.model_dump_json(indent=2)}\n".encode())

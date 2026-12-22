"""The `vfvi` command line."""

import sys
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.core.errors import UserError, VisionAssistError
from vision_assist.core.media import IMAGE_SUFFIXES, read_image, write_image
from vision_assist.core.pipeline import map_frames
from vision_assist.core.report import SimulationReport, write_report
from vision_assist.core.video import VIDEO_SUFFIXES, probe_video, read_frames, write_video

_SUFFIXES = ", ".join(IMAGE_SUFFIXES + VIDEO_SUFFIXES)

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Simulate how a visual impairment changes what a viewer sees.",
)


@app.command()
def simulate(
    input_path: Annotated[
        Path, typer.Argument(metavar="INPUT", help=f"Image or video ({_SUFFIXES}).")
    ],
    condition_name: Annotated[
        str, typer.Option("--condition", "-c", help=f"One of: {', '.join(CONDITIONS)}.")
    ],
    severity: Annotated[
        float, typer.Option("--severity", "-s", help="From 0 (unchanged) to 1 (strongest).")
    ] = 0.5,
    output_path: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Defaults to <input>_sim.<ext>."),
    ] = None,
) -> None:
    """Apply a condition's filters to an image or a video. Deterministic, no network."""
    try:
        condition = _parse_condition(condition_name)
        _check_severity(severity)
        output = _resolve_output(input_path, output_path)
        if output.suffix.lower() in VIDEO_SUFFIXES:
            _simulate_video(condition, severity, input_path, output)
        else:
            write_image(output, condition.simulate(read_image(input_path), severity))
        write_report(
            SimulationReport(
                input=input_path,
                output=output,
                condition=condition.name,
                severity=severity,
                tool_version=version("vision-assist"),
                disclaimer=condition.disclaimer,
            )
        )
    except VisionAssistError as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(error.exit_code) from error
    typer.echo(output)


@app.command()
def conditions() -> None:
    """List the conditions that can be simulated."""
    for condition in CONDITIONS.values():
        typer.echo(f"{condition.name}: {condition.description}\n  {condition.disclaimer}")


def _simulate_video(condition: Condition, severity: float, source: Path, output: Path) -> None:
    video = probe_video(source)
    with (
        closing(read_frames(video)) as frames,
        typer.progressbar(frames, length=video.frame_count, file=sys.stderr) as progress,
    ):
        simulated = map_frames(lambda frame: condition.simulate(frame, severity), progress)
        write_video(output, simulated, video)


def _parse_condition(name: str) -> Condition:
    if name not in CONDITIONS:
        raise UserError(f"unknown condition '{name}' (choose from: {', '.join(CONDITIONS)})")
    return CONDITIONS[name]


def _check_severity(severity: float) -> None:
    if not 0 <= severity <= 1:
        raise UserError(f"severity must be between 0 and 1, got {severity}")


def _resolve_output(input_path: Path, output_path: Path | None) -> Path:
    if not input_path.is_file():
        raise UserError(f"input file not found: {input_path}")
    output = output_path or input_path.with_stem(f"{input_path.stem}_sim")
    for path in (input_path, output):
        if path.suffix.lower() not in IMAGE_SUFFIXES + VIDEO_SUFFIXES:
            raise UserError(f"unsupported file type: {path} (supported: {_SUFFIXES})")
    if (input_path.suffix.lower() in VIDEO_SUFFIXES) != (output.suffix.lower() in VIDEO_SUFFIXES):
        raise UserError(f"input and output must both be images or both be videos: {output}")
    if not output.parent.is_dir():
        raise UserError(f"output directory not found: {output.parent}")
    if output.exists() and output.samefile(input_path):
        raise UserError(f"output would overwrite the input: {output}")
    return output

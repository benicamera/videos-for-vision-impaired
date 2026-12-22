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
from vision_assist.core.media import (
    IMAGE_SUFFIXES,
    VIDEO_SUFFIXES,
    probe_video,
    read_frames,
    read_image,
    write_image,
    write_video,
)
from vision_assist.core.report import SimulationReport, write_report

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Simulate how a visual impairment changes what a viewer sees.",
)


@app.command()
def simulate(
    input_path: Annotated[
        Path,
        typer.Argument(metavar="INPUT", help="PNG or JPEG image, or MP4, MOV, or MKV video."),
    ],
    condition_name: Annotated[
        str, typer.Option("--condition", "-c", help=f"One of: {', '.join(CONDITIONS)}.")
    ],
    severity: Annotated[
        float, typer.Option("--severity", "-s", help="From 0 (unchanged) to 1 (strongest).")
    ] = 0.5,
    output_path: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Image path for an image, video path for a video. Defaults to <input>_sim.<ext>.",
        ),
    ] = None,
) -> None:
    """Apply a condition's filters to an image or a video. Deterministic, no network."""
    try:
        condition = _parse_condition(condition_name)
        _check_severity(severity)
        output = _resolve_output(input_path, output_path)
        if _is_video(input_path):
            _simulate_video(input_path, output, condition, severity)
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


def _simulate_video(input_path: Path, output: Path, condition: Condition, severity: float) -> None:
    info = probe_video(input_path)
    with (
        closing(read_frames(input_path, info)) as source,
        typer.progressbar(
            source, length=info.frame_count, file=sys.stderr, hidden=not sys.stderr.isatty()
        ) as frames,
    ):
        simulated = (condition.simulate(frame, severity) for frame in frames)
        write_video(output, simulated, info.fps, audio_from=input_path)


def _is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_SUFFIXES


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
            supported = ", ".join(IMAGE_SUFFIXES + VIDEO_SUFFIXES)
            raise UserError(f"unsupported file type: {path} (choose from: {supported})")
    if _is_video(input_path) != _is_video(output):
        raise UserError(f"input and output must both be images or both be videos: {output}")
    if not output.parent.is_dir():
        raise UserError(f"output directory not found: {output.parent}")
    if output.exists() and output.samefile(input_path):
        raise UserError(f"output would overwrite the input: {output}")
    return output

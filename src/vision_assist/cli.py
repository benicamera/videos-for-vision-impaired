"""The `vfvi` command line."""

import sys
from collections.abc import Callable
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any

import typer

from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.core.errors import UserError, VisionAssistError
from vision_assist.core.media import IMAGE_SUFFIXES, read_image, write_image
from vision_assist.core.report import EnhancementReport, RunReport, write_report
from vision_assist.core.video import (
    VIDEO_SUFFIXES,
    map_frames,
    probe_video,
    read_frames,
    write_video,
)
from vision_assist.frames import Frame

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Simulate how a visual impairment changes what a viewer sees, or offset it.",
)


def _output_option(suffix: str) -> Any:
    return typer.Option("--output", "-o", help=f"Output path. Defaults to <input>{suffix}.<ext>.")


InputPath = Annotated[
    Path, typer.Argument(metavar="INPUT", help="PNG or JPEG image, or MP4, MOV or MKV video.")
]
ConditionName = Annotated[
    str, typer.Option("--condition", "-c", help=f"One of: {', '.join(CONDITIONS)}.")
]
Severity = Annotated[
    float, typer.Option("--severity", "-s", help="From 0 (unchanged) to 1 (strongest).")
]


@app.command()
def simulate(
    input_path: InputPath,
    condition_name: ConditionName,
    severity: Severity = 0.5,
    output_path: Annotated[Path | None, _output_option("_sim")] = None,
) -> None:
    """Apply a condition's filters to an image or video. Deterministic, no network."""
    _run(
        lambda condition: condition.simulate,
        RunReport,
        input_path,
        condition_name,
        severity,
        output_path,
        default_suffix="_sim",
    )


@app.command()
def enhance(
    input_path: InputPath,
    condition_name: ConditionName,
    severity: Severity = 0.5,
    output_path: Annotated[Path | None, _output_option("_enh")] = None,
) -> None:
    """Apply a condition's inverse filters to an image or video. Deterministic, no network."""
    _run(
        lambda condition: condition.enhance,
        EnhancementReport,
        input_path,
        condition_name,
        severity,
        output_path,
        default_suffix="_enh",
    )


@app.command()
def conditions() -> None:
    """List the conditions that `simulate` and `enhance` accept."""
    for condition in CONDITIONS.values():
        typer.echo(f"{condition.name}: {condition.description}\n  {condition.disclaimer}")


def _run(
    transform_of: Callable[[Condition], Callable[[Frame, float], Frame]],
    report_type: type[RunReport],
    input_path: Path,
    condition_name: str,
    severity: float,
    output_path: Path | None,
    default_suffix: str,
) -> None:
    try:
        condition = _parse_condition(condition_name)
        _check_severity(severity)
        output = _resolve_output(input_path, output_path, default_suffix)
        transform = transform_of(condition)
        if _is_video(input_path):
            _transform_video(input_path, output, lambda frame: transform(frame, severity))
        else:
            write_image(output, transform(read_image(input_path), severity))
        write_report(
            report_type(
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


def _transform_video(input_path: Path, output: Path, transform: Callable[[Frame], Frame]) -> None:
    info = probe_video(input_path)
    with (
        closing(read_frames(input_path, info)) as frames,
        closing(map_frames(transform, frames)) as transformed,
        typer.progressbar(transformed, length=info.frame_count, file=sys.stderr) as progress,
    ):
        write_video(output, progress, info, audio=input_path)


def _is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_SUFFIXES


def _parse_condition(name: str) -> Condition:
    if name not in CONDITIONS:
        raise UserError(f"unknown condition '{name}' (choose from: {', '.join(CONDITIONS)})")
    return CONDITIONS[name]


def _check_severity(severity: float) -> None:
    if not 0 <= severity <= 1:
        raise UserError(f"severity must be between 0 and 1, got {severity}")


def _resolve_output(input_path: Path, output_path: Path | None, default_suffix: str) -> Path:
    if not input_path.is_file():
        raise UserError(f"input file not found: {input_path}")
    output = output_path or input_path.with_stem(f"{input_path.stem}{default_suffix}")
    for path in (input_path, output):
        if path.suffix.lower() not in IMAGE_SUFFIXES + VIDEO_SUFFIXES:
            raise UserError(
                f"unsupported file type: {path} "
                f"(choose from: {', '.join(IMAGE_SUFFIXES + VIDEO_SUFFIXES)})"
            )
    if _is_video(input_path) != _is_video(output):
        raise UserError(f"input and output must both be images or both be videos: {output}")
    if not output.parent.is_dir():
        raise UserError(f"output directory not found: {output.parent}")
    if output.exists() and output.samefile(input_path):
        raise UserError(f"output would overwrite the input: {output}")
    return output

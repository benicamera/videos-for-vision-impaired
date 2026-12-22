"""The `vfvi` command line."""

import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing, contextmanager
from enum import StrEnum
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any

import typer

from vision_assist.conditions.base import Condition, EnhanceableCondition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.core.errors import UserError, VisionAssistError
from vision_assist.core.media import IMAGE_SUFFIXES, read_image, write_image
from vision_assist.core.pipeline import map_frames
from vision_assist.core.report import EnhancementReport, FluxReport, RunReport, write_report
from vision_assist.core.video import VIDEO_SUFFIXES, probe_video, read_frames, write_video
from vision_assist.enhancement.flux_bfl import FluxBackend
from vision_assist.enhancement.flux_run import (
    check_clip,
    check_writable,
    describe_cost,
    edit_clip,
    edit_image,
)
from vision_assist.frames import Frame

_SUFFIXES = ", ".join(IMAGE_SUFFIXES + VIDEO_SUFFIXES)
_ENHANCEABLE = [name for name, c in CONDITIONS.items() if isinstance(c, EnhanceableCondition)]

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Simulate how a visual impairment changes what a viewer sees, or offset it.",
)


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(f"vfvi {version('vision-assist')}")
        raise typer.Exit


@app.callback()
def _main(
    show_version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Print the version and exit."
        ),
    ] = False,
) -> None:
    pass


def _condition_option(names: Iterable[str]) -> Any:
    return typer.Option("--condition", "-c", help=f"One of: {', '.join(names)}.")


def _output_option(suffix: str) -> Any:
    return typer.Option("--output", "-o", help=f"Output path. Defaults to <input>{suffix}.<ext>.")


InputPath = Annotated[Path, typer.Argument(metavar="INPUT", help=f"Image or video ({_SUFFIXES}).")]
Severity = Annotated[
    float, typer.Option("--severity", "-s", help="From 0 (unchanged) to 1 (strongest).")
]


@app.command()
def simulate(
    input_path: InputPath,
    condition_name: Annotated[str, _condition_option(CONDITIONS)],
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


class Backend(StrEnum):
    classic = "classic"
    bfl = "bfl"


@app.command()
def enhance(
    input_path: InputPath,
    condition_name: Annotated[str, _condition_option(CONDITIONS)],
    severity: Severity = 0.5,
    output_path: Annotated[Path | None, _output_option("_enh")] = None,
    backend: Annotated[
        Backend, typer.Option(help="classic: free filters. bfl: FLUX, which costs money.")
    ] = Backend.classic,
    look: Annotated[
        str | None,
        typer.Option(help="bfl only: the prompt to use. Defaults to the condition's first look."),
    ] = None,
    focus: Annotated[
        bool, typer.Option("--focus", help="bfl only: also remove distractions and zoom in.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="bfl only: show what would be paid for, then stop.")
    ] = False,
    max_seconds: Annotated[
        float, typer.Option(min=0, help="bfl only: refuse a longer video.")
    ] = 60,
    rate: Annotated[
        float | None,
        typer.Option(min=0, help="For --dry-run: credits per image, or per second of video."),
    ] = None,
) -> None:
    """Offset a condition in an image or video, with free filters or with FLUX (paid)."""
    if backend is Backend.classic:
        with _exit_on_error():
            if focus or dry_run or look is not None:
                raise UserError("--look, --focus, and --dry-run need --backend bfl")
        _run(
            _enhancement_of,
            EnhancementReport,
            input_path,
            condition_name,
            severity,
            output_path,
            default_suffix="_enh",
        )
        return
    with _exit_on_error():
        condition = _parse_condition(condition_name)
        _check_severity(severity)
        output = _resolve_output(input_path, output_path, "_enh")
        prompts = condition.enhancement_prompts(severity, focus=focus)
        look = next(iter(prompts)) if look is None else look
        if look not in prompts:
            raise UserError(
                f"{condition.name} has no look '{look}' (choose from: {', '.join(prompts)})"
            )
        clip, seconds = (
            check_clip(input_path, max_seconds) if _is_video(input_path) else (None, None)
        )
        if dry_run:
            typer.echo(describe_cost(seconds, rate))
            return
        check_writable(output)
        style = condition.style
        with FluxBackend() as flux:
            typer.echo("Sending to FLUX. This costs money and can take minutes.", err=True)
            if clip and seconds is not None:
                prompt = style.prompt_for_clip(prompts[look])
                edit_clip(flux, clip, seconds, prompt, style, output)
            else:
                prompt = style.prompt_for_image(prompts[look])
                edit_image(flux, input_path, prompt, style, output)
        write_report(
            FluxReport(
                **_report_fields(input_path, output, condition, severity),
                look=look,
                focus=focus,
                style_images=[image.name for image in style.images],
                prompt=prompt,
            )
        )
        typer.echo(output)


@app.command()
def conditions() -> None:
    """List the conditions. The classic backend of `enhance` accepts only some of them."""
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
    with _exit_on_error():
        condition = _parse_condition(condition_name)
        _check_severity(severity)
        output = _resolve_output(input_path, output_path, default_suffix)
        transform = transform_of(condition)
        if _is_video(input_path):
            _transform_video(input_path, output, lambda frame: transform(frame, severity))
        else:
            write_image(output, transform(read_image(input_path), severity))
        write_report(report_type(**_report_fields(input_path, output, condition, severity)))
        typer.echo(output)


@contextmanager
def _exit_on_error() -> Iterator[None]:
    try:
        yield
    except VisionAssistError as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(error.exit_code) from error


def _report_fields(
    input_path: Path, output: Path, condition: Condition, severity: float
) -> dict[str, Any]:
    return {
        "input": input_path,
        "output": output,
        "condition": condition.name,
        "severity": severity,
        "tool_version": version("vision-assist"),
        "disclaimer": condition.disclaimer,
    }


def _enhancement_of(condition: Condition) -> Callable[[Frame, float], Frame]:
    if not isinstance(condition, EnhanceableCondition):
        supported = ", ".join(_ENHANCEABLE)
        raise UserError(
            f"the classic backend does not support {condition.name} yet "
            f"(use --backend bfl, or choose from: {supported})"
        )
    return condition.enhance


def _transform_video(source: Path, output: Path, transform: Callable[[Frame], Frame]) -> None:
    video = probe_video(source)
    with (
        closing(read_frames(video)) as frames,
        typer.progressbar(frames, length=video.frame_count, file=sys.stderr) as progress,
    ):
        write_video(output, map_frames(transform, progress), video)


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
            raise UserError(f"unsupported file type: {path} (supported: {_SUFFIXES})")
    if _is_video(input_path) != _is_video(output):
        raise UserError(f"input and output must both be images or both be videos: {output}")
    if not output.parent.is_dir():
        raise UserError(f"output directory not found: {output.parent}")
    if output.exists() and output.samefile(input_path):
        raise UserError(f"output would overwrite the input: {output}")
    return output

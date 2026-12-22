"""What `vfvi enhance --backend bfl` does around the FLUX client: limits, estimate, and files."""

import os
import tempfile
from collections.abc import Iterator
from contextlib import closing
from itertools import chain
from math import ceil, log
from pathlib import Path

import cv2
import numpy as np

from vision_assist.core.errors import MediaError, UserError
from vision_assist.core.media import read_image, write_image
from vision_assist.core.video import VideoInfo, probe_video, read_frames, write_video
from vision_assist.enhancement.flux_bfl import FluxBackend
from vision_assist.enhancement.styles import Style
from vision_assist.frames import Frame

PRICING_URL = "https://docs.bfl.ai/quick_start/pricing"
_MIN_CLIP_SECONDS = 5
_MAX_CLIP_SECONDS = 15
_ASPECT_RATIOS = ("21:9", "2:1", "16:9", "4:3", "1:1", "3:4", "9:16", "9:21")
# The output has about 720p, so sending more only slows the upload.
_MAX_PIXELS = 1280 * 720


def check_clip(clip: Path, max_seconds: float) -> tuple[VideoInfo, float]:
    """Return `clip` and its length in seconds, or raise if it is over a limit."""
    video = probe_video(clip)
    if video.frame_count is None:
        raise UserError(f"unknown length, so the cost is unknown too: {clip}")
    seconds = round(float(video.frame_count / video.fps), 1)
    if (billed := _billed_seconds(seconds)) > max_seconds:
        raise UserError(
            f"{clip} is {seconds} s long, billed as {billed} s, over --max-seconds {max_seconds:g}"
        )
    if seconds > _MAX_CLIP_SECONDS:
        raise UserError(f"{clip} is {seconds} s long, FLUX takes at most {_MAX_CLIP_SECONDS} s")
    return video, seconds


def describe_cost(seconds: float | None, rate: float | None) -> str:
    """Return the text of a dry run. `seconds` is None for an image."""
    units = 1 if seconds is None else _billed_seconds(seconds)
    size = (
        "1 image" if seconds is None else f"1 segment, {seconds:g} s of video billed as {units} s"
    )
    if rate is None:
        return f"{size}, cost unknown (pass --rate, see {PRICING_URL})"
    return f"{size}, about {rate * units:g} credits"


def check_writable(output: Path) -> None:
    """Raise if `output` cannot be written, before anything is paid for."""
    if output.is_dir() or not os.access(output.parent, os.W_OK):
        raise MediaError(f"cannot write {output}")


def edit_image(flux: FluxBackend, source: Path, prompt: str, style: Style, output: Path) -> None:
    write_image(output, flux.enhance_image(read_image(source), prompt, style.images))


def edit_clip(
    flux: FluxBackend, source: VideoInfo, seconds: float, prompt: str, style: Style, output: Path
) -> None:
    """Edit a clip in any supported format. The audio stays here and is added back at the end.

    FLUX takes whole seconds and at least 5, so the last frame is held to fill them. The result is
    cut back to `seconds`.
    """
    billed = _billed_seconds(seconds)
    with tempfile.TemporaryDirectory(prefix="vfvi-") as folder:
        upload = Path(folder) / "upload.mp4"
        with closing(read_frames(source)) as frames:
            first = next(frames)
            filled = _hold_last(chain([first], frames), round(billed * source.fps))
            write_video(upload, _fit_720p(filled), source, audio=False)
        edited = probe_video(
            flux.enhance_clip(
                upload,
                prompt,
                style.images,
                seconds=billed,
                aspect_ratio=_nearest_aspect_ratio(first),
                out=Path(folder) / "edited.mp4",
            )
        )
        assert source.frame_count is not None  # check_clip refuses the others
        count = max(1, round(source.frame_count / source.fps * edited.fps))
        with closing(read_frames(edited)) as frames:
            write_video(output, _hold_last(frames, count), edited._replace(path=source.path))


def _billed_seconds(seconds: float) -> int:
    return max(_MIN_CLIP_SECONDS, ceil(seconds))


def _nearest_aspect_ratio(frame: Frame) -> str:
    height, width = frame.shape[:2]

    def distance(ratio: str) -> float:
        across, down = map(int, ratio.split(":"))
        return abs(log(width / height * down / across))

    return min(_ASPECT_RATIOS, key=distance)


def _hold_last(frames: Iterator[Frame], count: int) -> Iterator[Frame]:
    """Yield exactly `count` frames: cut the rest, or repeat the last one."""
    frame = next(frames)
    for _ in range(count):
        yield frame
        frame = next(frames, frame)


def _fit_720p(frames: Iterator[Frame]) -> Iterator[Frame]:
    for frame in frames:
        height, width = frame.shape[:2]
        scale = (_MAX_PIXELS / (width * height)) ** 0.5
        if scale < 1:
            size = (int(width * scale / 2) * 2, int(height * scale / 2) * 2)
            frame = np.asarray(cv2.resize(frame, size, interpolation=cv2.INTER_AREA), np.uint8)
        yield frame

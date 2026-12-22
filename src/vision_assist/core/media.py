"""Image and video reading and writing, and atomic file writing."""

import json
import os
import re
import subprocess
import tempfile
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain
from pathlib import Path
from typing import IO

import cv2
import numpy as np

from vision_assist.core.errors import MediaError, UserError
from vision_assist.frames import Frame

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg")

_MUXERS = {".mp4": "mp4", ".mov": "mov", ".mkv": "matroska"}
VIDEO_SUFFIXES = tuple(_MUXERS)


@dataclass(frozen=True)
class VideoInfo:
    """What decoding a video, and showing its progress, needs to know."""

    fps: Fraction
    frame_count: int | None
    """An estimate. `None` if the file does not state its duration."""
    min_frames: int
    """Fewer frames than this mean that the file is cut off. Not positive if unknown."""
    assume_bt709: bool
    """Whether an untagged source is large enough that its colours are most likely BT.709."""


def read_image(path: Path) -> Frame:
    """Decode an image to 8-bit RGB. EXIF orientation is applied and alpha is dropped."""
    try:
        data = np.frombuffer(path.read_bytes(), dtype=np.uint8)
        decoded = cv2.imdecode(data, cv2.IMREAD_COLOR_RGB)
    except OSError as error:
        raise MediaError(f"cannot read {path}: {error.strerror}") from error
    except cv2.error as error:
        raise MediaError(f"cannot decode {path}") from error
    if decoded is None:
        raise MediaError(f"cannot decode {path}")
    return np.asarray(decoded, dtype=np.uint8)


def write_image(path: Path, frame: Frame) -> None:
    """Encode `frame` in the format that the suffix of `path` names."""
    try:
        encoded, data = cv2.imencode(path.suffix.lower(), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    except cv2.error as error:
        raise MediaError(f"cannot encode {path}") from error
    if not encoded:
        raise MediaError(f"cannot encode {path}")
    write_atomic(path, data.tobytes())


def probe_video(path: Path) -> VideoInfo:
    """Read the properties of the first video stream. Cover art does not count as one."""
    failure = f"cannot decode {path}"
    entries = "stream=avg_frame_rate,r_frame_rate,duration,width,height,color_space:format=duration"
    options = ["-select_streams", "V:0", "-show_entries", entries, "-of", "json"]
    with _run(["ffprobe", *options, f"file:{path}"], failure) as (_, stdout):
        output = stdout.read()
    probed = json.loads(output)
    if not probed["streams"]:
        raise MediaError(f"{failure}: no video stream")
    stream = probed["streams"][0]
    for key in ("avg_frame_rate", "r_frame_rate"):
        numerator, denominator = map(int, stream[key].split("/"))
        if numerator > 0 and denominator > 0:
            fps = Fraction(numerator, denominator)
            break
    else:
        raise MediaError(f"{failure}: unknown frame rate")
    duration = stream.get("duration") or probed["format"].get("duration")
    untagged = stream.get("color_space", "unknown") == "unknown"
    return VideoInfo(
        fps=fps,
        frame_count=round(float(duration) * fps) if duration else None,
        # Stated durations are not exact, so a second may be missing.
        min_frames=int((float(stream.get("duration", 0)) - 1) * fps),
        assume_bt709=untagged and (stream["width"] >= 1280 or stream["height"] >= 720),
    )


def read_frames(path: Path, info: VideoInfo) -> Generator[Frame, None, None]:
    """Decode a video one frame at a time, upright, with square pixels and even sides.

    Frames come at a constant `info.fps` from time 0, so they stay in step with the audio. Close
    the generator to stop early.
    """
    failure = f"cannot decode {path}"
    # swscale reads untagged video of any size as BT.601.
    matrix = "bt709" if info.assume_bt709 else "auto"
    filters = (
        f"fps={info.fps},"
        f"scale=w=round(iw*sar/2)*2:h=round(ih/2)*2:in_color_matrix={matrix},"
        "format=rgb24"
    )
    source = ["-i", f"file:{path}", "-map", "0:V:0", "-vf", filters]
    count = 0
    with _run(["ffmpeg", *source, "-f", "image2pipe", "-c:v", "ppm", "-"], failure) as (_, stdout):
        while (frame := _read_ppm(stdout)) is not None:
            count += 1
            yield frame
    if count == 0:
        raise MediaError(f"{failure}: no frames")
    if count < info.min_frames:
        raise MediaError(f"{failure}: it ends early, after {float(count / info.fps):.1f} s")


def write_video(path: Path, frames: Iterator[Frame], fps: Fraction, audio_from: Path) -> None:
    """Encode at least one frame as H.264, with every audio track of `audio_from`.

    The suffix of `path` names the container. Frames must share one size with even sides.
    """
    first = next(frames)
    height, width = first.shape[:2]
    same_container = path.suffix.lower() == audio_from.suffix.lower()
    with _atomic(path) as temp:
        command = [
            *("ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24"),
            *("-video_size", f"{width}x{height}", "-framerate", str(fps), "-i", "-"),
            *("-i", f"file:{audio_from}", "-map", "0:v", "-map", "1:a?"),
            *("-map_metadata", "-1", "-map_chapters", "-1"),
            *("-vf", "scale=out_color_matrix=bt709:out_range=limited,format=yuv420p"),
            *("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"),
            *("-color_range", "limited", "-c:v", "libx264", "-crf", "18"),
            *("-c:a", "copy" if same_container else "aac"),
            # Matroska files get a random ID without this.
            *("-fflags", "+bitexact"),
            *("-f", _MUXERS[path.suffix.lower()], f"file:{temp}"),
        ]
        with _run(command, f"cannot write {path}") as (stdin, _):
            for frame in chain([first], frames):
                try:
                    stdin.write(frame.tobytes())
                except BrokenPipeError:
                    break  # ffmpeg stopped. Its exit code and message say why.


def _read_ppm(stream: IO[bytes]) -> Frame | None:
    """Read the next binary PPM image, or return `None` if no complete one is left."""
    _, size, depth = (stream.readline() for _ in range(3))
    if depth != b"255\n":
        return None
    width, height = map(int, size.split())
    data = stream.read(width * height * 3)
    if len(data) < width * height * 3:
        return None
    return np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)


@contextmanager
def _run(command: list[str], failure: str) -> Iterator[tuple[IO[bytes], IO[bytes]]]:
    """Run ffmpeg or ffprobe for as long as the block, and yield its stdin and stdout.

    Leaving the block waits for the program to finish. An exception in the block kills it. A
    nonzero exit code is a `MediaError` that starts with `failure`.
    """
    tool, *args = command
    # A pipe for stderr could fill up and block the program while nothing reads it.
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(
                [tool, "-v", "error", *args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
            )
        except FileNotFoundError as error:
            raise UserError(f"{tool} not found: video needs ffmpeg, so install it first") from error
        try:
            assert process.stdin and process.stdout
            yield process.stdin, process.stdout
            process.communicate()
        except BaseException:
            process.kill()
            process.communicate()
            raise
        if process.returncode:
            log.seek(0)
            reason = re.sub(r"^\[.*?\] ", "", log.readline().decode(errors="replace")).strip()
            raise MediaError(f"{failure}: {reason}" if reason else failure)


def write_atomic(path: Path, data: bytes) -> None:
    """Write `data` to `path` so that the file is either complete or untouched."""
    with _atomic(path) as temp:
        temp.write_bytes(data)


@contextmanager
def _atomic(path: Path) -> Iterator[Path]:
    """Yield a temporary path that replaces `path` if the block succeeds and is deleted if not."""
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        try:
            yield temp
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    except OSError as error:
        raise MediaError(f"cannot write {path}: {error.strerror}") from error

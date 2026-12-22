"""Streaming video decode and encode through `ffmpeg` subprocesses."""

import json
import subprocess
import tempfile
from collections.abc import Generator, Iterable
from fractions import Fraction
from itertools import chain
from pathlib import Path
from typing import IO, NamedTuple

import numpy as np

from vision_assist.core.errors import MediaError, UserError
from vision_assist.core.media import atomic_path
from vision_assist.frames import Frame

_MUXERS = {".mp4": "mp4", ".mov": "mov", ".mkv": "matroska"}
VIDEO_SUFFIXES = tuple(_MUXERS)

# The default flags round toward darker colours.
_SCALE_FLAGS = "flags=bicubic+accurate_rnd+full_chroma_int"

_HDR_TRANSFERS = ("smpte2084", "arib-std-b67")


class VideoInfo(NamedTuple):
    path: Path
    fps: Fraction
    frame_count: int | None
    """An estimate for progress display."""
    min_frames: int
    """Fewer frames than this mean that the file is cut off. Not positive if unknown."""
    color_matrix: str


def probe_video(path: Path) -> VideoInfo:
    """Read what decoding needs to know about the first video stream of `path`."""
    command = ["ffprobe", "-v", "error", "-select_streams", "V:0", "-of", "json"]
    entries = "stream=avg_frame_rate,r_frame_rate,duration,width,height"
    entries += ",color_space,color_transfer:format=duration"
    command += ["-show_entries", entries, "-i", f"file:{path}"]
    with tempfile.TemporaryFile() as log:
        process = _start(command, log, stdout=subprocess.PIPE)
        stdout, _ = process.communicate()
        if process.returncode:
            raise MediaError(f"cannot decode {path}: {_last_line(log)}")
    probed = json.loads(stdout)
    if not probed.get("streams"):
        raise MediaError(f"no video stream in {path}")
    stream = probed["streams"][0]
    if stream.get("color_transfer") in _HDR_TRANSFERS:
        raise UserError(f"HDR video is not supported yet: {path}")

    fps = _parse_rate(stream["avg_frame_rate"]) or _parse_rate(stream["r_frame_rate"])
    if not fps:
        raise MediaError(f"unknown frame rate in {path}")
    duration = probed["format"].get("duration")
    color_matrix = "auto"
    if stream.get("color_space", "unknown") == "unknown":
        # Players assume these for untagged files. ffmpeg assumes BT.601 at every size.
        color_matrix = "bt709" if stream["width"] >= 1280 or stream["height"] >= 720 else "bt601"
    return VideoInfo(
        path=path,
        fps=fps,
        frame_count=round(float(duration) * fps) if duration else None,
        # Stated durations are not exact, so a second may be missing.
        min_frames=int((float(stream.get("duration", 0)) - 1) * fps),
        color_matrix=color_matrix,
    )


def read_frames(video: VideoInfo) -> Generator[Frame, None, None]:
    """Yield upright, square-pixel frames at a constant rate, one at a time.

    Odd dimensions are scaled down by one pixel, because H.264 needs even ones.
    """
    # The width becomes the nearest even one. Rounding down would shrink 1279.9 to 1278.
    filters = (
        f"fps={video.fps}:start_time=0,"
        f"scale=ceil(iw*sar/2-0.5)*2:trunc(ih/2)*2:in_color_matrix={video.color_matrix}:"
        f"{_SCALE_FLAGS},"
        "format=rgb24,setsar=1"
    )
    command = ["ffmpeg", "-v", "error", "-nostdin", "-i", f"file:{video.path}", "-map", "0:V:0"]
    command += ["-vf", filters, "-f", "image2pipe", "-c:v", "ppm", "-"]
    with tempfile.TemporaryFile() as log:
        process = _start(command, log, stdout=subprocess.PIPE)
        assert process.stdout is not None
        try:
            count = 0
            while process.stdout.readline():
                width, height = map(int, process.stdout.readline().split())
                process.stdout.readline()
                data = process.stdout.read(width * height * 3)
                if len(data) < width * height * 3:
                    break
                yield np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                count += 1
            if process.wait() or count == 0:
                raise MediaError(f"cannot decode {video.path}: {_last_line(log)}")
            if count < video.min_frames:
                seconds = float(count / video.fps)
                raise MediaError(
                    f"cannot decode {video.path}: it ends early, after {seconds:.1f} s"
                )
        finally:
            process.kill()
            process.stdout.close()
            process.wait()


def write_video(
    path: Path, frames: Iterable[Frame], source: VideoInfo, *, audio: bool = True
) -> None:
    """Encode `frames` as H.264 at the frame rate of `source`, with its audio if `audio`."""
    frames = iter(frames)
    first = next(frames)
    height, width = first.shape[:2]
    suffix = path.suffix.lower()
    audio_codec = "copy" if suffix == source.path.suffix.lower() else "aac"

    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24"]
    command += ["-s", f"{width}x{height}", "-r", str(source.fps), "-i", "pipe:0"]
    if audio:
        command += ["-i", f"file:{source.path}", "-map", "1:a?", "-c:a", audio_codec]
    command += ["-map", "0:v:0"]
    command += ["-vf", f"scale=out_color_matrix=bt709:out_range=tv:{_SCALE_FLAGS},format=yuv420p"]
    command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    command += ["-c:v", "libx264", "-crf", "18", "-f", _MUXERS[suffix]]
    # Matroska files get a random ID without this.
    command += ["-fflags", "+bitexact"]
    if suffix != ".mkv":
        command += ["-movflags", "+faststart"]

    with atomic_path(path) as temp, tempfile.TemporaryFile() as log:
        process = _start([*command, f"file:{temp}"], log, stdin=subprocess.PIPE)
        assert process.stdin is not None
        try:
            try:
                for frame in chain([first], frames):
                    process.stdin.write(frame.tobytes())
                process.stdin.close()
            except BrokenPipeError:
                process.wait()
            if process.wait():
                raise MediaError(f"cannot encode {path}: {_last_line(log)}")
        finally:
            process.kill()
            process.wait()


def _start(
    command: list[str], log: IO[bytes], stdin: int | None = None, stdout: int | None = None
) -> subprocess.Popen[bytes]:
    # A file for stderr, because an unread pipe could fill up and block ffmpeg.
    try:
        return subprocess.Popen(command, stdin=stdin, stdout=stdout, stderr=log)
    except FileNotFoundError as error:
        raise MediaError(f"{command[0]} not found, install ffmpeg to process video") from error


def _last_line(log: IO[bytes]) -> str:
    log.seek(0)
    lines = log.read().decode(errors="replace").strip().splitlines()
    return lines[-1] if lines else "no frames"


def _parse_rate(rate: str) -> Fraction | None:
    numerator, denominator = map(int, rate.split("/"))
    return Fraction(numerator, denominator) if numerator and denominator else None

"""Video reading and writing through the `ffmpeg` and `ffprobe` commands."""

import subprocess
from collections import deque
from collections.abc import Callable, Generator, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from fractions import Fraction
from itertools import chain
from os import cpu_count
from pathlib import Path
from tempfile import TemporaryFile
from typing import IO

import numpy as np
from pydantic import BaseModel, ValidationError

from vision_assist.core.errors import MediaError, UserError
from vision_assist.core.media import atomic_path
from vision_assist.frames import Frame

VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv")

_HDR_TRANSFERS = ("smpte2084", "arib-std-b67")
_QUIET = ("-hide_banner", "-nostdin", "-loglevel", "error")


class VideoInfo(BaseModel):
    """What the first video stream of a file declares."""

    frame_rate: Fraction
    delay: float
    """Seconds from the start of the file to the first frame."""
    duration: float | None
    height: int
    color_space: str | None

    @property
    def frame_count(self) -> int | None:
        """An estimate, for progress only."""
        return None if self.duration is None else round(self.duration * self.frame_rate)


class _Stream(BaseModel):
    height: int
    avg_frame_rate: str
    r_frame_rate: str
    start_time: float = 0
    color_space: str | None = None
    color_transfer: str | None = None


class _Format(BaseModel):
    start_time: float = 0
    duration: float | None = None


class _Probe(BaseModel):
    streams: list[_Stream]
    format: _Format


def probe_video(path: Path) -> VideoInfo:
    """Read the properties of a video. HDR is refused, as the filters assume SDR."""
    command = ["ffprobe", "-hide_banner", "-loglevel", "error", "-of", "json"]
    command += ["-select_streams", "V:0", "-show_streams", "-show_format", _url(path)]
    try:
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL)
    except FileNotFoundError as error:
        raise _missing(command) from error
    if result.returncode != 0:
        raise MediaError(f"cannot decode {path}")
    try:
        probe = _Probe.model_validate_json(result.stdout)
    except ValidationError as error:
        raise MediaError(f"cannot decode {path}") from error
    if not probe.streams:
        raise MediaError(f"cannot decode {path}: it has no video stream")
    stream = probe.streams[0]
    if stream.color_transfer in _HDR_TRANSFERS:
        raise UserError(f"HDR video is not supported yet: {path}")
    frame_rate = _parse_rate(stream.avg_frame_rate) or _parse_rate(stream.r_frame_rate)
    if frame_rate is None:
        raise MediaError(f"cannot decode {path}: it has no frame rate")
    return VideoInfo(
        frame_rate=frame_rate,
        delay=max(0.0, stream.start_time - probe.format.start_time),
        duration=probe.format.duration,
        height=stream.height,
        color_space=stream.color_space,
    )


def read_frames(path: Path, info: VideoInfo) -> Generator[Frame, None, None]:
    """Yield upright frames with square pixels at a constant `info.frame_rate`."""
    scale = "scale=w='round(iw*sar)':h=ih:flags=bicubic+accurate_rnd+full_chroma_int"
    # ffmpeg reads untagged video as BT.601, but players show untagged HD as BT.709.
    if info.color_space in (None, "unknown") and info.height >= 720:
        scale += ":in_color_matrix=bt709"
    command = ["ffmpeg", *_QUIET, "-i", _url(path), "-map", "0:V:0"]
    command += [
        "-vf",
        f"{scale},setsar=1,setpts=PTS-STARTPTS",
        "-fps_mode",
        "cfr",
        "-r",
        str(info.frame_rate),
    ]
    # PPM frames carry their own size, which spares predicting it after rotation and scaling.
    command += ["-f", "image2pipe", "-c:v", "ppm", "-pix_fmt", "rgb24", "pipe:1"]
    with TemporaryFile() as log:
        process = _start(command, stdout=subprocess.PIPE, log=log)
        assert process.stdout is not None
        try:
            while (frame := _read_ppm(process.stdout)) is not None:
                yield frame
            if process.wait() != 0:
                raise MediaError(f"cannot decode {path}: {_last_line(log)}")
        finally:
            process.kill()
            process.stdout.close()
            process.wait()


def write_video(path: Path, frames: Iterable[Frame], info: VideoInfo, audio: Path) -> None:
    """Encode `frames` as H.264 with the timing of `info`.

    The audio streams of the file `audio` are copied unchanged.
    """
    remaining = iter(frames)
    first = next(remaining, None)
    if first is None:
        raise MediaError(f"cannot decode {audio}: it has no frames")
    height, width = first.shape[:2]
    if min(height, width) < 2:
        raise MediaError(f"cannot encode {path}: the video is less than 2 pixels wide or high")
    command = ["ffmpeg", *_QUIET, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24"]
    command += ["-s", f"{width}x{height}", "-framerate", str(info.frame_rate)]
    command += ["-itsoffset", f"{info.delay:.6f}", "-i", "pipe:0"]
    command += ["-i", _url(audio), "-map", "0:v", "-map", "1:a?", "-c:a", "copy"]
    command += ["-c:v", "libx264", "-crf", "18"]
    # Most players need 4:2:0 chroma, which needs even sides.
    even = "crop=trunc(iw/2)*2:trunc(ih/2)*2:0:0"
    command += ["-vf", f"{even},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]
    command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    command += ["-color_range", "tv"]
    with atomic_path(path) as temp, TemporaryFile() as log:
        process = _start([*command, _url(temp)], stdin=subprocess.PIPE, log=log)
        assert process.stdin is not None
        try:
            # If the encoder stops early, its exit code and log say why.
            with suppress(BrokenPipeError):
                for frame in chain([first], remaining):
                    process.stdin.write(frame.tobytes())
                process.stdin.close()
            if process.wait() != 0:
                raise MediaError(f"cannot encode {path}: {_last_line(log)}")
        finally:
            process.kill()
            with suppress(BrokenPipeError):
                process.stdin.close()
            process.wait()


def map_frames(
    transform: Callable[[Frame], Frame], frames: Iterable[Frame]
) -> Generator[Frame, None, None]:
    """Apply `transform` on several threads, in order, holding only a few frames at a time."""
    workers = cpu_count() or 1
    pending: deque[Future[Frame]] = deque()
    with ThreadPoolExecutor(workers) as pool:
        for frame in frames:
            pending.append(pool.submit(transform, frame))
            if len(pending) > workers:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()


def _read_ppm(stream: IO[bytes]) -> Frame | None:
    if not stream.readline():
        return None
    width, height = map(int, stream.readline().split())
    stream.readline()
    data = stream.read(width * height * 3)
    if len(data) < width * height * 3:
        return None
    return np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)


def _start(
    command: list[str], log: IO[bytes], stdin: int = subprocess.DEVNULL, stdout: int | None = None
) -> subprocess.Popen[bytes]:
    try:
        return subprocess.Popen(command, stdin=stdin, stdout=stdout, stderr=log)
    except FileNotFoundError as error:
        raise _missing(command) from error


def _missing(command: list[str]) -> UserError:
    return UserError(f"{command[0]} not found: install FFmpeg to process video")


def _last_line(log: IO[bytes]) -> str:
    log.seek(0)
    lines = log.read().decode(errors="replace").split("\n")
    return next((line.strip() for line in reversed(lines) if line.strip()), "ffmpeg failed")


def _parse_rate(rate: str) -> Fraction | None:
    numerator, _, denominator = rate.partition("/")
    if int(numerator) <= 0 or int(denominator) <= 0:
        return None
    return Fraction(int(numerator), int(denominator))


def _url(path: Path) -> str:
    """Name a file so that ffmpeg cannot take it for an option or another protocol."""
    return f"file:{path}"

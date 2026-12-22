"""Make and inspect tiny video clips with ffmpeg, independently of the code under test."""

import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from vision_assist.frames import Frame

FPS = 25


def ffmpeg(*args: str | Path, stdin: bytes = b"") -> bytes:
    command = ["ffmpeg", "-v", "error", "-y", *map(str, args)]
    return subprocess.run(command, input=stdin, stdout=subprocess.PIPE, check=True).stdout


def make_clip(
    path: Path, frames: Frame, *options: str, audio: bool = True, video_start: float = 0
) -> Path:
    """Encode `frames`, of shape (N, H, W, 3), at `FPS`. `options` go to the output."""
    count, height, width, _ = frames.shape
    video = [
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-framerate",
        str(FPS),
    ]
    tone = f"sine=duration={video_start + count / FPS}"
    sound = ["-f", "lavfi", "-i", tone] if audio else []
    pixels = [] if "-pix_fmt" in options else ["-pix_fmt", "yuv420p"]
    start = ["-itsoffset", str(video_start)]
    ffmpeg(*start, *video, "-i", "-", *sound, *pixels, *options, path, stdin=frames.tobytes())
    return path


def moving(count: int = 12, height: int = 48, width: int = 64) -> Frame:
    """A white bar that moves right over a grey ramp."""
    ramp = np.linspace(40, 160, width, dtype=np.uint8)
    frames = np.broadcast_to(ramp[None, None, :, None], (count, height, width, 3)).copy()
    for index, frame in enumerate(frames):
        frame[:, index * 2 : index * 2 + 8] = 255
    return frames


def flash(count: int, at: int) -> Frame:
    """Black frames that turn white from frame `at`."""
    frames = np.zeros((count, 32, 32, 3), dtype=np.uint8)
    frames[at:] = 255
    return frames


def streams(path: Path, kind: str) -> list[dict[str, Any]]:
    command = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]
    probed = json.loads(subprocess.run(command, stdout=subprocess.PIPE, check=True).stdout)
    return [stream for stream in probed["streams"] if stream["codec_type"] == kind]


def decode(path: Path) -> Frame:
    """Decode every stored frame to RGB, of shape (N, H, W, 3)."""
    ppm = ffmpeg(
        "-i", path, "-frames:v", "1", "-pix_fmt", "rgb24", "-c:v", "ppm", "-f", "rawvideo", "-"
    )
    width, height = map(int, ppm.split(b"\n")[1].split())
    data = ffmpeg(
        *("-i", path, "-map", "0:V:0", "-fps_mode", "passthrough"),
        *("-pix_fmt", "rgb24", "-f", "rawvideo", "-"),
    )
    return np.frombuffer(data, dtype=np.uint8).reshape(-1, height, width, 3)


def audio_hash(path: Path) -> bytes:
    """Hash the decoded samples of every audio track."""
    return ffmpeg("-i", path, "-map", "0:a", "-f", "streamhash", "-")

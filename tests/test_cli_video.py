import json
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner, Result

from vision_assist.cli import app
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.frames import Frame

SOLID = "color=c=0x966E50:s=64x48:r=10:d=1"

# The colours and end points are random unless given.
MOVING = (
    "gradients=s=64x48:r=30000/1001:d=1:speed=0.1:c0=0x205080:c1=0xB09060:x0=0:y0=0:x1=63:y1=47"
)


def run(*args: str | Path) -> Result:
    return CliRunner().invoke(app, [str(arg) for arg in args])


def ffmpeg(*args: str | Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


def make_clip(path: Path, source: str = SOLID, *options: str) -> Path:
    ffmpeg("-f", "lavfi", "-i", source, "-pix_fmt", "yuv420p", *options, path)
    return path


def probe(path: Path) -> dict[str, dict[str, Any]]:
    command = ["ffprobe", "-loglevel", "error", "-of", "json", "-show_streams", "-count_frames"]
    result = subprocess.run([*command, str(path)], capture_output=True, check=True)
    return {stream["codec_type"]: stream for stream in json.loads(result.stdout)["streams"]}


def frames(path: Path) -> list[Frame]:
    capture = cv2.VideoCapture(str(path))
    result = []
    while (read := capture.read())[0]:
        result.append(cv2.cvtColor(read[1], cv2.COLOR_BGR2RGB).astype(np.uint8))
    return result


def audio_packets(path: Path) -> bytes:
    command = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-map", "0:a", "-c", "copy"]
    return subprocess.run([*command, "-f", "md5", "-"], capture_output=True, check=True).stdout


@pytest.mark.parametrize("command", ["simulate", "enhance"])
@pytest.mark.parametrize("suffix", [".mp4", ".mov", ".mkv"])
def test_every_frame_is_transformed_and_audio_is_kept(
    tmp_path: Path, command: str, suffix: str
) -> None:
    clip = tmp_path / f"clip{suffix}"
    ffmpeg(
        *("-f", "lavfi", "-i", MOVING),
        *("-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", "yuv420p", "-c:a", "aac", clip),
    )
    output = tmp_path / f"out{suffix}"
    result = run(command, clip, "-c", "cataract", "-s", "0.6", "-o", output)

    assert result.exit_code == 0, result.stderr
    assert result.stdout == f"{output}\n"
    before, after = probe(clip)["video"], probe(output)["video"]
    for key in ("width", "height", "avg_frame_rate", "nb_read_frames"):
        assert after[key] == before[key]
    assert audio_packets(output) == audio_packets(clip)

    transform = getattr(CONDITIONS["cataract"], command)
    for original, seen in zip(frames(clip), frames(output), strict=True):
        assert np.abs(seen.astype(float) - transform(original, 0.6)).mean() < 5
    report = json.loads((tmp_path / f"out{suffix}.report.json").read_text())
    assert (report["severity"], report["output"]) == (0.6, str(output))
    assert len(list(tmp_path.iterdir())) == 3


def test_output_defaults_to_a_suffixed_video_beside_the_input(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mp4")
    assert run("enhance", clip, "-c", "cataract").stdout == f"{tmp_path / 'clip_enh.mp4'}\n"
    assert probe(tmp_path / "clip_enh.mp4")["video"]["nb_read_frames"] == "10"


def test_rotated_phone_video_comes_out_upright(tmp_path: Path) -> None:
    flat = make_clip(tmp_path / "flat.mp4")
    clip = tmp_path / "clip.mp4"
    ffmpeg("-display_rotation", "90", "-i", flat, "-c", "copy", clip)
    output = tmp_path / "out.mp4"
    assert run("simulate", clip, "-c", "cataract", "-o", output).exit_code == 0
    video = probe(output)["video"]
    assert (video["width"], video["height"]) == (48, 64)
    assert "side_data_list" not in video


def test_non_square_pixels_become_square(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mp4", SOLID, "-vf", "setsar=2")
    output = tmp_path / "out.mp4"
    assert run("simulate", clip, "-c", "cataract", "-o", output).exit_code == 0
    video = probe(output)["video"]
    assert (video["width"], video["height"]) == (128, 48)


def test_odd_sizes_lose_one_pixel(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mkv", SOLID.replace("64x48", "65x49"), "-c:v", "ffv1")
    output = tmp_path / "out.mp4"
    assert run("simulate", clip, "-c", "cataract", "-o", output).exit_code == 0
    video = probe(output)["video"]
    assert (video["width"], video["height"]) == (64, 48)


def test_late_video_stays_in_step_with_the_audio(tmp_path: Path) -> None:
    clip = tmp_path / "clip.mkv"
    late = ("-itsoffset", "0.5", "-f", "lavfi", "-i", SOLID)
    ffmpeg(*late, "-f", "lavfi", "-i", "sine=d=2", "-c:a", "aac", clip)
    output = tmp_path / "out.mkv"
    assert run("simulate", clip, "-c", "cataract", "-o", output).exit_code == 0

    def delay(path: Path) -> float:
        streams = probe(path)
        return float(streams["video"]["start_time"]) - float(streams["audio"]["start_time"])

    assert delay(clip) > 0.4
    assert delay(output) == pytest.approx(delay(clip), abs=0.05)
    assert probe(output)["video"]["nb_read_frames"] == "10"


def test_variable_frame_rate_keeps_the_duration(tmp_path: Path) -> None:
    # Frames at 0.0 to 0.9 s, then one every 0.2 s.
    slow_down = "setpts='if(lt(N,10),N,10+2*(N-10))/10/TB'"
    clip = make_clip(
        tmp_path / "clip.mp4", SOLID.replace("d=1", "d=3"), "-vf", slow_down, "-fps_mode", "vfr"
    )
    output = tmp_path / "out.mp4"
    assert run("simulate", clip, "-c", "cataract", "-o", output).exit_code == 0
    durations = [float(probe(path)["video"]["duration"]) for path in (clip, output)]
    assert durations[1] == pytest.approx(durations[0], abs=0.2)


@pytest.mark.parametrize("tagged", [True, False])
def test_hd_colours_survive(tmp_path: Path, tagged: bool) -> None:
    to_bt709 = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    tags = ["-colorspace", "bt709"] if tagged else []
    source = "color=c=0xC82828:s=1280x720:r=10:d=0.2"
    clip = make_clip(tmp_path / "clip.mp4", source, "-vf", to_bt709, *tags)
    output = tmp_path / "out.png"
    enhanced = tmp_path / "out.mp4"
    assert run("simulate", clip, "-c", "cataract", "-s", "0", "-o", enhanced).exit_code == 0
    ffmpeg("-i", enhanced, "-frames:v", "1", output)
    image = cv2.imread(str(output), cv2.IMREAD_COLOR_RGB)
    assert image is not None
    assert np.abs(image[360, 640].astype(int) - (0xC8, 0x28, 0x28)).max() <= 6


def make_hdr(folder: Path) -> Path:
    return make_clip(folder / "hdr.mp4", SOLID, "-color_trc", "arib-std-b67")


def make_corrupt(folder: Path) -> Path:
    path = folder / "corrupt.mp4"
    path.write_bytes(make_clip(folder / "whole.mp4").read_bytes()[:200])
    return path


def make_audio_only(folder: Path) -> Path:
    path = folder / "audio.mp4"
    ffmpeg("-f", "lavfi", "-i", "sine=d=1", path)
    return path


@pytest.mark.parametrize(
    ("make", "output", "exit_code"),
    [
        (make_hdr, "out.mp4", 2),
        (make_corrupt, "out.mp4", 4),
        (make_audio_only, "out.mp4", 4),
        (lambda folder: make_clip(folder / "clip.mp4"), "out.png", 2),
        (lambda folder: make_clip(folder / "clip.mp4"), "clip.mp4", 2),
    ],
    ids=["hdr", "corrupt", "audio only", "image output", "overwrites the input"],
)
def test_failure_prints_one_line_and_leaves_no_files(
    tmp_path: Path, make: Any, output: str, exit_code: int
) -> None:
    clip = make(tmp_path)
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    result = run("enhance", clip, "-c", "cataract", "-o", tmp_path / output)
    assert result.exit_code == exit_code
    assert result.stdout == ""
    assert result.stderr.startswith("Error: ")
    assert result.stderr.count("\n") == 1
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_audio_that_the_container_cannot_hold_fails_cleanly(tmp_path: Path) -> None:
    clip = tmp_path / "clip.mkv"
    wma = ("-c:a", "wmav2")
    ffmpeg("-f", "lavfi", "-i", SOLID, "-f", "lavfi", "-i", "sine=d=1", *wma, clip)
    result = run("simulate", clip, "-c", "cataract", "-o", tmp_path / "out.mp4")
    assert result.exit_code == 4
    assert list(tmp_path.iterdir()) == [clip]


def test_missing_ffmpeg_is_a_user_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clip = make_clip(tmp_path / "clip.mp4")
    monkeypatch.setenv("PATH", str(tmp_path))
    result = run("simulate", clip, "-c", "cataract")
    assert result.exit_code == 2
    assert "install FFmpeg" in result.stderr
    assert list(tmp_path.iterdir()) == [clip]

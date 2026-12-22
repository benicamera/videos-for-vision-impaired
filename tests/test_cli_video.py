import json
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from numpy.typing import NDArray
from typer.testing import CliRunner, Result

from vision_assist.cli import app
from vision_assist.conditions.cataract import Cataract
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.core.video import VIDEO_SUFFIXES


def ffmpeg(*args: str | Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def run(source: Path, output: Path, severity: float = 0.6, condition: str = "cataract") -> Result:
    args = ["simulate", str(source), "-c", condition, "-s", str(severity), "-o", str(output)]
    return CliRunner().invoke(app, args)


def streams(path: Path) -> dict[str, dict[str, Any]]:
    command = ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path)]
    probed = json.loads(subprocess.run(command, check=True, capture_output=True).stdout)
    return {stream["codec_type"]: stream for stream in probed["streams"]}


def audio_hash(path: Path) -> bytes:
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-map",
        "0:a",
        "-c",
        "copy",
        "-f",
        "md5",
        "-",
    ]
    return subprocess.run(command, check=True, capture_output=True).stdout


def frames(path: Path, matrix: str, size: tuple[int, int]) -> NDArray[np.uint8]:
    """Decode to RGB with a known colour matrix, independently of the file's tags."""
    scale = f"scale=in_color_matrix={matrix}:flags=accurate_rnd+full_chroma_int,format=rgb24"
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", scale, "-f", "rawvideo", "-"]
    raw = subprocess.run(command, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, size[1], size[0], 3)


@pytest.fixture
def clip(tmp_path: Path) -> Path:
    """One second of a moving test pattern at 29.97 fps, with a tone."""
    path = tmp_path / "clip.mp4"
    video = ["-f", "lavfi", "-i", "testsrc2=size=128x72:rate=30000/1001:duration=1"]
    audio = ["-f", "lavfi", "-i", "sine=duration=1"]
    ffmpeg(*video, *audio, "-pix_fmt", "yuv420p", path)
    return path


def test_video_keeps_its_size_rate_length_and_audio(clip: Path) -> None:
    output = clip.with_name("out.mp4")
    result = run(clip, output)

    assert result.exit_code == 0
    assert result.stdout == f"{output}\n"
    report = clip.with_name("out.mp4.report.json")
    assert json.loads(report.read_text())["condition"] == "cataract"
    assert set(clip.parent.iterdir()) == {clip, output, report}

    before, after = streams(clip), streams(output)
    for key in ("width", "height", "avg_frame_rate", "nb_read_frames"):
        assert after["video"][key] == before["video"][key]
    assert audio_hash(output) == audio_hash(clip)


@pytest.mark.parametrize("condition", CONDITIONS)
def test_every_frame_gets_the_filter_in_order(clip: Path, condition: str) -> None:
    output = clip.with_name("out.mp4")
    run(clip, output, condition=condition)
    expected = [
        CONDITIONS[condition].simulate(frame, 0.6) for frame in frames(clip, "bt601", (128, 72))
    ]
    actual = frames(output, "bt709", (128, 72))
    assert len(actual) == len(expected) == 30
    for index, frame in enumerate(actual):
        errors = [np.abs(frame.astype(int) - other).mean() for other in expected]
        assert int(np.argmin(errors)) == index
        # Encoding this pattern without a filter already costs up to 4.7.
        assert errors[index] < 5


@pytest.mark.parametrize("suffix", VIDEO_SUFFIXES)
def test_same_video_gives_the_same_file(clip: Path, suffix: str) -> None:
    first, second = clip.with_name(f"first{suffix}"), clip.with_name(f"second{suffix}")
    run(clip, first)
    run(clip, second)
    assert first.read_bytes() == second.read_bytes()


@pytest.mark.parametrize(
    ("size", "matrix"),
    [((320, 180), "bt601"), ((1280, 720), "bt709"), ((1280, 544), "bt709")],
    ids=["sd", "hd", "widescreen hd"],
)
@pytest.mark.parametrize("name", ["out.mp4", "out.mov", "out.mkv"])
def test_colours_survive_a_silent_untagged_video(
    tmp_path: Path, size: tuple[int, int], matrix: str, name: str
) -> None:
    source, output = tmp_path / "clip.mp4", tmp_path / name
    filters = f"scale=out_color_matrix={matrix},format=yuv420p,setparams=colorspace=unknown"
    color = f"color=0xC83214:size={size[0]}x{size[1]}:rate=5:duration=1,format=rgb24"
    ffmpeg("-f", "lavfi", "-i", color, "-vf", filters, source)
    assert streams(source)["video"].get("color_space") is None

    assert run(source, output, severity=0).exit_code == 0
    assert streams(output)["video"]["color_space"] == "bt709"
    pixel = frames(output, "bt709", size)[0, 90, 160].astype(int)
    assert np.abs(pixel - (0xC8, 0x32, 0x14)).max() <= 4


def test_rotated_phone_video_comes_out_upright(clip: Path) -> None:
    rotated = clip.with_name("rotated.mp4")
    ffmpeg("-display_rotation", "90", "-i", clip, "-c", "copy", rotated)
    output = clip.with_name("out.mp4")
    assert run(rotated, output).exit_code == 0
    video = streams(output)["video"]
    assert (video["width"], video["height"]) == (72, 128)
    assert "side_data_list" not in video


def test_odd_dimensions_lose_one_pixel(tmp_path: Path) -> None:
    source, output = tmp_path / "clip.mkv", tmp_path / "out.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=65x49:rate=5:duration=1", "-c:v", "ffv1", source)
    assert run(source, output).exit_code == 0
    video = streams(output)["video"]
    assert (video["width"], video["height"]) == (64, 48)


def test_almost_square_pixels_keep_the_size(clip: Path) -> None:
    source, output = clip.with_name("almost.mp4"), clip.with_name("out.mp4")
    ffmpeg("-i", clip, "-vf", "setsar=999/1000:max=1000", source)
    assert streams(source)["video"]["sample_aspect_ratio"] != "1:1"
    assert run(source, output).exit_code == 0
    assert streams(output)["video"]["width"] == 128


def test_late_video_stays_in_sync_with_the_audio(clip: Path) -> None:
    late, output = clip.with_name("late.mkv"), clip.with_name("out.mkv")
    maps = ["-map", "0:a", "-map", "1:v"]
    ffmpeg("-i", clip, "-itsoffset", "0.5", "-i", clip, *maps, "-c", "copy", late)
    assert run(late, output).exit_code == 0
    assert abs(int(streams(output)["video"]["nb_read_frames"]) - 45) <= 1


def test_long_last_frame_is_kept(clip: Path) -> None:
    held, output = clip.with_name("held.mp4"), clip.with_name("out.mp4")
    hold = "setts=duration=if(eq(N\\,29)\\,3/TB\\,DURATION)"
    ffmpeg("-i", clip, "-c:v", "libx264", "-bf", "0", "-bsf:v", hold, held)
    assert float(streams(held)["video"]["duration"]) > 3.5
    assert run(held, output).exit_code == 0


@pytest.mark.parametrize(
    ("source", "output", "exit_code"),
    [
        ("clip.mp4", "out.png", 2),
        ("photo.png", "out.mp4", 2),
        ("clip.mp4", "clip.mp4", 2),
        ("clip.mp4", "out.webm", 2),
        ("hdr.mkv", "out.mp4", 2),
        ("corrupt.mp4", "out.mp4", 4),
        ("cut_off.mp4", "out.mp4", 4),
        ("audio.mp4", "out.mp4", 4),
        ("clip.mp4", "folder.mp4", 4),
    ],
)
def test_failure_prints_an_error_and_writes_nothing(
    clip: Path, source: str, output: str, exit_code: int
) -> None:
    folder = clip.parent
    cv2.imwrite(str(folder / "photo.png"), np.zeros((8, 8, 3), dtype=np.uint8))
    (folder / "corrupt.mp4").write_bytes(clip.read_bytes()[:500])
    whole = folder / "whole.mp4"
    ffmpeg("-stream_loop", "3", "-i", clip, "-c", "copy", "-movflags", "+faststart", whole)
    (folder / "cut_off.mp4").write_bytes(whole.read_bytes()[: whole.stat().st_size // 2])
    (folder / "folder.mp4").mkdir()
    ffmpeg("-i", clip, "-map", "0:a", "-c", "copy", folder / "audio.mp4")
    ffmpeg("-i", clip, "-vf", "setparams=color_trc=smpte2084", "-c:v", "ffv1", folder / "hdr.mkv")
    before = set(folder.iterdir())

    result = run(folder / source, folder / output)

    assert result.exit_code == exit_code
    assert result.stdout == ""
    assert result.stderr.strip().splitlines()[-1].startswith("Error: ")
    assert set(folder.iterdir()) == before


def test_missing_ffmpeg_is_reported(clip: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    result = run(clip, clip.with_name("out.mp4"))
    assert result.exit_code == 4
    assert "install ffmpeg" in result.stderr


def test_enhance_filters_every_frame_and_keeps_the_audio(clip: Path) -> None:
    result = CliRunner().invoke(app, ["enhance", str(clip), "-c", "cataract", "-s", "0.6"])
    output = clip.with_name("clip_enh.mp4")
    assert result.exit_code == 0
    assert result.stdout == f"{output}\n"
    assert (
        json.loads(clip.with_name("clip_enh.mp4.report.json").read_text())["backend"] == "classic"
    )
    assert audio_hash(output) == audio_hash(clip)

    # The saturated test pattern loses much of its chroma detail to 4:2:0, so compare brightness.
    enhance = Cataract().enhance
    originals, actual = frames(clip, "bt601", (128, 72)), frames(output, "bt709", (128, 72))
    for original, frame in zip(originals, actual, strict=True):
        expected = cv2.cvtColor(enhance(original, 0.6), cv2.COLOR_RGB2GRAY).astype(int)
        assert np.abs(cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY) - expected).mean() < 5

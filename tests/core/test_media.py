import os
import subprocess
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from clips import FPS, audio_hash, decode, ffmpeg, flash, make_clip, moving, streams

from vision_assist.core.errors import MediaError
from vision_assist.core.media import VIDEO_SUFFIXES, probe_video, read_frames, write_video
from vision_assist.frames import Frame


def copy(source: Path, output: Path) -> Path:
    """Decode and encode a video without changing its frames."""
    info = probe_video(source)
    write_video(output, read_frames(source, info), info.fps, audio_from=source)
    return output


def test_probe_reads_the_rate_and_estimates_the_length(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mkv", moving(count=12), "-r", "30000/1001")
    info = probe_video(clip)
    assert info.fps == Fraction(30000, 1001)
    assert info.frame_count is not None
    assert abs(info.frame_count - len(decode(clip))) <= 1


@pytest.mark.parametrize("suffix", VIDEO_SUFFIXES)
def test_frames_and_audio_survive_a_copy(tmp_path: Path, suffix: str) -> None:
    clip = make_clip(tmp_path / f"clip{suffix}", moving())
    output = copy(clip, tmp_path / f"out{suffix.upper()}")
    source, result = decode(clip), decode(output)
    assert result.shape == source.shape
    assert np.abs(result.astype(int) - source).mean() < 2
    assert audio_hash(output) == audio_hash(clip)
    assert streams(output, "video")[0]["codec_name"] == "h264"


PRIMARIES = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (128, 128, 128)]


@pytest.mark.parametrize(
    ("width", "height", "matrix", "tagged"),
    [
        (160, 720, "bt709", True),
        (160, 720, "bt709", False),
        (1280, 96, "bt709", False),
        (160, 96, "bt601", True),
        (160, 96, "bt601", False),
    ],
)
def test_colours_survive_a_copy(
    tmp_path: Path, width: int, height: int, matrix: str, tagged: bool
) -> None:
    bars = np.repeat(np.array(PRIMARIES, dtype=np.uint8), width // 5, axis=0)
    frames = np.broadcast_to(bars, (2, height, width, 3))
    tag = {"bt709": "bt709", "bt601": "smpte170m"}[matrix]
    options = ["-vf", f"scale=out_color_matrix={matrix},format=yuv420p"]
    options += ["-colorspace", tag] if tagged else []
    clip = make_clip(tmp_path / "clip.mp4", frames, *options)
    assert streams(clip, "video")[0].get("color_space") == (tag if tagged else None)

    output = copy(clip, tmp_path / "out.mp4")

    centres = decode(output)[0, height // 2, width // 10 :: width // 5]
    assert np.abs(centres.astype(int) - PRIMARIES).max() <= 4
    video = streams(output, "video")[0]
    keys = ("color_space", "color_primaries", "color_transfer", "color_range", "pix_fmt")
    assert [video[key] for key in keys] == ["bt709", "bt709", "bt709", "tv", "yuv420p"]


def flash_time(path: Path) -> float:
    """When a constant-rate clip turns white, in seconds."""
    white = decode(path).mean(axis=(1, 2, 3)) > 128
    return float(np.argmax(white) / Fraction(streams(path, "video")[0]["avg_frame_rate"]))


def test_variable_frame_rate_keeps_its_timing(tmp_path: Path) -> None:
    # 10 frames at full rate, then every fifth. The flash is 1.6 s in, the end 2.24 s in.
    options = ["-vf", "select=lt(n\\,10)+not(mod(n\\,5))", "-fps_mode", "vfr", "-bf", "0"]
    clip = make_clip(tmp_path / "clip.mp4", flash(60, at=40), *options)
    assert len(decode(clip)) == 20
    output = copy(clip, tmp_path / "out.mp4")
    video = streams(output, "video")[0]
    frame = float(1 / Fraction(video["avg_frame_rate"]))
    assert float(streams(clip, "video")[0]["duration"]) == pytest.approx(2.24)
    assert float(video["duration"]) == pytest.approx(2.24, abs=frame)
    assert flash_time(output) == pytest.approx(1.6, abs=frame)


def test_video_that_starts_after_the_audio_keeps_its_timing(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mp4", flash(20, at=10), "-fps_mode", "vfr", video_start=1)
    assert float(streams(clip, "video")[0]["start_time"]) == 1
    output = copy(clip, tmp_path / "out.mp4")
    assert flash_time(output) == pytest.approx(1.4, abs=1 / FPS)


def test_rotated_video_comes_out_upright(tmp_path: Path) -> None:
    flat = make_clip(tmp_path / "flat.mp4", moving(height=48, width=64))
    clip = tmp_path / "clip.mp4"
    ffmpeg("-display_rotation", "90", "-i", flat, "-c", "copy", clip)
    output = copy(clip, tmp_path / "out.mp4")
    result = decode(output)
    assert result.shape[1:] == (64, 48, 3)
    assert "side_data_list" not in streams(output, "video")[0]
    # The bar started at the left edge. A quarter turn anticlockwise puts it at the bottom.
    assert result[0, -4:].mean() > 240
    assert result[0, :4].mean() < 200


@pytest.mark.parametrize(
    ("height", "width", "options", "expected"),
    [
        (31, 33, ["-pix_fmt", "yuv444p"], (32, 34)),
        (32, 32, ["-vf", "setsar=2"], (32, 64)),
        (32, 32, ["-vf", "setsar=1/2"], (32, 16)),
    ],
    ids=["odd size", "wide pixels", "tall pixels"],
)
def test_output_has_square_pixels_and_even_sides(
    tmp_path: Path, height: int, width: int, options: list[str], expected: tuple[int, int]
) -> None:
    clip = make_clip(tmp_path / "clip.mp4", moving(height=height, width=width), *options)
    video = streams(copy(clip, tmp_path / "out.mp4"), "video")[0]
    assert (video["height"], video["width"]) == expected
    assert video.get("sample_aspect_ratio", "1:1") == "1:1"


def test_video_without_audio(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mp4", moving(), audio=False)
    output = copy(clip, tmp_path / "out.mp4")
    assert len(decode(output)) == 12
    assert streams(output, "audio") == []


def test_every_audio_track_is_encoded_when_the_container_changes(tmp_path: Path) -> None:
    # MP4 cannot hold Windows Media Audio.
    single = make_clip(tmp_path / "single.mkv", moving(), "-c:a", "wmav2")
    clip = tmp_path / "clip.mkv"
    ffmpeg("-i", single, "-map", "0", "-map", "0:a", "-c", "copy", clip)
    output = copy(clip, tmp_path / "out.mp4")
    assert [stream["codec_name"] for stream in streams(output, "audio")] == ["aac", "aac"]


def test_metadata_chapters_and_subtitles_are_dropped(tmp_path: Path) -> None:
    single = make_clip(tmp_path / "single.mkv", moving())
    subtitles = tmp_path / "subtitles.srt"
    subtitles.write_text("1\n00:00:00,000 --> 00:00:00,400\nHello\n")
    chapters = tmp_path / "chapters.txt"
    chapters.write_text(
        ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=400\ntitle=Arrival\n"
    )
    clip = tmp_path / "clip.mkv"
    tags = ["-metadata", "title=Holiday", "-metadata:s:a", "title=Commentary"]
    ffmpeg("-i", single, "-i", subtitles, "-i", chapters, "-map_chapters", "2", *tags, clip)
    output = copy(clip, tmp_path / "out.mkv")
    for text in (b"Holiday", b"Commentary", b"Arrival", b"Hello"):
        assert text in clip.read_bytes()
        assert text not in output.read_bytes()
    show = ["ffprobe", "-v", "error", "-show_chapters", "-of", "csv"]
    assert subprocess.check_output([*show, clip]) != b""
    assert subprocess.check_output([*show, output]) == b""


@pytest.mark.parametrize("suffix", VIDEO_SUFFIXES)
def test_two_runs_write_the_same_bytes(tmp_path: Path, suffix: str) -> None:
    clip = make_clip(tmp_path / f"clip{suffix}", moving())
    first = copy(clip, tmp_path / f"first{suffix}")
    second = copy(clip, tmp_path / f"second{suffix}")
    assert first.read_bytes() == second.read_bytes()


def test_file_without_video_is_a_media_error(tmp_path: Path) -> None:
    sound = tmp_path / "sound.mp4"
    ffmpeg("-f", "lavfi", "-i", "sine=duration=1", sound)
    with pytest.raises(MediaError):
        probe_video(sound)


def test_cut_off_video_is_a_media_error(tmp_path: Path) -> None:
    whole = make_clip(
        tmp_path / "whole.mp4", moving(count=100, width=256), "-movflags", "faststart"
    )
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(whole.read_bytes()[: whole.stat().st_size // 2])
    with pytest.raises(MediaError):
        copy(clip, tmp_path / "out.mp4")
    assert not (tmp_path / "out.mp4").exists()


def test_long_last_frame_is_kept(tmp_path: Path) -> None:
    # Frames 0 to 9 at full rate, then one that lasts until the end.
    options = ["-vf", "select=lt(n\\,10)", "-fps_mode", "vfr", "-bf", "0"]
    hold = ["-bsf:v", "setts=duration=if(eq(N\\,9)\\,3/TB\\,DURATION)"]
    clip = make_clip(tmp_path / "clip.mp4", moving(count=20), *options, *hold)
    source = float(streams(clip, "video")[0]["duration"])
    assert source > 3
    output = copy(clip, tmp_path / "out.mp4")
    assert float(streams(output, "video")[0]["duration"]) == pytest.approx(source, abs=1)


def test_failed_encode_is_a_media_error(tmp_path: Path) -> None:
    clip = make_clip(tmp_path / "clip.mp4", moving())
    frames: Iterator[Frame] = iter(moving(count=100))
    with pytest.raises(MediaError) as caught:
        write_video(tmp_path / "missing" / "out.mp4", frames, Fraction(FPS), audio_from=clip)
    assert str(caught.value).endswith("No such file or directory")
    assert "\n" not in str(caught.value)
    with pytest.raises(ChildProcessError):
        os.waitpid(-1, os.WNOHANG)

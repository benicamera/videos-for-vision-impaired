import json
import os
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest
from clips import audio_hash, decode, make_clip, moving, streams
from typer.testing import CliRunner, Result

from vision_assist.cli import app
from vision_assist.conditions.base import Condition
from vision_assist.conditions.registry import CONDITIONS
from vision_assist.frames import Frame


def run(*args: str | Path) -> Result:
    return CliRunner().invoke(app, [str(arg) for arg in args])


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    path = tmp_path / "photo.png"
    cv2.imwrite(str(path), np.full((32, 48, 3), 255, dtype=np.uint8))
    return path


@pytest.fixture
def clip(tmp_path: Path) -> Path:
    return make_clip(tmp_path / "clip.mp4", moving())


def contents(folder: Path) -> dict[Path, bytes | None]:
    return {p: p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


@pytest.mark.parametrize("name", ["out.png", "out.jpg", "out.JPEG"])
def test_simulate_writes_the_image_and_its_report(photo: Path, name: str) -> None:
    output = photo.with_name(name)
    result = run("simulate", photo, "-c", "cataract", "-s", "0.6", "-o", output)

    assert result.exit_code == 0
    assert result.stdout == f"{output}\n"

    image = cv2.imread(str(output))
    assert image is not None
    assert image.shape == (32, 48, 3)
    blue, green, red = image[16, 24].tolist()
    assert red > green > blue

    report_path = photo.with_name(f"{name}.report.json")
    report = json.loads(report_path.read_text())
    assert report.pop("tool_version")
    assert "not a medical device" in report.pop("disclaimer")
    assert report == {
        "input": str(photo),
        "output": str(output),
        "condition": "cataract",
        "severity": 0.6,
    }
    assert set(photo.parent.iterdir()) == {photo, output, report_path}


def test_severity_zero_keeps_every_pixel(photo: Path) -> None:
    pixels = np.random.default_rng(0).integers(0, 256, (32, 48, 3), dtype=np.uint8)
    cv2.imwrite(str(photo), pixels)
    output = photo.with_name("out.png")
    assert run("simulate", photo, "-c", "cataract", "-s", "0", "-o", output).exit_code == 0
    result = cv2.imread(str(output))
    assert result is not None
    assert np.array_equal(result, pixels)


def test_output_defaults_to_a_sim_suffix_beside_the_input(photo: Path) -> None:
    result = run("simulate", photo, "-c", "cataract")
    assert result.stdout == f"{photo.with_name('photo_sim.png')}\n"
    assert photo.with_name("photo_sim.png").is_file()


@pytest.mark.parametrize(
    ("args", "exit_code"),
    [
        (["missing.png", "-c", "cataract"], 2),
        ([".", "-c", "cataract"], 2),
        (["photo.png", "-c", "unknown"], 2),
        (["photo.png", "-c", "cataract", "-s", "-0.1"], 2),
        (["photo.png", "-c", "cataract", "-s", "1.1"], 2),
        (["photo.png", "-c", "cataract", "-s", "nan"], 2),
        (["photo.png", "-c", "cataract", "-o", "./photo.png"], 2),
        (["photo.png", "-c", "cataract", "-o", "out.mp4"], 2),
        (["photo.png", "-c", "cataract", "-o", "missing/out.png"], 2),
        (["photo.png", "-c", "cataract", "-o", "out.gif"], 2),
        (["clip.mp4", "-c", "cataract", "-o", "out.png"], 2),
        (["clip.mp4", "-c", "cataract", "-o", "./clip.mp4"], 2),
        (["corrupt.png", "-c", "cataract"], 4),
        (["empty.png", "-c", "cataract"], 4),
        (["photo.png", "-c", "cataract", "-o", "folder.png"], 4),
        (["clip.mp4", "-c", "cataract"], 4),
    ],
)
def test_failure_prints_one_line_and_leaves_the_directory_as_it_was(
    photo: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], exit_code: int
) -> None:
    folder = photo.parent
    monkeypatch.chdir(folder)
    (folder / "clip.mp4").write_bytes(b"not a video")
    (folder / "corrupt.png").write_bytes(photo.read_bytes()[:40])
    (folder / "empty.png").touch()
    (folder / "folder.png").mkdir()

    before = contents(folder)
    result = run("simulate", *args)

    assert result.exit_code == exit_code
    assert result.stdout == ""
    assert result.stderr.startswith("Error: ")
    assert result.stderr.count("\n") == 1
    assert contents(folder) == before


@pytest.mark.parametrize("name", CONDITIONS)
def test_simulate_writes_the_video_with_its_audio_and_report(clip: Path, name: str) -> None:
    output = clip.with_name("out.mp4")
    result = run("simulate", clip, "-c", name, "-s", "0.6", "-o", output)

    assert result.exit_code == 0
    assert result.stdout == f"{output}\n"
    assert result.stderr == ""

    source, simulated = decode(clip), decode(output)
    assert simulated.shape == source.shape
    changes = np.abs(simulated.astype(int) - source).mean(axis=(1, 2, 3))
    assert changes.min() > 2.5
    rates = [streams(path, "video")[0]["avg_frame_rate"] for path in (clip, output)]
    assert rates == ["25/1", "25/1"]
    assert audio_hash(output) == audio_hash(clip)

    report = json.loads(clip.with_name("out.mp4.report.json").read_text())
    assert report["condition"] == name
    assert "not a medical device" in report["disclaimer"]


@pytest.mark.parametrize("name", CONDITIONS)
def test_severity_zero_keeps_video_frames_close_to_the_source(clip: Path, name: str) -> None:
    result = run("simulate", clip, "-c", name, "-s", "0")
    assert result.exit_code == 0
    simulated = decode(clip.with_name("clip_sim.mp4"))
    assert np.abs(simulated.astype(int) - decode(clip)).mean() < 2


@pytest.mark.parametrize("name", CONDITIONS)
def test_static_video_does_not_shimmer(tmp_path: Path, name: str) -> None:
    stripes = np.zeros((10, 96, 96, 3), dtype=np.uint8)
    stripes[:, :, ::8] = stripes[:, :, 1::8] = stripes[:, :, 2::8] = 255
    clip = make_clip(tmp_path / "clip.mp4", stripes)
    assert run("simulate", clip, "-c", name, "-s", "1").exit_code == 0
    simulated = decode(tmp_path / "clip_sim.mp4").astype(int)
    assert np.abs(simulated - simulated[0]).mean(axis=(1, 2, 3)).max() < 1


@pytest.mark.parametrize("installed", [[], ["ffprobe"]])
def test_missing_ffmpeg_is_a_user_error(
    clip: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    installed: list[str],
) -> None:
    programs = tmp_path_factory.mktemp("bin")
    for tool in installed:
        path = shutil.which(tool)
        assert path
        (programs / tool).symlink_to(path)
    monkeypatch.setenv("PATH", str(programs))
    before = contents(clip.parent)
    result = run("simulate", clip, "-c", "cataract")
    assert result.exit_code == 2
    assert "ffmpeg" in result.stderr
    assert result.stderr.count("\n") == 1
    assert contents(clip.parent) == before


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_interrupted_video_leaves_no_file_and_no_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[BaseException]
) -> None:
    class Failing:
        name = "failing"
        description = disclaimer = ""
        calls = 0

        def simulate(self, frame: Frame, severity: float) -> Frame:
            self.calls += 1
            if self.calls == 5:
                raise error
            return frame

    failing: dict[str, Condition] = {"failing": Failing()}
    monkeypatch.setattr("vision_assist.cli.CONDITIONS", failing)
    clip = make_clip(tmp_path / "clip.mp4", moving(count=100, height=96, width=256))
    before = contents(tmp_path)
    result = run("simulate", clip, "-c", "failing")
    assert result.exit_code not in (0, 2)
    assert contents(tmp_path) == before
    with pytest.raises(ChildProcessError):
        os.waitpid(-1, os.WNOHANG)


def test_conditions_lists_every_registered_condition() -> None:
    result = run("conditions")
    assert result.exit_code == 0
    for condition in CONDITIONS.values():
        assert condition.name in result.stdout
        assert condition.description in result.stdout
        assert condition.disclaimer in result.stdout

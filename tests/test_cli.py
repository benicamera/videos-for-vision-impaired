import json
from importlib.metadata import version
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner, Result

from vision_assist.cli import app
from vision_assist.conditions.registry import CONDITIONS


def run(*args: str | Path) -> Result:
    return CliRunner().invoke(app, [str(arg) for arg in args])


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    path = tmp_path / "photo.png"
    cv2.imwrite(str(path), np.full((32, 48, 3), 255, dtype=np.uint8))
    return path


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


def test_enhance_writes_the_image_and_its_report(photo: Path) -> None:
    cv2.imwrite(str(photo), np.full((32, 48, 3), 120, dtype=np.uint8))
    output = photo.with_name("out.png")
    result = run("enhance", photo, "-c", "cataract", "-s", "0.6", "-o", output)

    assert result.exit_code == 0
    assert result.stdout == f"{output}\n"

    image = cv2.imread(str(output))
    assert image is not None
    assert image.shape == (32, 48, 3)
    blue, green, red = image[16, 24].tolist()
    assert blue > green > red

    report_path = photo.with_name("out.png.report.json")
    report = json.loads(report_path.read_text())
    assert report.pop("tool_version")
    assert "not a medical device" in report.pop("disclaimer")
    assert report == {
        "input": str(photo),
        "output": str(output),
        "condition": "cataract",
        "severity": 0.6,
        "backend": "classic",
    }
    assert set(photo.parent.iterdir()) == {photo, output, report_path}


@pytest.mark.parametrize("command", ["simulate", "enhance"])
def test_severity_zero_keeps_every_pixel(photo: Path, command: str) -> None:
    pixels = np.random.default_rng(0).integers(0, 256, (32, 48, 3), dtype=np.uint8)
    cv2.imwrite(str(photo), pixels)
    output = photo.with_name("out.png")
    assert run(command, photo, "-c", "cataract", "-s", "0", "-o", output).exit_code == 0
    result = cv2.imread(str(output))
    assert result is not None
    assert np.array_equal(result, pixels)


@pytest.mark.parametrize(
    ("command", "name"), [("simulate", "photo_sim.png"), ("enhance", "photo_enh.png")]
)
def test_output_defaults_to_a_suffixed_name_beside_the_input(
    photo: Path, command: str, name: str
) -> None:
    result = run(command, photo, "-c", "cataract")
    assert result.stdout == f"{photo.with_name(name)}\n"
    assert photo.with_name(name).is_file()


@pytest.mark.parametrize("command", ["simulate", "enhance"])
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
        (["clip.mp4", "-c", "cataract", "-o", "out.png"], 2),
        (["corrupt.png", "-c", "cataract"], 4),
        (["empty.png", "-c", "cataract"], 4),
        (["photo.png", "-c", "cataract", "-o", "folder.png"], 4),
    ],
)
def test_failure_prints_one_line_and_leaves_the_directory_as_it_was(
    photo: Path, monkeypatch: pytest.MonkeyPatch, command: str, args: list[str], exit_code: int
) -> None:
    folder = photo.parent
    monkeypatch.chdir(folder)
    (folder / "clip.mp4").write_bytes(b"video")
    (folder / "corrupt.png").write_bytes(photo.read_bytes()[:40])
    (folder / "empty.png").touch()
    (folder / "folder.png").mkdir()

    def contents() -> dict[Path, bytes | None]:
        return {p: p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}

    before = contents()
    result = run(command, *args)

    assert result.exit_code == exit_code
    assert result.stdout == ""
    assert result.stderr.startswith("Error: ")
    assert result.stderr.count("\n") == 1
    assert contents() == before


def test_enhance_rejects_a_condition_that_only_has_a_simulation(photo: Path) -> None:
    result = run("enhance", photo, "-c", "macular-degeneration")
    assert result.exit_code == 2
    assert result.stderr.startswith("Error: ")
    assert result.stderr.count("\n") == 1
    assert list(photo.parent.iterdir()) == [photo]


def test_conditions_lists_every_registered_condition() -> None:
    result = run("conditions")
    assert result.exit_code == 0
    for condition in CONDITIONS.values():
        assert condition.name in result.stdout
        assert condition.description in result.stdout
        assert condition.disclaimer in result.stdout


def test_version_is_printed() -> None:
    result = run("--version")

    assert result.exit_code == 0
    assert result.stdout == f"vfvi {version('vision-assist')}\n"

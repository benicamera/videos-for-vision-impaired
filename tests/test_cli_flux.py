import json
import subprocess
from base64 import b64decode
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner, Result

from vision_assist.cli import app
from vision_assist.conditions.registry import CONDITIONS


class FakeFlux(ThreadingHTTPServer):
    """A local FLUX that finishes at once and returns its input unchanged."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.submitted: list[tuple[str, dict[str, Any]]] = []
        self.media = b""
        self.submit_status = 200


class Handler(BaseHTTPRequestHandler):
    server: FakeFlux

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.submitted.append((self.path, body))
        self.server.media = b64decode(
            body["images"][0] if "images" in body else body["references"][-1]["base64"]
        )
        self.reply({"id": "1", "polling_url": f"{self.server.url}/poll"}, self.server.submit_status)

    def do_GET(self) -> None:
        if self.path == "/poll":
            self.reply({"status": "Ready", "result": {"sample": f"{self.server.url}/sample"}})
        else:
            self.reply(self.server.media)

    def reply(self, content: dict[str, Any] | bytes, status: int = 200) -> None:
        data = content if isinstance(content, bytes) else json.dumps(content).encode()
        self.send_response(status)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def flux(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeFlux]:
    with FakeFlux() as server:
        Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        monkeypatch.setenv("BFL_API_KEY", "key")
        monkeypatch.setenv("BFL_API_BASE", server.url)
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        yield server
        server.shutdown()


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    path = tmp_path / "photo.png"
    cv2.imwrite(str(path), np.full((32, 48, 3), 120, dtype=np.uint8))
    return path


def make_clip(path: Path, seconds: float = 1, size: str = "128x72") -> Path:
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    command += [f"testsrc2=size={size}:rate=10:duration={seconds}", "-f", "lavfi", "-i"]
    command += [f"sine=duration={seconds}", "-pix_fmt", "yuv420p", "-shortest", str(path)]
    subprocess.run(command, check=True)
    return path


def streams(path: Path) -> dict[str, dict[str, Any]]:
    command = ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path)]
    probed = json.loads(subprocess.run(command, check=True, capture_output=True).stdout)
    return {stream["codec_type"]: stream for stream in probed["streams"]}


def style_images(condition: str) -> list[bytes]:
    return [image.read_bytes() for image in CONDITIONS[condition].style.images]


def enhance(source: Path, *args: str, condition: str = "macular-degeneration") -> Result:
    command = ["enhance", str(source), "-c", condition, "--backend", "bfl", *args]
    return CliRunner().invoke(app, command)


@pytest.mark.parametrize(
    ("condition", "args", "look", "focus"),
    [
        ("cataract", [], "photo", False),
        ("macular-degeneration", [], "outline", False),
        ("macular-degeneration", ["--look", "outline"], "outline", False),
        ("macular-degeneration", ["--focus"], "outline", True),
    ],
)
def test_image_is_edited_with_the_chosen_prompt(
    flux: FakeFlux, photo: Path, condition: str, args: list[str], look: str, focus: bool
) -> None:
    output = photo.with_name("photo_enh.png")
    result = enhance(photo, "-s", "0.9", *args, condition=condition)

    assert result.exit_code == 0
    assert result.stdout == f"{output}\n"
    chosen = CONDITIONS[condition]
    prompt = chosen.style.prompt_for_image(chosen.enhancement_prompts(0.9, focus=focus)[look])
    ((endpoint, body),) = flux.submitted
    assert endpoint == "/v1/flux-3.1-image"
    assert body["prompt"] == prompt
    assert [b64decode(image) for image in body["images"][1:]] == style_images(condition)
    image = cv2.imread(str(output))
    assert image is not None
    assert image.shape == (32, 48, 3)
    report = json.loads(photo.with_name("photo_enh.png.report.json").read_text())
    assert report["backend"] == "bfl"
    assert (report["look"], report["focus"], report["prompt"]) == (look, focus, prompt)
    assert report["style_images"] == [image.name for image in chosen.style.images]
    assert "not a medical device" in report["disclaimer"]


@pytest.mark.parametrize("suffix", [".mp4", ".mov", ".mkv"])
def test_clip_is_edited_and_keeps_its_length_and_audio(
    flux: FakeFlux, tmp_path: Path, suffix: str
) -> None:
    clip = make_clip(tmp_path / f"clip{suffix}")
    output = clip.with_name(f"out{suffix}")
    result = enhance(clip, "-o", str(output))

    assert result.exit_code == 0, result.stderr
    ((endpoint, body),) = flux.submitted
    assert endpoint == "/v1/flux-3.1-video"
    condition = CONDITIONS["macular-degeneration"]
    prompt = condition.style.prompt_for_clip(condition.enhancement_prompts(0.5)["outline"])
    assert body["prompt"] == prompt
    *styles, video = body["references"]
    assert [style["type"] for style in styles] == ["image"] * 3
    assert [b64decode(style["base64"]) for style in styles] == style_images(condition.name)
    assert video["type"] == "video"
    before, after = streams(clip), streams(output)
    assert after["audio"]["codec_name"] == before["audio"]["codec_name"]
    for key in ("width", "height", "nb_read_frames"):
        assert after["video"][key] == before["video"][key]


@pytest.mark.parametrize(
    ("seconds", "size", "duration", "aspect_ratio"),
    [(1, "128x72", 5, "16:9"), (5, "72x128", 5, "9:16"), (6.5, "100x98", 7, "1:1")],
)
def test_upload_fills_whole_seconds_that_flux_accepts(
    flux: FakeFlux, tmp_path: Path, seconds: float, size: str, duration: int, aspect_ratio: str
) -> None:
    clip = make_clip(tmp_path / "clip.mp4", seconds, size)
    result = enhance(clip)

    assert result.exit_code == 0, result.stderr
    ((_, body),) = flux.submitted
    assert (body["duration"], body["aspect_ratio"]) == (duration, aspect_ratio)
    upload = tmp_path / "upload.mp4"
    upload.write_bytes(flux.media)
    assert int(streams(upload)["video"]["nb_read_frames"]) == duration * 10
    output = streams(tmp_path / "clip_enh.mp4")["video"]
    assert output["nb_read_frames"] == streams(clip)["video"]["nb_read_frames"]


def test_upload_is_a_720p_mp4_without_the_audio(flux: FakeFlux, tmp_path: Path) -> None:
    enhance(make_clip(tmp_path / "clip.mov", size="1920x1080"))
    upload = tmp_path / "upload.mp4"
    upload.write_bytes(flux.media)
    assert streams(upload).keys() == {"video"}
    assert (streams(upload)["video"]["width"], streams(upload)["video"]["height"]) == (1280, 720)


def test_dry_run_needs_no_key_and_sends_nothing(
    flux: FakeFlux, photo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("BFL_API_KEY")
    clip = make_clip(photo.with_name("clip.mp4"), seconds=2)
    before = set(photo.parent.iterdir())

    image = enhance(photo, "--dry-run")
    assert image.exit_code == 0
    assert "1 image" in image.stdout
    assert "cost unknown" in image.stdout
    video = enhance(clip, "--dry-run", "--rate", "5")
    assert "1 segment, 2 s of video billed as 5 s, about 25 credits" in video.stdout

    assert flux.submitted == []
    assert set(photo.parent.iterdir()) == before


@pytest.mark.parametrize(
    ("seconds", "args"), [(2, ["--max-seconds", "4"]), (16, []), (16, ["--dry-run"])]
)
def test_too_long_clip_is_refused_before_paying(
    flux: FakeFlux, tmp_path: Path, seconds: float, args: list[str]
) -> None:
    assert enhance(make_clip(tmp_path / "clip.mp4", seconds), *args).exit_code == 2
    assert flux.submitted == []


@pytest.mark.parametrize(
    ("args", "exit_code"),
    [(["--look", "outline"], 2), (["-s", "2"], 2), (["-o", "folder.png"], 4)],
)
def test_bad_request_is_refused_before_paying(
    flux: FakeFlux, photo: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], exit_code: int
) -> None:
    monkeypatch.chdir(photo.parent)
    Path("folder.png").mkdir()
    result = enhance(photo, *args, condition="cataract")
    assert result.exit_code == exit_code
    assert result.stderr.startswith("Error: ")
    assert flux.submitted == []


def test_missing_key(flux: FakeFlux, photo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BFL_API_KEY")
    assert enhance(photo).exit_code == 2


def test_refused_request_leaves_no_file(flux: FakeFlux, photo: Path) -> None:
    flux.submit_status = 402
    assert enhance(photo).exit_code == 3
    assert list(photo.parent.iterdir()) == [photo]


@pytest.mark.parametrize("args", [["--focus"], ["--dry-run"], ["--look", "outline"]])
def test_flux_options_are_refused_without_flux(
    flux: FakeFlux, photo: Path, args: list[str]
) -> None:
    result = CliRunner().invoke(app, ["enhance", str(photo), "-c", "cataract", *args])
    assert result.exit_code == 2
    assert list(photo.parent.iterdir()) == [photo]


def test_flux_is_never_used_unless_asked_for(flux: FakeFlux, photo: Path) -> None:
    for command in ("simulate", "enhance"):
        assert CliRunner().invoke(app, [command, str(photo), "-c", "cataract"]).exit_code == 0
    assert flux.submitted == []


def test_the_removed_photo_look_is_refused(flux: FakeFlux, photo: Path) -> None:
    result = enhance(photo, "--look", "photo")

    assert result.exit_code == 2
    assert "outline" in result.stderr
    assert not flux.submitted

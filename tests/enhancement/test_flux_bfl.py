import json
import logging
import time
from base64 import b64decode
from collections.abc import Callable, Iterator
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest

from vision_assist.core.errors import BackendError, MediaError, UserError
from vision_assist.enhancement.flux_bfl import FluxBackend
from vision_assist.frames import Frame

KEY = "secret-key"
SUBMIT = "https://api.bfl.ai/v1/flux-3.1-video"
SUBMIT_IMAGE = "https://api.bfl.ai/v1/flux-3.1-image"
POLL = "https://api.us2.bfl.ai/v1/get_result?id=task-1"
SAMPLE = "https://delivery.us2.bfl.ai/result?sig=signed-secret"

ACCEPTED = httpx.Response(200, json={"id": "task-1", "polling_url": POLL, "cost": 12.5})
READY = httpx.Response(200, json={"status": "Ready", "result": {"sample": SAMPLE}})
EDITED = httpx.Response(200, content=b"edited mp4")

Reply = httpx.Response | httpx.TransportError


def status(name: str, code: int = 200, **fields: object) -> httpx.Response:
    return httpx.Response(code, json={"status": name, "result": None, **fields})


class FakeFlux:
    """Replays the scripted replies of each step. The last reply of a step repeats."""

    def __init__(self) -> None:
        self.submit: list[Reply] = [ACCEPTED]
        self.poll: list[Reply] = [READY]
        self.download: list[Reply] = [EDITED]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        replies = {
            SUBMIT: self.submit,
            SUBMIT_IMAGE: self.submit,
            POLL: self.poll,
            SAMPLE: self.download,
        }[str(request.url)]
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(reply, httpx.TransportError):
            raise reply
        return reply

    def count(self, url: str) -> int:
        return sum(request.url == url for request in self.requests)


@pytest.fixture
def slept(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The waits so far. They advance a fake clock instead of taking time."""
    waits: list[float] = []
    monkeypatch.setattr(time, "sleep", waits.append)
    monkeypatch.setattr(time, "monotonic", lambda: sum(waits))
    return waits


@pytest.fixture
def flux(monkeypatch: pytest.MonkeyPatch, slept: list[float]) -> FakeFlux:
    monkeypatch.setenv("BFL_API_KEY", KEY)
    monkeypatch.delenv("BFL_API_BASE", raising=False)
    return FakeFlux()


@pytest.fixture
def backend(flux: FakeFlux) -> Iterator[FluxBackend]:
    with FluxBackend(httpx.MockTransport(flux)) as backend:
        yield backend


@pytest.fixture
def edit(backend: FluxBackend, tmp_path: Path) -> Callable[[], bytes]:
    """Edit a clip and return the bytes of the output file."""
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"source mp4")
    style = tmp_path / "style.jpg"
    style.write_bytes(b"style jpg")
    return lambda: backend.enhance_clip(
        clip, "Brighten.", [style], seconds=5, aspect_ratio="16:9", out=tmp_path / "out.mp4"
    ).read_bytes()


def solid(red: int, green: int, blue: int) -> Frame:
    return np.full((32, 48, 3), (red, green, blue), dtype=np.uint8)


def test_image_round_trip(backend: FluxBackend, flux: FakeFlux) -> None:
    edited = solid(10, 60, 220)
    png = cv2.imencode(".png", cv2.cvtColor(edited, cv2.COLOR_RGB2BGR))[1].tobytes()
    flux.download = [httpx.Response(200, content=png)]

    assert np.array_equal(backend.enhance_image(solid(200, 100, 20), "Brighten."), edited)

    assert flux.requests[0].url == SUBMIT_IMAGE
    body = json.loads(flux.requests[0].content)
    (image,) = body.pop("images")
    assert body == {
        "prompt": "Brighten.",
        "resolution": "match_first_image",
        "aspect_ratio": "match_first_image",
        "output_format": "png",
    }
    sent = cv2.imdecode(np.frombuffer(b64decode(image), np.uint8), cv2.IMREAD_COLOR_RGB)
    assert sent is not None
    assert np.abs(sent.astype(int) - solid(200, 100, 20)).max() <= 3


def test_unreadable_image_result(backend: FluxBackend) -> None:
    with pytest.raises(BackendError):
        backend.enhance_image(solid(0, 0, 0), "Brighten.")


def test_clip_round_trip(edit: Callable[[], bytes], flux: FakeFlux) -> None:
    assert edit() == b"edited mp4"
    body = json.loads(flux.requests[0].content)
    sent = [(item["type"], b64decode(item["base64"])) for item in body.pop("references")]
    assert sent == [("image", b"style jpg"), ("video", b"source mp4")]
    assert body == {
        "prompt": "Brighten.",
        "duration": 5,
        "aspect_ratio": "16:9",
        "resolution": "hd",
        "mode": "quality",
    }


def test_key_goes_to_the_api_but_not_to_the_download(
    edit: Callable[[], bytes], flux: FakeFlux
) -> None:
    edit()
    keys = {str(request.url): request.headers.get("x-key") for request in flux.requests}
    assert keys == {SUBMIT: KEY, POLL: KEY, SAMPLE: None}


def test_base_url_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BFL_API_KEY", KEY)
    monkeypatch.setenv("BFL_API_BASE", "https://api.us.bfl.ai")
    urls: list[str] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(402)

    with FluxBackend(httpx.MockTransport(refuse)) as backend, pytest.raises(BackendError):
        backend.enhance_image(solid(0, 0, 0), "Brighten.")
    assert urls == ["https://api.us.bfl.ai/v1/flux-3.1-image"]


@pytest.mark.parametrize(
    "replies",
    [
        [status("Pending"), status("Reasoning"), status("Generating"), status("Brand New")],
        [httpx.Response(503, headers={"retry-after": "7"}, text="busy")],
        [httpx.Response(429)],
        [httpx.ReadTimeout("slow")],
    ],
    ids=["unfinished", "503", "429", "transport"],
)
def test_polling_continues_until_ready(
    edit: Callable[[], bytes], flux: FakeFlux, replies: list[Reply]
) -> None:
    flux.poll = [*replies, READY]
    assert edit() == b"edited mp4"
    assert flux.count(SUBMIT) == 1
    assert flux.count(POLL) == len(replies) + 1


@pytest.mark.parametrize(("header", "waited"), [("20", 20), ("86400", 60)])
def test_polling_honours_retry_after_up_to_a_cap(
    edit: Callable[[], bytes], flux: FakeFlux, slept: list[float], header: str, waited: float
) -> None:
    flux.poll = [httpx.Response(503, headers={"retry-after": header}), READY]
    edit()
    assert slept == [waited]


@pytest.mark.parametrize("code", [200, 503])
@pytest.mark.parametrize(
    "name", ["Error", "Failed", "Request Moderated", "Content Moderated", "Task not found"]
)
def test_failed_task_stops_with_its_details(
    edit: Callable[[], bytes], flux: FakeFlux, name: str, code: int
) -> None:
    flux.poll = [status(name, code, details={"Moderation Reasons": ["Violence"]})]
    with pytest.raises(BackendError, match=f"{name}.*Violence"):
        edit()
    assert flux.count(POLL) == 1


@pytest.mark.parametrize(
    ("step", "reply"),
    [
        ("submit", httpx.Response(200, text="<html>")),
        ("submit", httpx.Response(402, json={"detail": "Insufficient credits"})),
        ("poll", httpx.Response(200, text="<html>")),
        ("poll", httpx.Response(404)),
        ("poll", status("Ready")),
        ("download", httpx.Response(403, text=f"expired: {SAMPLE}")),
        ("download", httpx.Response(500)),
        ("download", httpx.ConnectError("down")),
    ],
)
def test_failure_leaves_no_file_and_no_secret(
    edit: Callable[[], bytes], flux: FakeFlux, tmp_path: Path, step: str, reply: Reply
) -> None:
    setattr(flux, step, [reply])
    with pytest.raises(BackendError) as caught:
        edit()
    assert caught.value.exit_code == 3
    assert KEY not in str(caught.value)
    assert "signed-secret" not in str(caught.value)
    assert {path.name for path in tmp_path.iterdir()} == {"clip.mp4", "style.jpg"}


def test_rejected_input_gives_one_short_line(edit: Callable[[], bytes], flux: FakeFlux) -> None:
    error = {"msg": "Clip is\ntoo long", "input": "A" * 1_000_000}
    flux.submit = [httpx.Response(422, text=json.dumps({"detail": [error]}, indent=2))]
    with pytest.raises(BackendError, match="422.*too long") as caught:
        edit()
    assert "\n" not in str(caught.value)
    assert len(str(caught.value)) < 500


@pytest.mark.parametrize("code", [429, 503])
def test_busy_submit_is_repeated(edit: Callable[[], bytes], flux: FakeFlux, code: int) -> None:
    flux.submit = [httpx.Response(code), ACCEPTED]
    assert edit() == b"edited mp4"
    assert flux.count(SUBMIT) == 2


def test_busy_submit_gives_up(edit: Callable[[], bytes], flux: FakeFlux) -> None:
    flux.submit = [httpx.Response(429)]
    with pytest.raises(BackendError, match="429"):
        edit()
    assert 1 < flux.count(SUBMIT) < 10


@pytest.mark.parametrize("reply", [httpx.Response(500), httpx.ReadTimeout("slow")])
def test_submit_that_may_have_been_charged_is_sent_once(
    edit: Callable[[], bytes], flux: FakeFlux, reply: Reply
) -> None:
    flux.submit = [reply, ACCEPTED]
    with pytest.raises(BackendError):
        edit()
    assert flux.count(SUBMIT) == 1


@pytest.mark.parametrize(
    "reply", [httpx.ReadError("reset"), httpx.Response(429), httpx.Response(502)]
)
def test_download_is_repeated(edit: Callable[[], bytes], flux: FakeFlux, reply: Reply) -> None:
    flux.download = [reply, EDITED]
    assert edit() == b"edited mp4"
    assert flux.count(SUBMIT) == 1


def test_task_that_never_finishes_times_out(
    edit: Callable[[], bytes], flux: FakeFlux, slept: list[float]
) -> None:
    flux.poll = [status("Pending")]
    with pytest.raises(BackendError, match="task-1"):
        edit()
    assert 15 * 60 <= sum(slept) < 16 * 60


@pytest.mark.parametrize("key", [None, "", " "])
def test_missing_key(monkeypatch: pytest.MonkeyPatch, key: str | None) -> None:
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    if key is not None:
        monkeypatch.setenv("BFL_API_KEY", key)
    with pytest.raises(UserError):
        FluxBackend()


@pytest.mark.parametrize(("clip", "out"), [("missing.mp4", "out.mp4"), ("clip.mp4", "gone/o.mp4")])
def test_bad_path_costs_nothing(
    backend: FluxBackend, flux: FakeFlux, tmp_path: Path, clip: str, out: str
) -> None:
    (tmp_path / "clip.mp4").touch()
    with pytest.raises(MediaError):
        backend.enhance_clip(
            tmp_path / clip, "Brighten.", seconds=5, aspect_ratio="16:9", out=tmp_path / out
        )
    assert flux.requests == []


def test_log_has_the_task_and_its_cost_but_no_secret(
    edit: Callable[[], bytes], flux: FakeFlux, caplog: pytest.LogCaptureFixture
) -> None:
    flux.poll = [httpx.ConnectError(f"{KEY} {SAMPLE}"), READY]
    with caplog.at_level(logging.DEBUG, logger="vision_assist"):
        edit()
    text = "\n".join(
        record.getMessage() for record in caplog.records if record.name.startswith("vision_assist")
    )
    assert "task-1" in text
    assert "12.5" in text
    assert KEY not in text
    assert "signed-secret" not in text

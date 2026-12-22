"""Client for the FLUX image and video edit endpoints of the BFL API. Every call is paid."""

import json
import logging
import os
import random
import time
from base64 import b64encode
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Annotated, Self, TypeVar

import httpx
from pydantic import BaseModel, Field, JsonValue, ValidationError

from vision_assist.core.errors import BackendError, MediaError, UserError
from vision_assist.core.media import atomic_path, decode_image, encode_image
from vision_assist.frames import Frame

_log = logging.getLogger(__name__)

_FAILED = {"Error", "Failed", "Request Moderated", "Content Moderated", "Task not found"}
_ATTEMPTS = 5
_POLL_SECONDS = 3.0
_MAX_WAIT_SECONDS = 60.0
_DEADLINE_SECONDS = 15 * 60
# A submit that times out may still be charged, so give a large upload time to be answered.
_HTTP_TIMEOUT_SECONDS = 120

_Url = Annotated[str, Field(pattern=r"^https?://")]


class _Task(BaseModel):
    id: str
    polling_url: _Url
    cost: float | None = None


class _Progress(BaseModel):
    status: str
    details: JsonValue = None


class _Result(BaseModel):
    sample: _Url


class _Ready(BaseModel):
    result: _Result


_Reply = TypeVar("_Reply", bound=BaseModel)


class FluxBackend:
    """Edits stills and clips with FLUX. Reads `BFL_API_KEY` and, if set, `BFL_API_BASE`."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        key = os.environ.get("BFL_API_KEY", "").strip()
        if not key:
            raise UserError("BFL_API_KEY is not set")
        # Not a client default: the signed download URL must not receive the key.
        self._auth = {"x-key": key}
        self._client = httpx.Client(
            base_url=os.environ.get("BFL_API_BASE") or "https://api.bfl.ai",
            timeout=_HTTP_TIMEOUT_SECONDS,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def enhance_image(self, image: Frame, prompt: str, styles: Sequence[Path] = ()) -> Frame:
        """Return `image` edited by `prompt`. The size may differ: FLUX returns 0.25 to 16.82 MP.

        The prompt can refer to `image` as "image 1" and to `styles` from "image 2" on.
        """
        jpeg = encode_image(image, ".jpg")
        if jpeg is None:
            raise MediaError("cannot encode the image as JPEG")
        body: dict[str, JsonValue] = {
            "prompt": prompt,
            "images": [b64encode(jpeg).decode(), *map(_read_base64, styles)],
            "resolution": "match_first_image",
            "aspect_ratio": "match_first_image",
            "output_format": "png",
        }
        result = decode_image(self._run("/v1/flux-3.1-image", body))
        if result is None:
            raise _failure("FLUX returned an unreadable image")
        return result

    def enhance_clip(
        self,
        clip: Path,
        prompt: str,
        styles: Sequence[Path] = (),
        *,
        seconds: int,
        aspect_ratio: str,
        out: Path,
    ) -> Path:
        """Write `seconds` of `clip`, edited by `prompt`, to `out` and return `out`.

        `clip` is an mp4 of at most 50 MB, and `seconds` is 5 to 20. The output has 24 fps and
        about 720p. The prompt can refer to `clip` as "video 1" and to `styles` from "image 1" on.
        """
        references: list[JsonValue] = [
            {"type": "image", "base64": _read_base64(style)} for style in styles
        ]
        references.append({"type": "video", "base64": _read_base64(clip)})
        body: dict[str, JsonValue] = {
            "prompt": prompt,
            "references": references,
            "duration": seconds,
            "aspect_ratio": aspect_ratio,
            "resolution": "hd",
            "mode": "quality",
        }
        with atomic_path(out) as temp:
            temp.touch()  # Fail on an unwritable path before the request is paid for.
            temp.write_bytes(self._run("/v1/flux-3.1-video", body))
        return out

    def _run(self, endpoint: str, body: dict[str, JsonValue]) -> bytes:
        task = self._submit(endpoint, body)
        _log.info("FLUX task %s submitted, cost in credits: %s", task.id, task.cost)
        return self._download(task, self._wait(task))

    def _submit(self, endpoint: str, body: dict[str, JsonValue]) -> _Task:
        # Any other failure may hide an accepted task, and a second submit would be charged too.
        response = _retry(
            lambda: self._client.post(endpoint, json=body, headers=self._auth),
            lambda reply: reply is not None and reply.status_code in (429, 503),
            "FLUX did not answer the request, which may still be charged",
        )
        if not response.is_success:
            raise _failure(f"FLUX refused the request: HTTP {response.status_code} {response.text}")
        task = _parse(_Task, response)
        if task is None:
            raise _failure("FLUX accepted the request but sent an unexpected reply")
        return task

    def _wait(self, task: _Task) -> str:
        """Poll until the task is done and return the signed URL of its result."""
        deadline = time.monotonic() + _DEADLINE_SECONDS
        while time.monotonic() < deadline:
            delay = _POLL_SECONDS
            try:
                response = self._client.get(task.polling_url, headers=self._auth)
            except httpx.RequestError as error:
                _log.warning("FLUX task %s: poll failed: %s", task.id, type(error).__name__)
            else:
                # The status comes first, because a failed task can arrive as HTTP 503.
                progress = _parse(_Progress, response)
                if progress is None and not _is_temporary(response):
                    raise _failure(
                        f"FLUX task {task.id}: unexpected reply, HTTP {response.status_code}"
                    )
                if progress and progress.status == "Ready":
                    ready = _parse(_Ready, response)
                    if ready is None:
                        raise _failure(f"FLUX task {task.id} is ready but has no result URL")
                    return ready.result.sample
                if progress and progress.status in _FAILED:
                    details = json.dumps(progress.details) if progress.details else ""
                    raise _failure(f"FLUX task {task.id}: {progress.status} {details}")
                delay = _retry_after(response, delay)
            time.sleep(delay)
        raise _failure(f"FLUX task {task.id} was not ready after {_DEADLINE_SECONDS // 60} minutes")

    def _download(self, task: _Task, url: str) -> bytes:
        failure = f"cannot download the result of FLUX task {task.id}"
        response = _retry(
            lambda: self._client.get(url),
            lambda reply: reply is None or _is_temporary(reply),
            failure,
        )
        if not response.is_success:
            # The body is left out, because a storage error can quote the signed URL.
            raise _failure(f"{failure}: HTTP {response.status_code}")
        return response.content


def _read_base64(path: Path) -> str:
    try:
        return b64encode(path.read_bytes()).decode()
    except OSError as error:
        raise MediaError(f"cannot read {path}: {error.strerror}") from error


def _retry(
    send: Callable[[], httpx.Response],
    should_retry: Callable[[httpx.Response | None], bool],
    failure: str,
) -> httpx.Response:
    """Return the last reply. `should_retry` gets None when there was no reply."""
    attempt = 1
    while True:
        delay = 2 ** (attempt - 1) * random.uniform(1, 1.5)
        try:
            response = send()
        except httpx.RequestError as error:
            if attempt == _ATTEMPTS or not should_retry(None):
                raise _failure(f"{failure}: {type(error).__name__}") from error
        else:
            if attempt == _ATTEMPTS or not should_retry(response):
                return response
            delay = _retry_after(response, delay)
        time.sleep(delay)
        attempt += 1


def _is_temporary(response: httpx.Response) -> bool:
    return response.status_code == 429 or response.status_code >= 500


def _retry_after(response: httpx.Response, default: float) -> float:
    """Return the wait that the server asks for, within bounds, or `default` if it is longer."""
    value = response.headers.get("retry-after", "")
    return max(default, min(float(value), _MAX_WAIT_SECONDS)) if value.isdecimal() else default


def _parse(model: type[_Reply], response: httpx.Response) -> _Reply | None:
    try:
        return model.model_validate_json(response.content)
    except ValidationError:
        return None


def _failure(message: str) -> BackendError:
    """Return an error of one short line. A 422 reply can quote the whole base64 input."""
    return BackendError(" ".join(message[:400].split()))

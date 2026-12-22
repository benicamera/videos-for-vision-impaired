# FLUX / BFL API integration

> Source: https://docs.bfl.ai (read 2026-12-22). Re-verify against the live docs before implementing. If this file and the docs disagree, the docs win; then fix this file. The full index is at https://docs.bfl.ai/llms.txt, and any page can be fetched as Markdown by appending `.md`.

## Models and endpoints used

| Use | Endpoint | Notes |
|---|---|---|
| Video edit (not used) | `POST https://api.bfl.ai/v1/flux-tools/video-edit-v1` | FLUX Video Edit [fast]. Body: `video` (URL or base64 mp4, ≤ 15 s, ≤ 50 MiB, each side ≥ 160 px, ≥ 17 frames at 24 fps), `prompt` (1–4096 chars), `safety_tolerance` (0–4, default 2). Nothing else is accepted (`seed`, `mode`, `duration`, `resolution`, `aspect_ratio` return 422). Length, aspect ratio, and audio follow the source; output is 24 fps; sources above 720p are downscaled to 720p. |
| **Video edit** | `POST https://api.bfl.ai/v1/flux-3.1-video` | FLUX 3.1 Video. `prompt`; `references` (1–8 items of `{type: image\|video\|audio, url}` or `base64` instead of `url`; video ≤ 50 MB with the first 20 s used); `start_frame` (single image, cannot be combined with `references`); `mode` `quality` (default) \| `fast`; `duration` 5–20 whole seconds or `"auto"`; `resolution` `hd`\|`fhd`\|`qhd`\|`uhd`; `aspect_ratio` (`auto` or one of 8); `safety_tolerance` 0–4; `webhook_url` / `webhook_secret`. Output is MP4, 24 fps, with synchronized audio. Refer to clips in the prompt as "video 1", to images as "image 1", and so on. We send the style images, then the clip, with `mode` `quality`, `resolution` `hd`, the nearest `aspect_ratio`, and whole seconds. |
| Video upscale | FLUX Video Upscale (`flux_tools/flux_video_upscale`) | Optional post-step to regain 1080p, 2K or 4K after the 720p edit. Priced per output megapixel-second. |
| **Image edit** | `POST https://api.bfl.ai/v1/flux-3.1-image` | FLUX 3.1 Image. We send `prompt`, `images` (the source as base64 JPEG, then the style images; the API takes up to 10 images of ≤ 20 MB, as URL or base64), `resolution` and `aspect_ratio` `"match_first_image"`, and `output_format` `"png"`. The output has 0.25 to 16.82 megapixels, so its size can differ from the source. |

`FluxBackend` uses the two endpoints in bold. FLUX 3.1 is not hosted in the EU, so every edit fails with `BFL_API_BASE=https://api.eu.bfl.ai`. Use the default or `https://api.us.bfl.ai`.

Older models (FLUX.1 Kontext, FLUX1.1 [pro]) are legacy. Prefer the models above.

## Auth, async flow, expiry

- Auth: header `x-key: $BFL_API_KEY` (env var only) on submit and poll. **Never send the key to the download URL.**
- Submit → JSON with `id` and `polling_url` (omitted when `webhook_url` is used) → `GET polling_url` until done.
- Statuses: `Pending`, `Reasoning`, `Generating` (keep polling); `Ready` (download `result.sample`); `Request Moderated`, `Content Moderated` (blocked, not charged); `Error`, `Failed`, and `Task not found` (stop). An unknown status keeps polling, so that a new status does not abandon a paid task.
- **Always check `status` in the JSON body.** Failed tasks can return HTTP 503.
- `result.sample` is a signed URL that expires about **1 hour** after completion, so download it immediately and never store the URL.
- Shared HTTP errors: 402 (credits), 422 (validation), 429 (rate limit).
- The base URL is configurable (`BFL_API_BASE`) for regional endpoints.
- `api.bfl.ai` hands tasks to regional hosts that differ per request. In a trial, the polling URL was on `api.us10.bfl.ai` and then on `api.isr.bfl.ai`, with the results on a matching `delivery.*` host. `api.bfl.ai` itself answered `Task not found` for such a task. A firewall must allow `*.bfl.ai`. If it does not, a paid result can be lost.
- The `cost` in the submit reply is not always what is charged. In the same trial it said 21 credits per image, but the balance fell by 2.25 per image.

What `FluxBackend` repeats after a failure:

| Step | Repeated on | Limit |
|---|---|---|
| Submit | 429 and 503 only. After any other failure the task may exist, and a second submit would be charged too | 5 attempts, exponential backoff with jitter |
| Poll | connection errors, 429, and 5xx without a `status`, always on the same URL | 15 minutes in total |
| Download | connection errors, 429, and 5xx | 5 attempts, exponential backoff with jitter |

A numeric `Retry-After` header sets a longer wait, up to 60 seconds.

## Pricing and cost control

- Video is billed **per second of output** (credits, 1 credit = $0.01). 3.1 Video rates vary by `mode`, by whether `references` are used (video edits count as reference-to-video), and by resolution class. Exact rates are on https://docs.bfl.ai/quick_start/pricing and change over time, and launch discounts apply. Never hard-code prices, and read them from config or the pricing page.
- Moderated and failed requests are not charged. With `duration: "auto"`, up to 20 s is reserved at submit and settled to the actual length.
- `vfvi enhance --backend bfl --dry-run` prints the segment count, the seconds, and an estimate from `--rate`, without calling the API. `--max-seconds` is a hard cap.

## Prompting rules

1. **No negative prompts.** Describe what the result should look like and what must stay unchanged ("keep the camera, framing, timing, faces and any on-screen text exactly as in the source").
2. Edit prompts say *what changes* and *what is kept*. Reference the clip as "video 1" in the 3.1 endpoint.
3. Name the visual properties wanted (contrast, edge definition, hues, glare handling) rather than the condition's name alone.
4. Quote on-screen text that must be preserved.
5. Hex colours as `#RRGGBB` with a name, if specific palettes are needed.

## Use from Python

> **Every call costs money.** The library has no spending cap and no dry run. The CLI has both (see `docs/cli.md`).

```python
from pathlib import Path

from vision_assist.conditions.registry import CONDITIONS
from vision_assist.core.media import read_image, write_image
from vision_assist.enhancement.flux_bfl import FluxBackend

condition = CONDITIONS["macular-degeneration"]
prompt = condition.enhancement_prompts(severity=0.6)["outline"]
style = condition.style

with FluxBackend() as flux:  # reads BFL_API_KEY
    photo = read_image(Path("photo.jpg"))
    edited = flux.enhance_image(photo, style.prompt_for_image(prompt), style.images)
    write_image(Path("out.png"), edited)
    flux.enhance_clip(
        Path("clip.mp4"),
        style.prompt_for_clip(prompt),
        style.images,
        seconds=5,
        aspect_ratio="16:9",
        out=Path("out.mp4"),
    )
```

To remove distractions and zoom in on the action as well, use `enhancement_prompts(severity=0.6, focus=True)`. To do only that, pass `FOCUS_PROMPT` from `vision_assist.enhancement.prompts`.

`FluxBackend` logs each task id and its cost in credits at INFO level, under `vision_assist`. Do not turn on INFO logs for `httpx`. That library logs every URL, and the signed download URL is one of them.

## Backend contract

`FluxBackend` in `enhancement/flux_bfl.py`:

- Submits the image or clip as base64, polls, and downloads the result at once. It writes a clip only when the download is complete.
- Raises `BackendError` for every API failure. The message never contains the key or the signed URL.
- Never logs headers, the key, or the signed URL.
- Leaves the limits on clips to the API, which answers 422.

Planned:

- The `EnhancementBackend` protocol (see `docs/architecture.md`), and bounded concurrency (default 4).
- A check of duration and frame count against the source segment.
- Report fields: endpoint, model, prompt, request ids, latency, billed seconds.
- A cache with key = sha256(segment bytes + prompt + endpoint + params).

## Testing

- The BFL client is tested against an `httpx.MockTransport` that replays response shapes: submit, pending, ready, moderated, 422, 429, and 503-with-error-body.
- Planned: `FakeBackend` (a deterministic local transform of the segment) for tests of the CLI.
- Planned: an optional `@pytest.mark.live` test runs only with `BFL_API_KEY` set and `-m live`. It is excluded from CI.

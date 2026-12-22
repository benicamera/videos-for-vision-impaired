# FLUX / BFL API integration

> Source: https://docs.bfl.ai (read 2026-12-22). Re-verify against the live docs before implementing. If this file and the docs disagree, the docs win; then fix this file. The full index is at https://docs.bfl.ai/llms.txt, and any page can be fetched as Markdown by appending `.md`.

## Models and endpoints used

| Use | Endpoint | Notes |
|---|---|---|
| **Video edit (default)** | `POST https://api.bfl.ai/v1/flux-tools/video-edit-v1` | FLUX Video Edit [fast]. Body: `video` (URL or base64 mp4, ≤ 15 s, ≤ 50 MiB, each side ≥ 160 px, ≥ 17 frames at 24 fps), `prompt` (1–4096 chars), `safety_tolerance` (0–4, default 2). Nothing else is accepted (`seed`, `mode`, `duration`, `resolution`, `aspect_ratio` return 422). Length, aspect ratio, and audio follow the source; output is 24 fps; sources above 720p are downscaled to 720p. |
| **Video edit / generate (alt)** | `POST https://api.bfl.ai/v1/flux-3.1-video` | FLUX 3.1 Video. `prompt`; `references` (1–8 items of `{type: image\|video\|audio, url}`; video ≤ 50 MB with the first 20 s used); `start_frame` (single image, cannot be combined with `references`); `mode` `quality` (default) \| `fast`; `duration` 5–20 whole seconds or `"auto"`; `resolution` `hd`\|`fhd`\|`qhd`\|`uhd`; `aspect_ratio` (`auto` or one of 8); `safety_tolerance` 0–4; `webhook_url` / `webhook_secret`. Output is MP4, 24 fps, with synchronized audio. Reference clips in the prompt as "video 1", images as "image 1", and so on. |
| Video upscale | FLUX Video Upscale (`flux_tools/flux_video_upscale`) | Optional post-step to regain 1080p, 2K or 4K after the 720p edit. Priced per output megapixel-second. |
| Image edit | FLUX 3 Image / FLUX 3 Image Klein / FLUX.2 | For stills and the keyframe fallback. Check the current page for the request shape. |

Older models (FLUX.1 Kontext, FLUX1.1 [pro]) are legacy. Prefer the models above.

## Auth, async flow, expiry

- Auth: header `x-key: $BFL_API_KEY` (env var only).
- Submit → JSON with `id` and `polling_url` (omitted when `webhook_url` is used) → `GET polling_url` until done.
- Statuses: `Pending`, `Generating` (keep polling); `Ready` (download `result.sample`); `Request Moderated`, `Content Moderated` (blocked, not charged); `Error`; `Task not found`.
- **Always check `status` in the JSON body.** Failed tasks can return HTTP 503.
- `result.sample` is a signed URL that expires about **1 hour** after completion, so download it immediately and never store the URL.
- Shared HTTP errors: 402 (credits), 422 (validation), 429 (rate limit). Back off with jitter on 429 and 5xx. Concurrency is bounded by a semaphore (default 4). The base URL is configurable (`BFL_API_BASE`) for regional endpoints.

## Pricing and cost control

- Video is billed **per second of output** (credits, 1 credit = $0.01). 3.1 Video rates vary by `mode`, by whether `references` are used (video edits count as reference-to-video), and by resolution class. Exact rates are on https://docs.bfl.ai/quick_start/pricing and change over time, and launch discounts apply. Never hard-code prices, and read them from config or the pricing page.
- Moderated and failed requests are not charged. With `duration: "auto"`, up to 20 s is reserved at submit and settled to the actual length.
- `--dry-run` computes segment count and total seconds and prints an estimate from a configurable rate table without calling the API. `--max-seconds` is a hard cap.

## Prompting rules

1. **No negative prompts.** Describe what the result should look like and what must stay unchanged ("keep the camera, framing, timing, faces and any on-screen text exactly as in the source").
2. Edit prompts say *what changes* and *what is kept*. Reference the clip as "video 1" in the 3.1 endpoint.
3. Name the visual properties wanted (contrast, edge definition, hues, glare handling) rather than the condition's name alone.
4. Quote on-screen text that must be preserved.
5. Hex colours as `#RRGGBB` with a name, if specific palettes are needed.

## Backend contract

`enhancement/flux_bfl.py` implements `EnhancementBackend` (see `docs/architecture.md`):

- Uploads a segment (base64 or a signed URL we host), submits, polls, downloads the mp4 immediately, and verifies duration and frame count against the source segment.
- Records in the report: endpoint, model, prompt, request ids, latency, billed seconds.
- Cache key = sha256(segment bytes + prompt + endpoint + params).
- Never logs headers or the API key.

## Testing

- Unit tests use `FakeBackend` (a deterministic local transform of the segment).
- The BFL client is tested against an `httpx.MockTransport` that replays response shapes: submit, pending, ready, moderated, 422, 429, and 503-with-error-body.
- An optional `@pytest.mark.live` test runs only with `BFL_API_KEY` set and `-m live`. It is excluded from CI.

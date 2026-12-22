# FLUX / BFL API integration

> Verify every detail here against the current BFL docs (https://docs.bfl.ai) before implementing. Model names and endpoints change. If this file and the docs disagree, the docs win; then fix this file.

## Models

| Model | Use here |
|---|---|
| FLUX.2 [pro] | default for `enhance`: balanced quality, speed and cost; supports image input / editing |
| FLUX.2 [max] | highest quality, optional via `--model` |
| FLUX.2 [klein] | fastest and cheapest, for previews and iteration |
| FLUX.2 [dev] | open weights, so a possible local backend later |
| FLUX.1 Kontext / Fill | older; Fill is useful for inpainting masks |

There is **no FLUX video model** in the public API at the time of writing, and no "FLUX 3.1". See `docs/decisions/0001-flux-backend-and-video-strategy.md`.

## API pattern

- Auth: header `x-key: $BFL_API_KEY` (env var only).
- Asynchronous: `POST` a generation request → response contains an id and a polling URL → poll until `Ready` → download the result URL promptly (result URLs expire and are not for long-term hosting).
- Image editing: send the source frame as `input_image` (URL or base64, per the current docs) along with `prompt`. Match output size to the input; mind the model's size and multiple-of constraints and resize or pad on the way in/out.
- Respect rate limits: a bounded concurrency semaphore (default 4), exponential backoff with jitter on 429/5xx, and a total timeout per request.
- Regional endpoints exist; make the base URL configurable (`BFL_API_BASE`).

## Prompting rules (from BFL best practices)

1. **No negative prompts.** Describe the desired result instead of "no blur".
2. Natural-language prose, specific, and structured as subject → style → context → lighting → technical.
3. Lighting description strongly affects results; say so explicitly when the condition is light-related (cataract glare).
4. Quote any text that must be rendered or preserved.
5. Hex colours as `#RRGGBB` with a name, if specific palettes are needed.

## Backend contract

`enhancement/flux_bfl.py` implements `EnhancementBackend`:

- Encodes the frame as PNG, submits, polls, downloads, decodes to an RGB `ndarray`, and resizes to the input size if needed.
- Records in the report: model, prompt, seed, request ids, latency, and cost units.
- Cache key = sha256(frame PNG bytes + prompt + model + seed + params).
- Never logs headers or the API key.

## Testing

- Unit tests use `FakeBackend` (e.g. returns a deterministic transform of the frame).
- The BFL client is tested against an `httpx.MockTransport` that replays recorded response shapes, covering submit, poll-pending, ready, 429, 5xx, and moderation.
- An optional `@pytest.mark.live` test runs only with `BFL_API_KEY` set and `-m live`, and it is excluded from CI by default.

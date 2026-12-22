# Architecture

**Implemented:** `simulate` and the classic `enhance` for cataract on images and video. Each reads the frames, applies the condition's filters to each one, then writes the result and its report. Everything marked *planned* below, and every FLUX stage in the diagram (3b, 4b, and 5b), does not exist yet.

## Pipeline

```mermaid
flowchart TD
    IN[/"input (video | image)"/] --> P["1 probe<br/>ffprobe → MediaInfo"]
    P --> D["2 decode<br/>ffmpeg → frames (lazy)<br/>enhance: segment files"]
    D -->|simulate| S["3a simulate<br/>Condition.simulate(frame, severity)"]
    D -->|enhance| G["3b segment<br/>scene cuts → clips ≤ 15 s"]
    G --> E["4b enhance<br/>EnhancementBackend.enhance_clip"]
    E --> T["5b stitch<br/>concat, restore audio, optional upscale"]
    S --> ENC["6 encode<br/>ffmpeg, original audio re-muxed"]
    T --> ENC
    ENC --> R["7 report<br/>JSON sidecar: params, backend, cost"]
    ENC --> OUT[/"output video | image"/]
```

`compare` runs both branches and tiles the results.

## Module layout (under `src/vision_assist/`)

```
cli.py          typer app; validates arguments, no filter logic
frames.py       array types: Frame (sRGB uint8), FloatImage (linear float32)
core/
  media.py      image read and write, atomic file writes
  video.py      video probe, decode, encode via ffmpeg subprocess; ordered multi-threaded frame map
  report.py     run report model + writer
  errors.py     UserError, MediaError and their exit codes
  pipeline.py   planned: orchestrates stages; pure of CLI concerns
  config.py     planned: pydantic models: RunConfig, Severity, paths
conditions/
  base.py       Condition protocol (see below) and the shared disclaimer
  registry.py   name → Condition
  cataract.py
  macular_degeneration.py   planned
simulation/
  filters.py    reusable primitives: blur, contrast, tint, glare, shadow crush, and the inverses of blur and glare; planned: scotoma mask, warp
enhancement/    planned
  backend.py    EnhancementBackend protocol
  flux_bfl.py   BFL API client (async polling)
  fake.py       deterministic test backend
  prompts.py    prompt builders per condition
  segments.py   scene-aware segmentation and stitching
  temporal.py   keyframe fallback: selection + propagation (optical flow / tone curve)
  cache.py      content-hash cache of API results
```

## Key interfaces

```python
class Condition(Protocol):
    name: str  # "cataract"
    description: str
    disclaimer: str

    def simulate(self, frame: Frame, severity: float) -> Frame: ...
    def enhance(self, frame: Frame, severity: float) -> Frame: ...  # classic, non-AI
```

Planned additions, each made when the first caller needs it: a `seed` for `simulate` (AMD distortion), `enhancement_prompt(severity)`, and `enhancement_params(severity)`.

```python
# Planned
class EnhancementBackend(Protocol):
    def enhance_clip(self, clip: Path, prompt: str, *, out: Path) -> Path: ...  # video-native
    def enhance_image(self, image: np.ndarray, prompt: str) -> np.ndarray: ...  # stills / fallback
    def estimate_cost(self, seconds: float, resolution: str) -> Cost: ...
```

- `severity` is a float in `[0, 1]`; each condition documents what 0 and 1 mean.
- Frames are `uint8` RGB `ndarray` of shape `(H, W, 3)`.
- Simulation and classic enhancement filters must be pure functions. Randomness comes only from the explicit `seed`.

## Design principles

1. **Conditions are plugins.** Adding one means adding a file in `conditions/` and registering it. No change to `pipeline.py` or the CLI (the CLI choices come from the registry).
2. **Streaming.** Frames flow through generators; memory stays bounded. `map_frames` filters one frame per CPU core at a time and keeps their order.
3. **Cost-aware.** Billing is per second of output video; `--dry-run` and `--max-seconds` are mandatory. See `docs/enhancement.md`.
4. **Cache everything paid.** Key: hash(frame bytes, prompt, model, params, seed).
5. **Reproducible.** Every run writes a report containing everything needed to reproduce it.

## Errors

- User errors (bad path, unknown condition, missing key): `UserError`, exit code 2, one-line message.
- Files that cannot be read, decoded, encoded, or written: `MediaError`, exit code 4, one-line message.
- Backend failures (planned): retried with backoff for 429/5xx; otherwise `BackendError`, exit code 3.
- Never leave a partial output file: write to a temp name, rename on success.

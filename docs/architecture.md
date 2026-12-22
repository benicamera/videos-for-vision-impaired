# Architecture

## Pipeline

```
input (video|image)
   │
   ▼
[1 probe]      ffprobe → MediaInfo (fps, size, duration, audio streams)
   │
   ▼
[2 decode]     ffmpeg → frames (lazy iterator, never whole video in RAM); for enhance, segment files
   │
   ├── mode=simulate ─► [3a simulate]  Condition.simulate(frame, params) → frame
   │
   └── mode=enhance  ─► [3b segment]   split at scene cuts into ≤15 s clips (cost + API limits)
                         [4b enhance]   EnhancementBackend.enhance_clip(clip, prompt) → clip
                         [5b stitch]    concat segments, restore audio, optional upscale
   │
   ▼
[6 encode]     ffmpeg → output video, original audio re-muxed
   │
   ▼
[7 report]     JSON sidecar: params, backend, model, cost, frame counts
```

`compare` runs both branches and tiles the results.

## Module layout (target, under `src/vision_assist/`)

```
cli/            typer app; thin, no business logic
core/
  media.py      probe, decode, encode (ffmpeg subprocess)
  pipeline.py   orchestrates stages; pure of CLI concerns
  config.py     pydantic models: RunConfig, Severity, paths
  report.py     run report model + writer
conditions/
  base.py       Condition protocol (see below)
  registry.py   name → Condition; entry-point/plugin friendly
  macular_degeneration.py
  cataract.py
simulation/
  filters.py    reusable primitives: blur, contrast, tint, scotoma mask, warp, glare
enhancement/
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
    name: str                      # "cataract"
    def simulate(self, frame: np.ndarray, severity: float, *, seed: int = 0) -> np.ndarray: ...
    def enhancement_prompt(self, severity: float) -> str: ...
    def enhancement_params(self, severity: float) -> dict: ...   # e.g. post-process sharpen/contrast
    disclaimer: str
```

```python
class EnhancementBackend(Protocol):
    def enhance_clip(self, clip: Path, prompt: str, *, out: Path) -> Path: ...      # video-native
    def enhance_image(self, image: np.ndarray, prompt: str) -> np.ndarray: ...     # stills / fallback
    def estimate_cost(self, seconds: float, resolution: str) -> Cost: ...
```

- `severity` is a float in `[0, 1]`; each condition documents what 0 and 1 mean.
- Frames are `uint8` RGB `ndarray` of shape `(H, W, 3)`.
- Simulation filters must be pure functions. Randomness comes only from the explicit `seed`.

## Design principles

1. **Conditions are plugins.** Adding one means adding a file in `conditions/` and registering it. No change to `pipeline.py` or the CLI (the CLI choices come from the registry).
2. **Streaming.** Frames flow through generators; memory stays bounded.
3. **Cost-aware.** Billing is per second of output video; `--dry-run` and `--max-seconds` are mandatory. See `docs/enhancement.md`.
4. **Cache everything paid.** Key: hash(frame bytes, prompt, model, params, seed).
5. **Reproducible.** Every run writes a report containing everything needed to reproduce it.

## Errors

- User errors (bad path, unknown condition, missing key): `UserError`, exit code 2, one-line message.
- Backend failures: retried with backoff for 429/5xx; otherwise `BackendError`, exit code 3.
- Never leave a partial output file: write to a temp name, rename on success.

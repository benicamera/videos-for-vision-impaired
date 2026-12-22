# Architecture

**Implemented:** `simulate` for cataract and macular degeneration, and the classic `enhance` for cataract, on images and video. Both follow the left branch of the diagram (1, 2, 3a, 6, 7), and `enhance` calls `EnhanceableCondition.enhance` in stage 3a. With `--backend bfl`, `enhance` sends one image or one clip of at most 15 s to FLUX (4b). Everything marked *planned* below and the FLUX stages 3b and 5b do not exist yet.

## Pipeline

```mermaid
flowchart TD
    IN[/"input (video | image)"/] --> P["1 probe<br/>ffprobe → MediaInfo"]
    P --> D["2 decode<br/>ffmpeg → frames (lazy)<br/>enhance: segment files"]
    D -->|simulate| S["3a simulate<br/>Condition.simulate(frame, severity)"]
    D -->|enhance| G["3b segment<br/>scene cuts → clips ≤ 15 s"]
    G --> E["4b enhance<br/>FluxBackend.enhance_clip"]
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
  media.py      image read, write, encode and decode, atomic file writes
  video.py      video probe, decode, and encode via ffmpeg subprocesses
  report.py     run report model + writer
  errors.py     UserError, BackendError, MediaError and their exit codes
  pipeline.py   runs a frame transform over a stream in parallel threads; planned: FLUX stages
  config.py     planned: pydantic models: RunConfig, Severity, paths
conditions/
  base.py       condition protocols (see below), and what conditions share: the disclaimer and severity helpers
  registry.py   name → Condition
  cataract.py
  macular_degeneration.py
simulation/
  filters.py    reusable primitives: blur, contrast, tint, glare, shadow crush, the inverses of blur and glare, desaturation, radial mask, blend, warp
enhancement/
  flux_bfl.py   FluxBackend, the BFL API client (submit, poll, download)
  flux_run.py   limits, dry-run text, and file handling for `enhance --backend bfl`
  prompts.py    what prompts share: edit_prompt and FOCUS_PROMPT
  styles.py     Style: the style images of a condition, and the prompt that introduces them
  backend.py    planned: EnhancementBackend protocol
  fake.py       planned: deterministic test backend
  segments.py   planned: scene-aware segmentation and stitching
  temporal.py   planned: keyframe fallback: selection + propagation (optical flow / tone curve)
  cache.py      planned: content-hash cache of API results
```

## Key interfaces

```python
class Condition(Protocol):
    name: str  # "cataract"
    description: str
    disclaimer: str
    style: Style  # sent with every FLUX edit; the images are in conditions/styles/<name>/

    def simulate(self, frame: Frame, severity: float) -> Frame: ...
    def enhancement_prompts(self, severity: float, *, focus: bool = False) -> Mapping[str, str]: ...


class EnhanceableCondition(Condition, Protocol):  # cataract only so far
    def enhance(self, frame: Frame, severity: float) -> Frame: ...  # classic, non-AI


class FluxBackend:  # every call is paid
    def enhance_image(self, image: Frame, prompt: str, styles: Sequence[Path] = ()) -> Frame: ...
    def enhance_clip(
        self,
        clip: Path,
        prompt: str,
        styles: Sequence[Path] = (),
        *,
        seconds: int,
        aspect_ratio: str,
        out: Path,
    ) -> Path: ...
```

Each condition owns its prompts, so that adding a condition needs no edit in `enhancement/`.

Planned additions, each made when the first caller needs it: a `seed` for `simulate` (the AMD distortion uses a constant seed until then), a fixation point for `simulate` (now the frame centre), `enhancement_params(severity)`, and a protocol that `FluxBackend` and the fake backend share:

```python
# Planned
class EnhancementBackend(Protocol):
    def enhance_clip(self, clip: Path, prompt: str, *, out: Path) -> Path: ...  # video-native
    def enhance_image(self, image: Frame, prompt: str) -> Frame: ...  # stills / fallback
    def estimate_cost(self, seconds: float, resolution: str) -> Cost: ...
```

- `severity` is a float in `[0, 1]`; each condition documents what 0 and 1 mean.
- Frames are `uint8` RGB `ndarray` of shape `(H, W, 3)`.
- Simulation and classic enhancement filters must be pure functions. Randomness comes only from an explicit `seed`.

## Design principles

1. **Conditions are plugins.** Adding one means adding a file in `conditions/` and registering it. No change to `pipeline.py` or the CLI (the CLI choices come from the registry).
2. **Streaming.** Frames flow through generators; memory stays bounded. `map_frames` holds at most one more frame than there are CPU threads.
3. **Cost-aware.** Billing is per second of output video; `--dry-run` and `--max-seconds` are mandatory. See `docs/enhancement.md`.
4. **Cache everything paid.** Key: hash(frame bytes, prompt, model, params, seed).
5. **Reproducible.** Every run writes a report containing everything needed to reproduce it.

## Errors

- User errors (bad path, unknown condition, missing key): `UserError`, exit code 2, one-line message.
- Files that cannot be read, decoded, encoded, or written: `MediaError`, exit code 4, one-line message.
- Failures of the FLUX API: `BackendError`, exit code 3, one short line. `docs/flux-integration.md` lists what is retried first.
- Never leave a partial output file: write to a temp name, rename on success.

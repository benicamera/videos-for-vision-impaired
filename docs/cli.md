# CLI specification

Console script: `vfvi` (package `vision_assist`). Built with `typer`.

## Global options

| Flag | Meaning |
|---|---|
| `-v/--verbose` | debug logging to stderr |
| `--version` | print version |

## `vfvi simulate INPUT`

Apply static filters. No network, deterministic.

| Flag | Default | Meaning |
|---|---|---|
| `-c/--condition` | required | `macular-degeneration` \| `cataract` (list comes from the registry) |
| `-s/--severity` | `0.5` | float 0–1 |
| `--seed` | `0` | seed for any noise component |
| `-o/--output` | `<input>_sim.<ext>` | output path |
| `--gaze X,Y` | centre | normalised fixation point (macular scotoma is gaze-anchored) |

## `vfvi enhance INPUT`

Restyle with FLUX for the given condition.

| Flag | Default | Meaning |
|---|---|---|
| `-c/--condition` | required | as above |
| `-s/--severity` | `0.5` | tunes prompt and post-processing |
| `--model` | `video-edit` | `video-edit` (FLUX Video Edit) \| `flux-3.1-video` for video; image model for stills (see `docs/flux-integration.md`) |
| `--segment-seconds` | `auto` | max segment length (scene-aware, ≤ 15 s) |
| `--max-seconds` | `60` | hard cap on seconds of video sent to the paid API per run |
| `--mode` | `full` | `full` (video-native) \| `preview` (keyframe fallback, cheaper) |
| `--upscale` | off | run FLUX Video Upscale on the result (output of video edit is ≤ 720p) |
| `--dry-run` | off | print segment count, seconds and cost estimate, call nothing |
| `--backend` | `bfl` | `bfl` \| `fake` (fake is for tests/demo) |
| `--prompt-extra` | none | appended to the generated prompt |
| `--no-cache` | off | ignore the on-disk cache |
| `-o/--output` | `<input>_enh.<ext>` | output path |

Reads `BFL_API_KEY` from the environment. If it is missing, exit 2.

## `vfvi compare INPUT`

Builds a grid video: original | simulated original | enhanced | simulated enhanced (simulating what the viewer sees after enhancement is the real success test). Accepts the union of `simulate` and `enhance` flags. Output defaults to `<input>_compare.<ext>`.

## `vfvi conditions`

List registered conditions with a one-line description and parameter docs.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 2 | user error (bad args, missing file or key) |
| 3 | backend/API failure |
| 4 | ffmpeg/IO failure |

## Output conventions

- Progress goes to stderr; only the final output path goes to stdout, so the command can be scripted.
- Each output has a sidecar `<output>.report.json` (see `docs/architecture.md`).
- Images (`.png/.jpg`) are supported by the same commands; they are treated as a one-frame video.

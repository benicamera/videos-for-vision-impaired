# CLI specification

Console script: `vfvi` (package `vision_assist`). Built with `typer`.

**Implemented:** `vfvi simulate` on PNG and JPEG images, and `vfvi conditions`. Anything marked *planned* does not exist yet.

## Global options (planned)

| Flag | Meaning |
|---|---|
| `-v/--verbose` | debug logging to stderr |
| `--version` | print version |

## `vfvi simulate INPUT`

Apply static filters. No network, deterministic.

| Flag | Default | Meaning |
|---|---|---|
| `-c/--condition` | required | `cataract` or `macular-degeneration` (list comes from the registry) |
| `-s/--severity` | `0.5` | float 0–1 |
| `-o/--output` | `<input>_sim.<ext>` | output path; its extension sets the format. An existing file is replaced |
| `--seed` | `0` | planned: seed for any noise component. The macular degeneration distortion uses a fixed seed for now |
| `--gaze X,Y` | centre | planned: normalised fixation point. The macular scotoma is always at the frame centre for now |

The input and the output must be `.png`, `.jpg`, or `.jpeg`. Any other extension, including video, exits with code 2. The output cannot be the input file.

The output is 8-bit RGB. EXIF orientation is applied to the pixels. Transparency, colour profiles, and other metadata are dropped.

## `vfvi enhance INPUT` (planned)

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

## `vfvi compare INPUT` (planned)

Builds a grid video: original | simulated original | enhanced | simulated enhanced (simulating what the viewer sees after enhancement is the real success test). Accepts the union of `simulate` and `enhance` flags. Output defaults to `<input>_compare.<ext>`.

## `vfvi conditions`

List registered conditions with a one-line description and the disclaimer.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 2 | user error (bad args, missing file or key) |
| 3 | backend/API failure (planned) |
| 4 | a file cannot be read, decoded, encoded, or written |

## Output conventions

- Progress goes to stderr; only the final output path goes to stdout, so the command can be scripted.
- Each output has a sidecar `<output>.report.json` with the input, output, condition, severity, tool version, and disclaimer.
- Video will use the same commands (planned).

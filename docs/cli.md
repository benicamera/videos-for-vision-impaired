# CLI specification

Console script: `vfvi` (package `vision_assist`). Built with `typer`.

**Implemented:** `vfvi simulate` on images and video, and `vfvi conditions`. Anything marked *planned* does not exist yet.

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

The input and the output must both be images (`.png`, `.jpg`, `.jpeg`) or both be videos (`.mp4`, `.mov`, `.mkv`). Any other extension or combination exits with code 2. The output cannot be the input file.

An image output is 8-bit RGB. EXIF orientation is applied to the pixels. Transparency, colour profiles, and other metadata are dropped.

A video output is H.264 (CRF 18, 8-bit, BT.709).

- **Frame rate.** The output has a constant rate, the average rate of the input. Variable-rate input gets repeated or dropped frames, so it stays in sync.
- **Size.** Rotation is applied to the pixels, and pixels become square. An odd width or height shrinks by one pixel, because H.264 needs even ones.
- **Audio.** Audio tracks are copied unchanged when the input and output extensions match. Otherwise they are converted to AAC.
- **Dropped.** Subtitles and metadata, such as the recording location, are not kept.
- **Severity 0.** The filter changes nothing, but the video is still encoded again.
- **Cut-off input.** If a video ends more than a second before the length that its video track states, the command exits with code 4. MKV files often do not state one, so a cut-off MKV can give a shorter output.
- **HDR.** HDR10 and HLG video exits with code 2, because its colours would come out wrong. Some phones record HLG by default.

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

- Video progress goes to stderr; only the final output path goes to stdout, so the command can be scripted.
- Each output has a sidecar `<output>.report.json` with the input, output, condition, severity, tool version, and disclaimer.

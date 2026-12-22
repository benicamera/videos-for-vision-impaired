# CLI specification

Console script: `vfvi` (package `vision_assist`). Built with `typer`.

**Implemented:** `vfvi simulate` and the classic `vfvi enhance` on PNG and JPEG images and on MP4, MOV, and MKV video, and `vfvi conditions`. Anything marked *planned* does not exist yet.

## Global options (planned)

| Flag | Meaning |
|---|---|
| `-v/--verbose` | debug logging to stderr |
| `--version` | print version |

## `vfvi simulate INPUT`

Apply static filters. No network, deterministic.

| Flag | Default | Meaning |
|---|---|---|
| `-c/--condition` | required | `cataract` (list comes from the registry; `macular-degeneration` is planned) |
| `-s/--severity` | `0.5` | float 0–1 |
| `-o/--output` | `<input>_sim.<ext>` | output path; its extension sets the format. An existing file is replaced |
| `--seed` | `0` | planned: seed for any noise component |
| `--gaze X,Y` | centre | planned: normalised fixation point (macular scotoma is gaze-anchored) |

Images are `.png`, `.jpg`, or `.jpeg`. Videos are `.mp4`, `.mov`, or `.mkv`. Any other extension exits with code 2. The input and the output must both be images or both be videos. The output cannot be the input file.

### Image output

The output is 8-bit RGB. EXIF orientation is applied to the pixels. Transparency, colour profiles, and other metadata are dropped.

### Video output

Video needs `ffmpeg` and `ffprobe` on `PATH`. If either is missing, the command exits with code 2.

- The picture is 8-bit H.264 (`libx264`, CRF 18, 4:2:0, BT.709). It is encoded again even at severity 0, so it is not bit-exact.
- Every audio stream is copied unchanged. If the output container cannot hold the audio codec, the command exits with code 4. Using the input's extension avoids that.
- The frame rate becomes constant, at the average rate of the input. Frames are repeated or dropped only if the input rate varies.
- Rotation is applied to the pixels, and non-square pixels become square. An odd width or height loses one pixel.
- Subtitles and further video streams are dropped.
- Untagged video that is at least 720 pixels high is read as BT.709.
- HDR video (PQ or HLG) exits with code 2, because the filters assume standard dynamic range. Some phones record HDR by default.

## `vfvi enhance INPUT`

Counteract the given condition with classic filters. No network, deterministic, free. See `docs/enhancement.md` for the method.

| Flag | Default | Meaning |
|---|---|---|
| `-c/--condition` | required | as above |
| `-s/--severity` | `0.5` | float 0–1: the severity to counteract |
| `-o/--output` | `<input>_enh.<ext>` | as above |

The rules for file types, output format, and overwriting are the same as for `simulate`.

### FLUX flags (planned)

FLUX will restyle the media through the same command. `--severity` will then also tune the prompt.

| Flag | Default | Meaning |
|---|---|---|
| `--model` | `video-edit` | `video-edit` (FLUX Video Edit) \| `flux-3.1-video` for video; image model for stills (see `docs/flux-integration.md`) |
| `--segment-seconds` | `auto` | max segment length (scene-aware, ≤ 15 s) |
| `--max-seconds` | `60` | hard cap on seconds of video sent to the paid API per run |
| `--mode` | `full` | `full` (video-native) \| `preview` (keyframe fallback, cheaper) |
| `--upscale` | off | run FLUX Video Upscale on the result (output of video edit is ≤ 720p) |
| `--dry-run` | off | print segment count, seconds and cost estimate, call nothing |
| `--backend` | undecided, see `docs/roadmap.md` | `classic` \| `bfl` \| `fake` (fake is for tests/demo) |
| `--prompt-extra` | none | appended to the generated prompt |
| `--no-cache` | off | ignore the on-disk cache |

The `bfl` backend reads `BFL_API_KEY` from the environment. If it is missing, exit 2.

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
- Each output has a sidecar `<output>.report.json` with the input, output, condition, severity, tool version, and disclaimer. An `enhance` report also has `backend`, which is `classic`.
- Video shows a progress bar when stderr is a terminal.

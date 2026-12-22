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

Images use `.png`, `.jpg`, or `.jpeg`. Videos use `.mp4`, `.mov`, or `.mkv`. Any other extension exits with code 2. The input and the output must both be images or both be videos. The output cannot be the input file.

### Image output

The output is 8-bit RGB. EXIF orientation is applied to the pixels. Transparency, colour profiles, and other metadata are dropped.

### Video output

Video needs `ffmpeg` and `ffprobe` on `PATH`. If one is missing, the command exits with code 2.

- **Video:** H.264, 8-bit, tagged as BT.709. Only the first video track is used.
- **Frame rate:** constant, at the average rate of the source. A source with a variable frame rate keeps its timing and stays in step with the audio.
- **Size:** same as the source, with two exceptions. Non-square pixels are scaled to square ones, and odd sides grow by one pixel. Rotation is applied to the pixels.
- **Audio:** every track is kept. It is copied unchanged if the input and the output have the same extension, and encoded as AAC if not.
- **Dropped:** subtitles, chapters, and metadata, including the titles and languages of audio tracks.
- **HDR:** not tone mapped, so the colours of an HDR source will be off.
- **Cut-off input:** if a video ends more than a second before the length that its video track states, the command exits with code 4. MKV files often do not state one, so a cut-off MKV can give a shorter output.
- **Severity 0:** the video is still encoded again, so the frames are close to the source but not bit-exact.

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
| 2 | user error (bad args, missing file, ffmpeg, or key) |
| 3 | backend/API failure (planned) |
| 4 | a file cannot be read, decoded, encoded, or written |

## Output conventions

- Progress goes to stderr; only the final output path goes to stdout, so the command can be scripted. The progress bar for video appears only in a terminal.
- Each output has a sidecar `<output>.report.json` with the input, output, condition, severity, tool version, and disclaimer.

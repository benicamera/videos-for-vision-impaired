# CLI specification

Console script: `vfvi` (package `vision_assist`). Built with `typer`.

**Implemented:** `vfvi simulate` and `vfvi enhance` (classic filters or FLUX) on images and video, and `vfvi conditions`. Anything marked *planned* does not exist yet.

## Global options

| Flag | Meaning |
|---|---|
| `--version` | print the version and exit |
| `-v/--verbose` | planned: debug logging to stderr |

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

## `vfvi enhance INPUT`

Counteract the given condition. The default is classic filters: no network, deterministic, free. `--backend bfl` uses FLUX instead, which costs money. See `docs/enhancement.md` for both methods.

| Flag | Default | Meaning |
|---|---|---|
| `-c/--condition` | required | `cataract` or `macular-degeneration`. The classic filters support only `cataract` and exit with code 2 for the other |
| `-s/--severity` | `0.5` | float 0–1: the severity to counteract. FLUX has three steps, and 0 is still a paid edit. Its style images always show severity 1, so a low severity may still look strong |
| `-o/--output` | `<input>_enh.<ext>` | as above |

The rules for file types, image output, and video output are the same as for `simulate`.

### FLUX

| Flag | Default | Meaning |
|---|---|---|
| `--backend` | `classic` | `classic` \| `bfl`. **`bfl` is FLUX and costs money** |
| `--look` | the condition's only look | which prompt of the condition to use: `photo` for `cataract`, `outline` for `macular-degeneration` |
| `--focus` | off | also remove distractions and zoom in on the main action. Compare the result with the source, because FLUX decides what the main action is |
| `--dry-run` | off | print the number of segments, the seconds, and the estimated cost. Sends nothing and needs no key |
| `--rate` | none | credits per image, or per second of video, for the estimate of `--dry-run`. Prices are on https://docs.bfl.ai/quick_start/pricing |
| `--max-seconds` | `60` | refuse a video that is billed for longer. FLUX bills whole seconds and at least 5. We send at most 15 s, and longer video is not split yet |

`--look`, `--focus`, and `--dry-run` exit with code 2 without `--backend bfl`.

`BFL_API_KEY` must be set. If it is missing, the command exits with code 2. `BFL_API_BASE` changes the server.

An edited image can differ slightly in size from the input. An edited video has 24 fps and at most 720p. The command removes the audio before the upload and adds the original audio to the result.

Still planned: `--model` (FLUX 3.1 Video), `--segment-seconds` (longer video), `--mode preview`, `--upscale`, `--prompt-extra`, `--no-cache`, and `--backend fake`.

## `vfvi compare INPUT` (planned)

Builds a grid video: original | simulated original | enhanced | simulated enhanced (simulating what the viewer sees after enhancement is the real success test). Accepts the union of `simulate` and `enhance` flags. Output defaults to `<input>_compare.<ext>`.

## `vfvi conditions`

List registered conditions with a one-line description and the disclaimer.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 2 | user error (bad args, missing file or key) |
| 3 | FLUX failed or refused the request |
| 4 | a file cannot be read, decoded, encoded, or written |

## Output conventions

- Video progress goes to stderr; only the final output path goes to stdout, so the command can be scripted.
- Each output has a sidecar `<output>.report.json` with the input, output, condition, severity, tool version, and disclaimer. An `enhance` report also has `backend`, which is `classic` or `bfl`. For `bfl` it also has the look, the focus setting, the names of the style images, and the full prompt.

# 0001: FLUX backend and video strategy

- Status: accepted (revised 2026-12-22). The choice of FLUX Video Edit is superseded by [0002](0002-style-images.md)
- Date: 2026-12-22

## Context

The brief asks for FLUX 3.1 video/image to restyle media for specific visual impairments.

An earlier draft of this ADR wrongly claimed that no FLUX video model exists. The BFL docs (https://docs.bfl.ai/flux_3_1/flux31_video_overview) describe **FLUX 3.1 Video**:

- one endpoint, `POST https://api.bfl.ai/v1/flux-3.1-video`, which handles text-to-video, image-to-video (`start_frame`), and **video editing** (a clip passed in `references`)
- output is always MP4 at 24 fps with synchronized audio
- `duration` is 5–20 s per request; a reference video uses at most its first 20 s and is ≤ 50 MB

There is also a dedicated **FLUX Video Edit** tool (`POST /v1/flux-tools/video-edit-v1`), which takes a clip of up to 15 s and a prompt, keeps the source's length, framing and audio, and downscales anything above 720p. For stills there are FLUX 3.1 Image, FLUX 3 Image / Klein, and FLUX.2.

## Decision

- Make the **video-native path the default**: `enhance` cuts the input into segments of ≤ 15 s (≤ 20 s for the 3.1 endpoint), sends each segment as a video edit, and concatenates the results. This keeps motion and audio coherent inside a segment and avoids per-frame flicker.
- Default backend: **FLUX Video Edit** (`flux-tools/video-edit-v1`), because it preserves source structure, length, and audio. Alternative: **FLUX 3.1 Video** with the segment as a `"video"` reference, which allows extra image/audio references. Both sit behind `EnhancementBackend`.
- Images use FLUX 3.1 Image (`POST /v1/flux-3.1-image`) behind the same interface.
- Keep the keyframe plus propagation approach from `docs/enhancement.md` as a **fallback** for image-only backends and as a cheap preview mode.
- Static simulation stays independent of any backend.

## Consequences

- Positive: temporally consistent output from the model, the audio is kept, and the pipeline is simple (segment, edit, stitch).
- Negative:
  - Output is limited to 24 fps and 720p for Video Edit. A later upscale (FLUX Video Upscale) or resampling to the source frame rate may be needed.
  - Consistency *between* segments is not guaranteed. Mitigations: cut segments at scene changes and reuse the same prompt and `seed` where the endpoint accepts one. (Video Edit rejects `seed`.)
  - Cost scales with video length (priced per second of output), so `--dry-run` and `--max-seconds` are mandatory safety features.
- Verify the exact request fields against the live docs before implementing, because they are still evolving.

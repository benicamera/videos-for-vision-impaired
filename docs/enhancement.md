# Enhancement

Goal: produce a version of the media that is easier to perceive for a viewer with the chosen condition, while staying faithful to the original content. Faithfulness matters more than style: no invented objects, no changed text, no altered faces, no changed motion or timing.

## Classic baseline

Implemented for cataract on images and video. It is deterministic, uses no AI, and gives FLUX results something to beat.

`Condition.enhance(frame, severity)` applies the inverse of `Condition.simulate`, so that the simulated view of the result comes close to the original. For cataract it undoes each simulation step in reverse order, with the same constants:

| Simulation step | Inverse |
|---|---|
| shadow crush | raise to `1 / gamma` |
| bloom | subtract the glow and divide by the remaining weight |
| blur | add back what the same blur removes from the image, once |
| contrast | scale around the mean luminance by `1 / factor` |
| tint | divide each channel by its gain |

The inverse is not exact, for three reasons:

- **The display limits it.** A pixel cannot be brighter than white or darker than black, so the result clips. White stays yellowish in the simulated view, because blue is already at its maximum. The higher the severity, the more clips.
- **Blur destroys fine detail.** Repeating the deblur step recovers slightly more detail at low severity, but it overshoots into halos and colour fringes, and the simulated colours move further from the original. One pass was the best compromise on six sample photos.
- **The glow is estimated.** It is computed from the original image, not from the enhanced image that the viewer looks at. Areas that the enhancement pushes past the glare threshold cause new glare, which can widen strong edges in the simulated view at high severity.

At severity 1, a bright and saturated photo can therefore end up no closer to the original than without enhancement.

Video is processed frame by frame, with no smoothing over time. The contrast and sharpening steps also amplify noise and compression artefacts, which can flicker.

The baseline is tuned to this simulation. A good score against the same simulation does not show that it helps a real viewer.

## FLUX approach (planned)

The rest of this document describes planned work.

1. **Video edit with FLUX** (`docs/flux-integration.md`): each segment of the input goes to FLUX Video Edit (default) or FLUX 3.1 Video, with a prompt describing the target look and what must stay unchanged.
2. **Conservative by default.** Prompts say what to keep ("keep the camera, framing, timing, faces and on-screen text exactly as in the source").
3. **Deterministic post-processing** (sharpen, local contrast / CLAHE, tone-mapping, optional upscale) applied after the model, driven by `Condition.enhancement_params`. This is cheap, always available, and doubles as the `--backend fake` behaviour.

## Pipeline for video

1. **Segment** the input at scene changes, with every segment ≤ 15 s (Video Edit limit; ≤ 20 s for 3.1 Video). Very short tails (< 17 frames at 24 fps) are merged into the previous segment.
2. **Normalise** each segment (24 fps, no larger than needed, H.264 mp4) and keep the original audio track aside.
3. **Edit** each segment via the backend (cached, bounded concurrency).
4. **Stitch** the edited segments with ffmpeg; resample to the source frame rate if required; restore original audio if the backend altered or dropped it.
5. **Post-process** and optionally **upscale** (the Video Edit output is capped at 720p).
6. **Report**: segments, prompts, billed seconds, cache hits, fallbacks.

Cross-segment consistency is the main risk: the same character or scene can look slightly different between segments. Mitigations: cut at scene changes only; use identical prompts per run; apply a shared tone curve or colour match across segments in post.

### Fallback: keyframe propagation

For image-only backends, or a cheap preview (`--mode preview`): enhance keyframes only (scene-based or every N seconds, capped by `--max-frames`) and propagate to the other frames with a per-scene tone curve (and local-contrast gain) fitted from original to enhanced keyframe, then optical-flow warping of the residual. Use a fixed seed for every call. Full per-frame enhancement needs an explicit flag and a visible cost estimate.

## Images

Images go through an image-edit model (FLUX 3 Image / Klein / FLUX.2) behind the same backend interface, with the same prompts and post-processing.

## Prompts

Built in `enhancement/prompts.py` from a template plus condition and severity. Positive phrasing only (no negative prompts in FLUX).

Cataract (sketch):

> Using video 1 as the base, restyle it for a viewer with cataracts: strong local contrast, crisp well-defined edges, saturated blue and green hues, softened glare with highlights toned down, clean separation between foreground and background. Keep every object, face, on-screen text, the camera move, framing and timing exactly as in video 1.

Macular degeneration (sketch):

> Using video 1 as the base, restyle it for a viewer with central vision loss: bold high-contrast outlines around subjects, simplified large shapes, enlarged and thickened fine details, clear luminance separation between subject and background, minimal fine texture. Keep every object, face, on-screen text, the camera move, framing and timing exactly as in video 1.

(The "video 1" wording applies to the 3.1 endpoint. Video Edit takes the clip as a parameter, so the wording is adapted.) Severity modulates adjectives and the strength of the post-processing. Keep prompts in versioned constants, since changes alter results and cache keys.

## Evaluation

Run the enhanced output through the same condition's `simulate` filter (`vfvi compare`). Compare FLUX with the classic baseline at the same severity, not only with the original. Candidate metrics, computed on the simulated views:

- Edge strength / sharpness (e.g. Laplacian variance) enhanced vs. original.
- Michelson / RMS contrast.
- Content fidelity: SSIM or LPIPS between original and enhanced (should stay above a threshold), plus OCR-text equality on frames with text.
- Temporal stability: mean frame-to-frame difference of the residual, and the jump at segment boundaries.

Human review by people with the conditions (or clinicians) is the real test, so record the findings in `docs/roadmap.md`.

## Failure handling

- Moderation (`Request Moderated`, `Content Moderated`): fall back to post-processing only for that segment and record it in the report.
- Partial runs: the cache lets a re-run resume without re-paying.

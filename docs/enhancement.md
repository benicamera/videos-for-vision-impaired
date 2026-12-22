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

## FLUX approach

`vfvi enhance --backend bfl` edits one image or one clip of at most 15 s with the prompts below. The three condition prompts have been tried on one clip on the real API (see "Trial results"). Sections marked *planned* do not exist yet.

1. **Video edit with FLUX** (`docs/flux-integration.md`): each segment of the input goes to FLUX Video Edit (default) or FLUX 3.1 Video, with a prompt describing the target look and what must stay unchanged.
2. **Conservative by default.** Prompts say what to keep ("keep the camera, framing, timing, faces and on-screen text exactly as in the source").
3. **Deterministic post-processing** (sharpen, local contrast / CLAHE, tone-mapping, optional upscale) applied after the model, driven by `Condition.enhancement_params`. This is cheap, always available, and doubles as the `--backend fake` behaviour.

## Pipeline for video (planned)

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

Images go through FLUX 3.1 Image with the same prompts (`FluxBackend.enhance_image`). Post-processing is planned.

## Prompts

Implemented. Each condition builds its own prompts in `enhancement_prompts(severity)`, in its file under `conditions/`. The method returns them by the name of their look. Every condition has `photo`. `vfvi enhance --backend bfl --look photo` uses them, and `--focus` adds the removal of distractions. `docs/flux-integration.md` shows how to use them from Python.

- **What changes.** The prompt names visual properties, such as edges, contrast, and hues. It does not name the disease.
- **What stays.** Every prompt of a condition ends with the same sentence, which `edit_prompt` in `enhancement/prompts.py` adds. It covers people, faces, objects, on-screen text, framing, motion, and timing.
- **Severity.** `strength(severity)` picks one of three words: subtle, moderate, or strong. Severity 0 gives the subtle prompt.
- **Wording.** Phrasing is positive only, because FLUX has no negative prompts. The same text serves stills and clips, so it never says "video 1" or "image 1". The FLUX 3.1 Video endpoint would need that wording.

| Condition | Look | What the prompt asks for |
|---|---|---|
| Cataract | `photo` | local contrast, crisp edges, clear blues and greens against the yellow tint, toned-down highlights, lifted shadows |
| Macular degeneration | `photo` | a realistic photo with crisp edges, brighter subjects on a darker background, calmer background texture, richer colours |
| Macular degeneration | `outline` | bold outlines, thicker lines, large simple shapes, smooth surfaces, light and dark separation, richer colours |

### Removing distractions

`FOCUS_PROMPT` in `enhancement/prompts.py` does not depend on a condition or a severity. It removes clutter, bystanders, and background objects that are unrelated to the main action, and calms the rest of the background.

`enhancement_prompts(severity, focus=True)` combines it with each look of a condition. The combined prompts remove the distractions, apply the look, and keep only the main action as in the source.

Removing distractions is the one exception to the faithfulness goal above, because it takes content out of the picture. FLUX decides what the main action is, so it can remove something that matters, such as a hazard or a person. Compare each result with the source.

### Trial results

Trial of the condition prompts, 2026-12-22: one still (`examples/rocket.jpg`), one FLUX 3.1 Image edit per prompt version, at severity 1. Faces are untested.

- **Cataract:** the glare around the lamps is gone, the sky and towers are clearer, and the layout is unchanged.
- **Macular degeneration, `outline`:** the outlines are bold and the layout is unchanged, but the photo turned into a cartoon.
- **Macular degeneration, `photo`:** the result stays a photo. The rocket is brighter on a darker sky and stands out more in the simulated view. The sky is darker overall, and the lamp glare remains.

Trial of `FOCUS_PROMPT`, same day: one edit of COCO val2017 image 171382, a skateboarder on a busy street. The skateboarder and the board look unchanged. All pedestrians, taxis, signs, and traffic lights are gone, and so are the buildings: a plain grey background replaced the street. The viewer can no longer tell where the scene takes place.

Trial of the combined prompts (`focus=True`), same day, same photo, one edit each at severity 1. All three removed the pedestrians and taxis and kept the skateboarder. The background differed, although the wording about it is the same:

- **Cataract, `photo`:** the buildings are gone, and FLUX invented a blue sky and a horizon.
- **Macular degeneration, `photo`:** the real buildings stayed, slightly blurred. The street is empty.
- **Macular degeneration, `outline`:** the real buildings stayed, blurred. Only the skateboarder and the board have outlines, and they still look like a photo. FLUX invented road markings.

Trial of a clip, same day: one FLUX Video Edit run of the macular degeneration `photo` prompt on `examples/warehouse.mp4` (3 s, a worker walking away from the camera), at severity 1. It took 21 s.

- **Faithful:** in the frames checked, the worker, the walk, the camera, the floor markings, and the background match the source. There is no sign of flicker: the left edge of the background changes less from frame to frame than in the source.
- **Weak effect:** the floor is darker (mean brightness 86 instead of 99), but the overall contrast is the same and the worker barely stands out more. In the simulated view the two clips look almost alike. The bright vest already stood out in the source, so a clip with a low-contrast subject would be a better test.
- **Size:** 1248x704 and 73 frames, from 1280x720 and 72 frames.

Trial of `outline` on the same clip, same day, one run at severity 1:

- **Strong effect:** the whole clip became a drawing with thick black outlines and flat colours. In the simulated view, the outlines of the worker and the floor lines stay easier to follow than in the source.
- **Steady:** the walk, the camera, and the layout match the source, and the outlines hold their place in consecutive frames.
- **Changed details:** the black and yellow hazard tape became a plain yellow line, a line that is partly black became red, and a red fire extinguisher and a blue bin became grey. Colours and markings that carry a meaning can get lost, so compare each result with the source.

Trial of the cataract prompt on the same clip, same day, one run at severity 1, compared with the classic filter at the same severity:

- **Faithful:** the scene stays a realistic video, and the hazard tape, the fire extinguisher, and the colours of objects are kept. The jacket is a clearer blue.
- **Moderate effect:** the vest and the red floor lines stand out more. RMS contrast rises from 37 to 42, but the picture gets darker (mean brightness 85 instead of 99) and dark corners lose detail.
- **Weaker than the classic filter in the simulated view** (severity 1): RMS contrast is 17.3 for the source, 18.5 for FLUX, and 29.3 for the classic filter. The classic filter is built to undo this simulation, so the comparison favours it. Without the simulation it looks harsh and noisy, and FLUX looks natural.

Trial of all three prompts, with and without `focus`, on a second clip (`examples/goal/original.mp4`, 5 s, a penalty kick seen from the stands, 854x480), same day, one run each at severity 1. Only single frames were checked, not playback.

- **Without `focus`:** cataract and `photo` change little. `outline` is strong but turns yellow shirts light blue and the referee and goalkeeper red.
- **Cataract with `focus`:** the crowd and adverts are replaced by grass, and the on-screen logo fades.
- **`photo` with `focus`:** the crowd stays, a player who is not in the source appears, and another moves.
- **`outline` with `focus`:** the crowd and adverts are gone, shirt colours stay, and the players have dark edges. The clearest result of the six.

Longer clips are untested.

A change to a prompt changes the results, and later the cache keys.

## Evaluation

Run the enhanced output through the same condition's `simulate` filter (`vfvi compare`). Compare FLUX with the classic baseline at the same severity, not only with the original. Candidate metrics, computed on the simulated views:

- Edge strength / sharpness (e.g. Laplacian variance) enhanced vs. original.
- Michelson / RMS contrast.
- Content fidelity: SSIM or LPIPS between original and enhanced (should stay above a threshold), plus OCR-text equality on frames with text.
- Temporal stability: mean frame-to-frame difference of the residual, and the jump at segment boundaries.

Human review by people with the conditions (or clinicians) is the real test, so record the findings in `docs/roadmap.md`.

## Failure handling (planned)

- Moderation (`Request Moderated`, `Content Moderated`): fall back to post-processing only for that segment and record it in the report.
- Partial runs: the cache lets a re-run resume without re-paying.

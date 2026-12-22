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

`vfvi enhance --backend bfl` edits one image or one clip of at most 15 s with the prompts below. The prompts have been tried on two short clips on the real API (see "Trial results"). Sections marked *planned* do not exist yet.

1. **Video edit with FLUX** (`docs/flux-integration.md`): each segment of the input goes to FLUX 3.1 Video, with the style images of the condition and a prompt describing the target look and what must stay unchanged.
2. **Conservative by default.** Prompts say what to keep ("keep the camera, framing, timing, faces and on-screen text exactly as in the source").
3. **Deterministic post-processing** (*planned*: sharpen, local contrast / CLAHE, tone-mapping, optional upscale) applied after the model, driven by `Condition.enhancement_params`. It would be cheap, always available, and double as the `--backend fake` behaviour.

## Pipeline for video (planned)

1. **Segment** the input at scene changes, with every segment ≤ 15 s (3.1 Video takes 5 to 20 s). Very short tails (< 17 frames at 24 fps) are merged into the previous segment.
2. **Normalise** each segment (24 fps, no larger than needed, H.264 mp4) and keep the original audio track aside.
3. **Edit** each segment via the backend (cached, bounded concurrency).
4. **Stitch** the edited segments with ffmpeg; resample to the source frame rate if required; restore original audio if the backend altered or dropped it.
5. **Post-process** and optionally **upscale** (the output has about 720p).
6. **Report**: segments, prompts, billed seconds, cache hits, fallbacks.

Cross-segment consistency is the main risk: the same character or scene can look slightly different between segments. Mitigations: cut at scene changes only; use identical prompts per run; apply a shared tone curve or colour match across segments in post.

### Fallback: keyframe propagation

For image-only backends, or a cheap preview (`--mode preview`): enhance keyframes only (scene-based or every N seconds, capped by `--max-frames`) and propagate to the other frames with a per-scene tone curve (and local-contrast gain) fitted from original to enhanced keyframe, then optical-flow warping of the residual. Use a fixed seed for every call. Full per-frame enhancement needs an explicit flag and a visible cost estimate.

## Images

Images go through FLUX 3.1 Image with the same prompts (`FluxBackend.enhance_image`). Post-processing is planned.

## Prompts

Implemented. Each condition builds its own prompts in `enhancement_prompts(severity)`, in its file under `conditions/`. The method returns them by the name of their look. Cataract has `photo` and macular degeneration has `outline`. `vfvi enhance --backend bfl` uses the first look of a condition unless `--look` names another, and `--focus` adds the removal of distractions and a zoom on the action. `docs/flux-integration.md` shows how to use them from Python.

- **What changes.** The prompt names visual properties, such as edges, contrast, and hues. It does not name the disease.
- **What stays.** Every prompt of a condition ends with the same sentence, which `edit_prompt` in `enhancement/prompts.py` adds. It covers people, faces, objects, on-screen text, framing, motion, and timing. With `focus`, it covers the main action only and leaves out the framing.
- **Severity.** `strength(severity)` picks one of three words: subtle, moderate, or strong. Severity 0 gives the subtle prompt.
- **Wording.** Phrasing is positive only, because FLUX has no negative prompts. The same text serves stills and clips, so it never says "video 1" or "image 1". `Style` in `enhancement/styles.py` puts that wording in front.

| Condition | Look | What the prompt asks for |
|---|---|---|
| Cataract | `photo` | local contrast, crisp edges, clear blues and greens against the yellow tint, toned-down highlights, lifted shadows |
| Macular degeneration | `outline` | bold outlines, thicker lines, large simple shapes, smooth surfaces, light and dark separation, richer colours |

### Style images

Every FLUX edit, of a still or a clip, with or without `--focus`, gets three static style images of its condition from `src/vision_assist/conditions/styles/`. They show the target look better than words do. The prompt calls them style references only and takes all content, text, and the time of day from the source.

| Image | Scene | Why |
|---|---|---|
| `1_warehouse.jpg` | a worker from behind, in even indoor light | a typical wide shot, from a frame of `examples/warehouse.mp4` |
| `2_street.jpg` | a cyclist at night, with lamps | keeps dark scenes dark |
| `3_kitchen.jpg` | two people close up, at a window | shows faces and skin |

The scenes are the same for both conditions, so only the look differs. Three is a compromise: with one image, FLUX also copied its lighting (see "Trial results"). The street and the kitchen were generated with FLUX and show no real people. The signs in the street are blank, so that they suggest no text.

All six are FLUX 3.1 Image edits of plain source photos with the prompt of the condition at severity 1 and its first look, without style images. So they show the strongest look, at every `--severity`. Severity itself only picks the word in the prompt (see "Severity" above), so a low severity can still give a strong result. This is untested: all trials ran at severity 1.

To change the style, replace the `.jpg` files of a condition. A request takes at most 8 references for a clip and 10 images for a still, including the source.

### Focus: removing distractions and zooming in

`FOCUS_PROMPT` in `enhancement/prompts.py` does not depend on a condition or a severity. It removes clutter, bystanders, and background objects that are unrelated to the main action, and calms the rest of the background. It then zooms in on the main action, so that the action fills most of the picture, and asks for a smooth camera that keeps it in view.

`enhancement_prompts(severity, focus=True)` combines it with each look of a condition. The combined prompts remove the distractions, zoom in, apply the look, and keep only the main action as in the source.

Focus is the one exception to the faithfulness goal above: it takes content out of the picture and changes the framing. FLUX decides what the main action is, so it can remove or crop out something that matters, such as a hazard or a person. The closer view also makes FLUX redraw detail that is small in the source. Compare each result with the source.

### Trial results

Trial of the condition prompts, 2026-12-22: one still (`examples/rocket.jpg`), one FLUX 3.1 Image edit per prompt, at severity 1. Faces are untested.

- **Cataract:** the glare around the lamps is gone, the sky and towers are clearer, and the layout is unchanged.
- **Macular degeneration, `outline`:** the outlines are bold and the layout is unchanged, but the photo turned into a cartoon.

The focus trials below used the prompts from before the zoom was added, except the last one.

Trial of `FOCUS_PROMPT`, same day: one edit of COCO val2017 image 171382, a skateboarder on a busy street. The skateboarder and the board look unchanged. All pedestrians, taxis, signs, and traffic lights are gone, and so are the buildings: a plain grey background replaced the street. The viewer can no longer tell where the scene takes place.

Trial of the combined prompts (`focus=True`), same day, same photo, one edit each at severity 1. Both removed the pedestrians and taxis and kept the skateboarder. The background differed, although the wording about it is the same:

- **Cataract, `photo`:** the buildings are gone, and FLUX invented a blue sky and a horizon.
- **Macular degeneration, `outline`:** the real buildings stayed, blurred. Only the skateboarder and the board have outlines, and they still look like a photo. FLUX invented road markings.

Trial of `outline` on a clip, same day: one FLUX Video Edit run on `examples/warehouse.mp4` (3 s, a worker walking away from the camera), at severity 1:

- **Strong effect:** the whole clip became a drawing with thick black outlines and flat colours. In the simulated view, the outlines of the worker and the floor lines stay easier to follow than in the source.
- **Steady:** the walk, the camera, and the layout match the source, and the outlines hold their place in consecutive frames.
- **Changed details:** the black and yellow hazard tape became a plain yellow line, a line that is partly black became red, and a red fire extinguisher and a blue bin became grey. Colours and markings that carry a meaning can get lost, so compare each result with the source.

Trial of the cataract prompt on the same clip, same day, one run at severity 1, compared with the classic filter at the same severity:

- **Faithful:** the scene stays a realistic video, and the hazard tape, the fire extinguisher, and the colours of objects are kept. The jacket is a clearer blue.
- **Moderate effect:** the vest and the red floor lines stand out more. RMS contrast rises from 37 to 42, but the picture gets darker (mean brightness 85 instead of 99) and dark corners lose detail.
- **Weaker than the classic filter in the simulated view** (severity 1): RMS contrast is 17.3 for the source, 18.5 for FLUX, and 29.3 for the classic filter. The classic filter is built to undo this simulation, so the comparison favours it. Without the simulation it looks harsh and noisy, and FLUX looks natural.

Trial of both prompts, with and without `focus`, on a second clip (`examples/goal/original.mp4`, 5 s, a penalty kick seen from the stands, 854x480), same day, one run each at severity 1. Only single frames were checked, not playback.

- **Without `focus`:** cataract changes little. `outline` is strong but turns yellow shirts light blue and the referee and goalkeeper red.
- **Cataract with `focus`:** the crowd and adverts are replaced by grass, and the on-screen logo fades.
- **`outline` with `focus`:** the crowd and adverts are gone, shirt colours stay, and the players have dark edges. The clearest result of the four.

Trial of the zoom, same day: one `outline` run with `focus` on the same clip, at severity 1.

- **Larger players:** they fill much more of the picture, with dark edges and clear shirt colours.
- **Not faithful:** the goal, the goalkeeper, and the penalty kick are gone. FLUX zoomed in on the players waiting at the edge of the area and redrew them in positions, poses, and shirt numbers that the source does not show. The viewer cannot tell that a goal is scored.

All clip trials above used FLUX Video Edit, without style images.

Trials of the style images, same day, one run each at severity 1. RMS contrast is measured in the simulated view at severity 0.6.

With one style image (the warehouse) and FLUX 3.1 Video, on `examples/goal/original.mp4`:

| Condition | Source | Video Edit | 3.1 Video, no style image | 3.1 Video, one style image |
|---|---|---|---|---|
| Cataract | 11.0 | 11.1 | 14.2 | 17.3 |
| Macular degeneration, `outline` | 26.3 | 41.0 | 35.2 | 38.8 |

- **Cataract:** the kick, the goal, and the shirt colours are kept. The picture is darker and cropped a little.
- **`outline`:** the outlines are clear and the shirt colours stay. Without the style image there are almost no outlines. FLUX invented raised arms for players of both teams.
- **`outline` with `focus`:** the zoom follows the penalty into the goal, and the kick, the dive, and the goal match the source. Some raised arms and the shirt numbers are invented. There was no run without the style image to compare with.
- **Still (`examples/rocket.jpg`):** dusk became daytime for cataract, and FLUX invented the letters "ISS" on the rocket for `outline`.

With the final prompt and a first set of three style images. That set showed the same scenes, but was refined with other prompts. The set in the package has only been tried on `examples/rocket.jpg`, where dusk stays dusk as well:

- **Still (`examples/rocket.jpg`):** dusk stays dusk, and there are no invented letters.
- **`examples/warehouse.mp4`, `outline` with `focus`:** the walk, the pose, and the layout match. The outlines are bold and the floor is calm. Half of the hazard tape lost its stripes, because the style image had the same fault. The current one has all its stripes, but the run was not repeated.
- **`examples/warehouse.mp4`, cataract:** faithful, with crisper edges, but the contrast in the simulated view does not improve (22.9, source 23.9, Video Edit 25.7).
- **`examples/goal/original.mp4`:** FLUX refused both runs as "Protected Content", although it had accepted the clip before. Refused runs are not charged. The effect of three style images on this clip is therefore unknown.

The warehouse is also the scene of a style image, so a clip of another scene would be a better test. Longer clips are untested.

A change to a prompt changes the results, and later the cache keys.

## Evaluation (planned)

Run the enhanced output through the same condition's `simulate` filter (`vfvi compare`). Compare FLUX with the classic baseline at the same severity, not only with the original. Candidate metrics, computed on the simulated views:

- Edge strength / sharpness (e.g. Laplacian variance) enhanced vs. original.
- Michelson / RMS contrast.
- Content fidelity: SSIM or LPIPS between original and enhanced (should stay above a threshold), plus OCR-text equality on frames with text.
- Temporal stability: mean frame-to-frame difference of the residual, and the jump at segment boundaries.

Human review by people with the conditions (or clinicians) is the real test, so record the findings in `docs/roadmap.md`.

## Failure handling (planned)

- Moderation (`Request Moderated`, `Content Moderated`): fall back to post-processing only for that segment and record it in the report.
- Partial runs: the cache lets a re-run resume without re-paying.

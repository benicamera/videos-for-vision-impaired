# AI enhancement (FLUX)

Goal: produce a version of the media that is easier to perceive for a viewer with the chosen condition, while staying faithful to the original content. Faithfulness matters more than style: no invented objects, no changed text, no altered faces.

## Approach

1. **Image-to-image editing** with a FLUX model: pass the frame as the input image plus a text prompt describing the target look (see `docs/flux-integration.md`).
2. **Conservative by default.** Low edit strength where the API allows it; prompts say what to keep ("preserve all objects, text, faces and layout exactly").
3. **Deterministic post-processing** (sharpen, local contrast / CLAHE, tone-mapping) applied after the model, driven by `Condition.enhancement_params`. This part is cheap and always available as a fallback (`--backend fake` can use only this).

## Prompts

Built in `enhancement/prompts.py` from a template plus condition and severity. Positive phrasing only (FLUX has no negative prompts).

Cataract (sketch):

> Restyle this photograph for a viewer with cataracts: strong local contrast, crisp well-defined edges, saturated blue and green hues, softened glare with highlights toned down, clean separation between foreground and background. Keep every object, face, text and the composition exactly as in the source image.

Macular degeneration (sketch):

> Restyle this photograph for a viewer with central vision loss: bold high-contrast outlines around subjects, simplified large shapes, enlarged and thickened fine details, clear luminance separation between subject and background, minimal fine texture. Keep every object, face, text and the composition exactly as in the source image.

Severity modulates adjectives and the strength of the post-processing. Keep the prompts in versioned constants, since changes alter results and cache keys.

## Video: cost and temporal consistency

A video is hundreds to thousands of frames. Per-frame API calls are slow, expensive, and flicker, because independent generations aren't consistent.

Strategy (default):

1. **Select keyframes** by scene-change detection (`auto`) or a fixed interval, capped by `--max-frames`.
2. **Enhance keyframes** via the backend (cached).
3. **Propagate** to in-between frames. Options, in order of implementation:
   - a. *Style transfer by colour/tone mapping:* fit a per-scene tone curve (and local contrast gain) from original keyframe → enhanced keyframe and apply it to the other frames. Cheap, flicker-free, but only handles global changes.
   - b. *Optical-flow warping* of the enhanced keyframe's residual onto neighbouring frames, with occlusion-aware blending.
   - c. *Full per-frame enhancement* (`--keyframe-every 0`), allowed only with an explicit flag and a visible cost estimate.
4. **Temporal smoothing** on the output (an EMA on the residual) to suppress residual flicker.

Use a fixed `--seed` for every call within a run.

## Evaluation

Run the enhanced output through the same condition's `simulate` filter (`vfvi compare`). Candidate metrics, computed on the simulated views:

- Edge strength / sharpness (e.g. Laplacian variance) enhanced vs. original.
- Michelson / RMS contrast.
- Content fidelity: SSIM or LPIPS between the original and the enhanced image (should stay above a threshold), plus OCR-text equality on frames with text.
- Temporal stability: mean frame-to-frame difference of the residual.

Human review by people with the conditions (or clinicians) is the real test, so record the findings in `docs/roadmap.md`.

## Failure handling

- Moderation or refusal responses: fall back to post-processing only for that frame and record it in the report.
- Partial runs: the cache lets a re-run resume without re-paying.

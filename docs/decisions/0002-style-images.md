# 0002: Style images for every FLUX edit

- Status: accepted
- Date: 2026-12-22

## Context

A prompt alone gave uneven results. For cataract FLUX changed little. For macular degeneration it changed shirt colours, and `--focus` zoomed in on the wrong players and lost the goal. FLUX accepts reference images that show the target look, but only on FLUX 3.1 Video and FLUX 3.1 Image. FLUX Video Edit takes a clip and a prompt, nothing else.

## Decision

- Every FLUX edit gets three static style images of its condition. They are part of the package.
- The style images are made with the prompt of the condition at severity 1, and they are the same at every severity.
- Each condition declares its `style`: the images and the traits to take from them.
- Clips go to FLUX 3.1 Video. FLUX Video Edit is no longer used.

## Consequences

- Positive: a stronger and steadier look. See the trials in `docs/enhancement.md`.
- Negative:
  - FLUX 3.1 Video costs several times as much per second as Video Edit. It bills whole seconds and at least 5, so a 2-second clip costs as much as a 5-second one.
  - It follows the framing of the source less strictly, and it redraws small details such as gestures and shirt numbers.
  - It supports 8 aspect ratios. A clip with another shape gets the nearest one.
  - It is not hosted in the EU.
  - `--severity` only changes one word of the prompt, so a low severity may still look strong. This is untested.
  - The package grows by about 1.4 MB.

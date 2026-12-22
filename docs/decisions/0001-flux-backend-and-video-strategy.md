# 0001: FLUX backend and video strategy

- Status: proposed
- Date: 2026-12-22

## Context

The brief asks for "Flux 3.1 video/image" to style video and images for specific visual impairments. At the time of writing, BFL's public API documents FLUX.2 and FLUX.1 **image** generation and editing models. No FLUX video model and no "3.1" version is documented. This claim needs to be re-verified against https://docs.bfl.ai before implementation.

## Decision

- Treat video as a sequence of frames. Enhancement runs through an `EnhancementBackend` interface, with a BFL FLUX.2 image-edit implementation as the default (`flux-2-pro`).
- Apply the model to **keyframes only** and propagate the result to the other frames with deterministic methods (tone-curve transfer, optical flow), to control cost and flicker (`docs/enhancement.md`).
- Keep the backend swappable, so a genuine video model, a local FLUX.2 [dev], or a different provider can be added without touching the pipeline.
- Keep static simulation entirely independent of the backend.

## Consequences

- Positive: works today, bounded cost, deterministic fallback, and testable offline with a fake backend.
- Negative: temporal consistency is approximate, since scenes with fast motion or many cuts need more keyframes (more cost), and propagation can show artefacts.
- If a FLUX video model is confirmed, add a backend implementation, keep keyframe mode as the cheap option, and update this ADR with a status of "superseded".

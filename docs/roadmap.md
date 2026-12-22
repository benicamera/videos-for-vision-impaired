# Roadmap

## Milestones

1. **M0 Scaffold:** `pyproject.toml`, `uv`, `ruff`, `mypy`, `pytest`, CI, the `vfvi --help` skeleton.
2. **M1 Media I/O:** ffprobe/ffmpeg decode and encode with audio re-mux, image support, atomic output writes.
3. **M2 Simulation:** the filter primitives, the cataract and AMD conditions, `vfvi simulate`, golden and property tests.
4. **M3 Enhancement (images):** the BFL backend, the fake backend, prompts, the cache, `--dry-run`, `vfvi enhance` on images.
5. **M4 Enhancement (video):** keyframe selection, tone-curve propagation, optical-flow propagation, temporal smoothing, run reports.
6. **M5 Compare and evaluation:** `vfvi compare`, the metrics from `docs/enhancement.md`, an evaluation script over a small test set.
7. **M6 Extras:** more conditions (glaucoma, colour-vision deficiency), a local FLUX.2 [dev] backend, batch mode.

## Open questions

Resolve these with the owner before or during the milestone named.

| # | Question | Needed by |
|---|---|---|
| 1 | "Flux 3.1 video/image": is a specific model or provider meant? No FLUX video model or 3.1 is known to be publicly available, so the current plan is FLUX.2 images applied per keyframe. | M3 |
| 2 | Is real-time or near-real-time processing a goal, or is offline batch fine? | M4 |
| 3 | Who is the target viewer: the impaired person directly (an accessibility player), or content creators who preview their material? | M2 |
| 4 | Is there a budget cap per video? It drives the default of `--max-frames`. | M3 |
| 5 | Are there clinical advisers or user testers for validating the simulation parameters? | M2 |
| 6 | Should audio be modified (e.g. audio description)? It is out of scope for now. | later |

## Out of scope (for now)

- Real-time player or browser extension
- Audio description
- Medical claims or diagnosis
- Training or fine-tuning models

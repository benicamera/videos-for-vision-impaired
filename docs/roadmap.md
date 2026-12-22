# Roadmap

## Status

`vfvi simulate` works for cataract and macular degeneration on images and video. CI checks formatting, lint and types, and runs the tests. That covers M0, M1, and M2 without golden tests. `vfvi enhance` has a classic (non-AI) version for cataract, which is the baseline for M5. From M3 and M4, the Python client for FLUX Video Edit and FLUX 3.1 Image and the prompts exist. `vfvi enhance --backend bfl` uses them for one image or one clip of at most 15 s, with `--dry-run` and `--max-seconds`. The three condition prompts have each had a trial on one still and on one 3-second clip. Removing distractions (`--focus`) has only been tried on stills, its zoom on the action is untried, and longer clips are untried (see `docs/enhancement.md`). The `--gaze` and `--seed` flags in `docs/cli.md` are still planned.

## Milestones

1. **M0 Scaffold:** `pyproject.toml`, `uv`, `ruff`, `mypy`, `pytest`, CI, the `vfvi --help` skeleton.
2. **M1 Media I/O:** ffprobe/ffmpeg decode and encode with audio re-mux, image support, atomic output writes.
3. **M2 Simulation:** the filter primitives, the cataract and AMD conditions, `vfvi simulate`, golden and property tests.
4. **M3 Enhancement (video):** the BFL backend (Video Edit, 3.1 Video), the fake backend, prompts, the cache, `--dry-run`, segmentation and stitching, `vfvi enhance` on clips.
5. **M4 Enhancement (images and preview):** image-edit backend, keyframe-propagation preview mode, upscale step, cross-segment colour matching, run reports.
6. **M5 Compare and evaluation:** `vfvi compare`, the metrics from `docs/enhancement.md`, an evaluation script over a small test set.
7. **M6 Extras:** more conditions (glaucoma, colour-vision deficiency), a local FLUX.2 [dev] backend, batch mode.

## Open questions

Resolve these with the owner before or during the milestone named.

| # | Question | Needed by |
|---|---|---|
| 1 | FLUX Video Edit (≤ 15 s, 720p out, no seed) vs FLUX 3.1 Video (≤ 20 s, references) as the default backend: which fits the quality bar? Needs a trial on real clips. | M3 |
| 2 | Is real-time or near-real-time processing a goal, or is offline batch fine? | M4 |
| 3 | Who is the target viewer: the impaired person directly (an accessibility player), or content creators who preview their material? | M2 |
| 4 | Is there a budget cap per video? It drives the default of `--max-seconds`. | M3 |
| 5 | Are there clinical advisers or user testers for validating the simulation parameters? | M2 |
| 9 | Which macular degeneration prompt helps more, `photo` or `outline`? Both stay until the owner has tried them with patients. | M3 |
| 6 | Which `--backend` does `vfvi enhance` use by default: `classic` (free, the default for now) or `bfl` (paid)? | M3 |
| 7 | How should HDR video be handled: tone-map it to SDR, or filter it in HDR? It is refused for now. | M2 |
| 8 | Should audio be modified (e.g. audio description)? It is out of scope for now. | later |

## Out of scope (for now)

- Real-time player or browser extension
- Audio description
- Medical claims or diagnosis
- Training or fine-tuning models

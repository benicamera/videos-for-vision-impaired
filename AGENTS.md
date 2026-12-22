# AGENTS.md

Instructions for AI coding agents working in this repo. Humans: see `README.md`.

## Project in one paragraph

A Python CLI / data pipeline that takes an input video (or image) and does one of two things for a given visual impairment (currently **macular degeneration** and **cataract**):

1. **enhance** – make the media easier to see for a person with that condition: restyle it with FLUX 3.1 Video (BFL API; FLUX 3.1 Image for stills) and a fixed set of style images, or apply the classic (non-AI) baseline.
2. **simulate** – apply deterministic, static (non-AI) filters that approximate what a person with that condition sees.

Simulation also serves as the evaluation baseline for enhancement.

## Status

`vfvi simulate` works for **cataract** and **macular degeneration**, and the classic (non-AI) `vfvi enhance` for **cataract**. Both take **still images** (PNG, JPEG) and **video** (MP4, MOV, MKV). `vfvi enhance --backend bfl` edits an image or a clip of at most 15 s with FLUX (paid) for both conditions. Everything else in the docs is planned: longer video in FLUX (segmentation), the FLUX cache, classic enhancement for macular degeneration, `--gaze`, `--seed`, and `compare`. CI (`.github/workflows/ci.yml`) checks formatting, lint and types, and runs the tests. Do not start a planned part unless the task asks for it. New code follows `docs/architecture.md` and `docs/conventions.md`.

## Where to look (read before acting)

| Topic | File |
|---|---|
| Pipeline stages, module layout, data flow | `docs/architecture.md` |
| CLI commands, flags, exit codes | `docs/cli.md` |
| Condition definitions (clinical background, parameters) | `docs/conditions.md` |
| Static simulation filters | `docs/simulation.md` |
| AI enhancement, prompts, temporal consistency | `docs/enhancement.md` |
| FLUX / BFL API integration | `docs/flux-integration.md` |
| Coding style, testing, tooling | `docs/conventions.md` |
| Roadmap and open questions | `docs/roadmap.md` |
| Decision records (ADRs) | `docs/decisions/` |

Keep docs and code in sync: a change to behaviour updates the matching doc in the same commit.

## Stack and tooling

- Python ≥ 3.11, managed with `uv`; `pyproject.toml` is the single config file.
- CLI: `typer`. Config/models: `pydantic` v2. HTTP: `httpx`.
- Video I/O: `ffmpeg` / `ffprobe` via subprocess (no heavy wrappers). Image I/O and ops: `numpy` + `opencv-python-headless`.
- Lint/format: `ruff`. Types: `mypy --strict` (or `pyright`). Tests: `pytest`.
- Package name: `vision_assist` under `src/`. Console script: `vfvi`.

## Non-negotiable rules

1. **Never call the real BFL API in tests.** Use a fake/recorded backend. Real calls cost money and are nondeterministic.
2. **Never commit secrets.** API key comes from `BFL_API_KEY` env var only. Never log it.
3. **FLUX has no negative prompts.** Describe what you want and what must stay unchanged, not what to avoid (see `docs/flux-integration.md`).
4. **Simulation must be deterministic and AI-free.** Same input + params ⇒ identical output. No network, no randomness without a seed.
5. **Conditions are plugins with parameters, not hard-coded branches.** Adding a condition must not require edits to pipeline core (see `docs/architecture.md`).
6. **Cost safety.** Video is billed per second of output. Any command that would trigger paid API calls must support `--dry-run` (segment count, seconds, estimated cost) and honour `--max-seconds`. Never hard-code prices.
7. **Don't overclaim medically.** Simulations are approximations, not diagnostic tools. Keep disclaimers from `docs/conditions.md` in user-facing output/docs.
8. Never commit media, except small samples in `examples/` (images, and clips of a few seconds) and the style images in `src/vision_assist/conditions/styles/`. Keep local media in `data/` (gitignored). Tests generate their own synthetic frames.

## Working agreements

- Small, focused commits; imperative subject lines.
- Prefer pure functions for frame transforms (`ndarray -> ndarray`) so they are trivially testable.
- Ask or record in `docs/roadmap.md` (Open questions) rather than guessing on product decisions.
- New architectural decision ⇒ add `docs/decisions/NNNN-title.md`.
- Don't add dependencies without noting why in the PR/commit.

## FLUX video model

FLUX 3.1 Video exists (https://docs.bfl.ai/flux_3_1/flux31_video_overview): MP4 at 24 fps with audio, 5-20 s per request, video editing via `references`. A dedicated FLUX Video Edit tool takes clips of up to 15 s, but no reference images, so we use 3.1 Video. Long videos are therefore **segmented, edited per segment, and stitched**. See `docs/decisions/0001-flux-backend-and-video-strategy.md`, `docs/decisions/0002-style-images.md`, and `docs/flux-integration.md`. Any BFL doc page can be fetched as Markdown by appending `.md`; the index is at https://docs.bfl.ai/llms.txt. Re-verify request fields there before implementing, since they change.

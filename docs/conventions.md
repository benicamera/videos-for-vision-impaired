# Conventions

## Python

- Python ≥ 3.11, `src/` layout, package `vision_assist`.
- Full type hints; `mypy --strict` clean. Use `numpy.typing.NDArray[np.uint8]` for frames.
- `ruff` for lint and format (line length 100). No unused code, and no commented-out blocks.
- `pydantic` v2 models for all config and report schemas; no free-form dicts crossing module boundaries.
- Prefer small pure functions. I/O (ffmpeg, HTTP, disk) is isolated in `core/media.py`, `core/video.py`, `enhancement/flux_bfl.py` and `enhancement/cache.py` (planned).
- Logging via `logging` (no `print` outside the CLI layer). Progress via `rich` or `typer.progressbar` on stderr.
- Docstrings: one-line summary plus parameter semantics where not obvious (e.g. units, ranges).

## Tests

- `pytest`; tests mirror the source tree under `tests/`.
- Fixtures: tiny synthetic media generated at test time (e.g. a 64×64 gradient made with ffmpeg or numpy). Never commit media as a fixture.
- Categories: unit (filters, prompts, cache), property (monotonicity, determinism), integration (CLI via `typer.testing.CliRunner`; planned: `--backend fake`).
- Marks: `live` (real API; opt-in; planned).
- Required before merge: `ruff check`, `ruff format --check`, `mypy`, `pytest`.
- CI (`.github/workflows/ci.yml`) runs all four on pull requests and on `main`. The tests run on Ubuntu with Python 3.11 to 3.14 and on macOS with 3.14, and print a coverage report. The other checks use 3.11.

## Commands

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy src
uv run pytest
uv run vfvi --help
```

## Repository layout

```
AGENTS.md  README.md  LICENSE
docs/            specs and ADRs
src/vision_assist/
tests/
examples/        small sample images and clips: inputs and outputs of the commands
data/            gitignored: local media, caches, outputs
```

## Git

- Branch per task; focused commits with imperative subjects ("Add cataract bloom filter").
- Docs change together with behaviour.
- Never commit: media files (except small sample images and clips of a few seconds in `examples/`, and the style images), `.env`, API keys, cache directories.

## Docs

- Markdown, one topic per file, sentence-case headings.
- Each doc should say what is decided and what is only a sketch. Mark sketches clearly.
- Decisions with trade-offs go to `docs/decisions/NNNN-title.md` (context, decision, consequences).

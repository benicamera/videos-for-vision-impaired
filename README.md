# videos-for-vision-impaired

A Python CLI and data pipeline that makes video and images more accessible for people with visual impairments.

Given an input video or image, it can:

- **Enhance** it for a specific condition, either with classic filters that undo the simulated condition as far as the display allows, or (planned) by restyling it with FLUX 3.1 Video / FLUX Video Edit (image models for stills).
- **Simulate** the condition with deterministic, static filters, so you can preview what an affected viewer sees and compare before and after.

Supported conditions (initially):

| Condition | Simulation | Enhancement |
|---|---|---|
| Macular degeneration (central scotoma, distortion, lost contrast) | planned | planned |
| Cataract (haze, glare, yellowing, reduced contrast) | images and video | images and video, classic filters only |

> **Status:** early. Cataract simulation and classic enhancement work on images (PNG, JPEG) and video (MP4, MOV, MKV). Macular degeneration and FLUX enhancement are planned.
> Simulations are approximations for design and awareness. They are not medical devices or diagnostic tools.

## Usage

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/). Video also needs [FFmpeg](https://ffmpeg.org/) on `PATH`.

```bash
uv sync

# Simulate how a person with a cataract might see a photo (no network, deterministic)
uv run vfvi simulate photo.jpg --condition cataract --severity 0.6 -o out.jpg

# Counteract the same cataract with classic filters (no network, deterministic)
uv run vfvi enhance photo.jpg --condition cataract --severity 0.6 -o enhanced.jpg

# Both commands also take video, and keep its audio
uv run vfvi enhance clip.mp4 --condition cataract --severity 0.6 -o enhanced.mp4

# List the conditions
uv run vfvi conditions
```

Both commands also write a report beside the output, such as `out.jpg.report.json`, with the settings they used.

See [examples/](examples/README.md) for a photo before and after each command.

## Planned usage

```bash
# Enhance a video for macular degeneration with FLUX (needs BFL_API_KEY; billed per second)
vfvi enhance input.mp4 --condition macular-degeneration --dry-run   # cost estimate only
vfvi enhance input.mp4 --condition macular-degeneration -o out_enh.mp4

# Side-by-side: original | simulated-original | enhanced | simulated-enhanced
vfvi compare input.mp4 --condition cataract -o compare.mp4
```

See [docs/cli.md](docs/cli.md) for the full specification.

## Documentation

- [docs/architecture.md](docs/architecture.md): pipeline and module layout
- [docs/cli.md](docs/cli.md): command reference
- [docs/conditions.md](docs/conditions.md): the supported conditions and their parameters
- [docs/simulation.md](docs/simulation.md): static filters
- [docs/enhancement.md](docs/enhancement.md): the classic baseline and FLUX-based enhancement
- [docs/flux-integration.md](docs/flux-integration.md): BFL API notes
- [docs/conventions.md](docs/conventions.md): code style and testing
- [docs/roadmap.md](docs/roadmap.md): milestones and open questions
- [docs/decisions/](docs/decisions/): architecture decision records

AI coding agents: start with [AGENTS.md](AGENTS.md).

## Requirements

Python 3.11+. Video needs `ffmpeg` and `ffprobe` on `PATH`, and FLUX enhancement will need a BFL API key (`BFL_API_KEY`). Simulation and classic enhancement need no key.

## License

See [LICENSE](LICENSE).

# videos-for-vision-impaired

A Python CLI and data pipeline that makes video and images more accessible for people with visual impairments.

Given an input video or image, it can:

- **Enhance** it for a specific condition either with classic filters that undo the simulated condition as far as the display allows, or by restyling it with FLUX (paid, FLUX 3.1 Image for stills and FLUX Video Edit for clips of up to 15 seconds).
- **Simulate** the condition with deterministic, static filters, so you can preview what an affected viewer sees and compare before and after.

Supported conditions (initially):

| Condition | Simulation | Enhancement |
|---|---|---|
| Macular degeneration (central scotoma, distortion, lost contrast) | images and video | images and short clips, FLUX only |
| Cataract (haze, glare, yellowing, reduced contrast) | images and video | images and video with classic filters, images and short clips with FLUX |

> **Status:** early. Simulation of both conditions and classic enhancement for cataract work on PNG and JPEG images and on MP4, MOV, and MKV video. FLUX enhancement works for both conditions on images. For clips it has only been tried on the real API with one [3-second example](examples/README.md#flux-enhancement-of-a-clip).
> Simulations are approximations for design and awareness. They are not medical devices or diagnostic tools.

## Usage

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/). Video also needs `ffmpeg` and `ffprobe` on `PATH`.

```bash
uv sync

# Simulate how a person with a cataract might see a photo (no network, deterministic)
uv run vfvi simulate photo.jpg --condition cataract --severity 0.6 -o out.jpg

# Simulate how a person with macular degeneration might see it
uv run vfvi simulate photo.jpg --condition macular-degeneration --severity 0.6 -o out_amd.jpg

# Simulate a video, keeping its audio
uv run vfvi simulate input.mp4 --condition cataract --severity 0.6 -o out.mp4

# Counteract the same cataract with classic filters. This also takes images and video
uv run vfvi enhance photo.jpg --condition cataract --severity 0.6 -o enhanced.jpg

# Enhance for macular degeneration with FLUX. This needs BFL_API_KEY and costs money
uv run vfvi enhance photo.jpg --condition macular-degeneration --backend bfl --dry-run
uv run vfvi enhance photo.jpg --condition macular-degeneration --backend bfl --focus -o enhanced.png

# List the conditions
uv run vfvi conditions
```

Both commands also write a report beside the output, such as `out.jpg.report.json`, with the settings they used.

See [examples/](examples/README.md) for a photo before and after each command.

## Planned usage

```bash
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

Python 3.11+, and `ffmpeg` for video. FLUX enhancement needs a BFL API key (`BFL_API_KEY`). Simulation and classic enhancement need no key.

## License

See [LICENSE](LICENSE).

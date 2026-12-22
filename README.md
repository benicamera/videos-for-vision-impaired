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

> **Status:** early. Simulation of both conditions and classic enhancement for cataract work on PNG and JPEG images and on MP4, MOV, and MKV video. FLUX enhancement works for both conditions on images. For clips it has only been tried on the real API with two short examples: a [3-second clip](examples/README.md#flux-enhancement-of-a-clip) and the [demo below](#demo-a-penalty-goal).
> Simulations are approximations for design and awareness. They are not medical devices or diagnostic tools.

## Demo: a penalty goal

One 5-second clip through every mode. The effects differ a lot, and **FLUX can change what happens in the picture**, so compare each result with the original.

![Eight versions of the same penalty kick side by side: original, classic cataract filter, and six FLUX edits](examples/goal/overview.webp)

<details>
<summary>The same versions as seen with the condition (simulated)</summary>

![The penalty kick blurred for cataract, and with a dark central spot for macular degeneration, before and after each enhancement](examples/goal/overview_simulated.webp)

</details>

| Version | Enhanced | Seen with the condition (simulated) |
|---|---|---|
| Original, for cataract | [video](examples/goal/original.mp4) | [video](examples/goal/sim_cataract.mp4) |
| Original, for macular degeneration | [video](examples/goal/original.mp4) | [video](examples/goal/sim_macular-degeneration.mp4) |
| Cataract, classic filters (free) | [video](examples/goal/classic_cataract.mp4) | [video](examples/goal/classic_cataract_sim.mp4) |
| Cataract, FLUX | [video](examples/goal/flux_cataract.mp4) | [video](examples/goal/flux_cataract_sim.mp4) |
| Cataract, FLUX with `--focus` | [video](examples/goal/flux_cataract_focus.mp4) | [video](examples/goal/flux_cataract_focus_sim.mp4) |
| Macular degeneration, `photo` | [video](examples/goal/flux_md_photo.mp4) | [video](examples/goal/flux_md_photo_sim.mp4) |
| Macular degeneration, `photo` with `--focus` | [video](examples/goal/flux_md_photo_focus.mp4) | [video](examples/goal/flux_md_photo_focus_sim.mp4) |
| Macular degeneration, `outline` | [video](examples/goal/flux_md_outline.mp4) | [video](examples/goal/flux_md_outline_sim.mp4) |
| Macular degeneration, `outline` with `--focus` | [video](examples/goal/flux_md_outline_focus.mp4) | [video](examples/goal/flux_md_outline_focus_sim.mp4) |

What we saw in single frames (one run each):

- `outline` with `--focus` is the clearest: the crowd and adverts are gone, players have dark edges, and shirt colours stay.
- `outline` without `--focus` changes Ecuador's yellow shirts to light blue.
- `photo` with `--focus` keeps the crowd, adds a player who is not there, and moves another.
- Without `--focus`, FLUX changes little for cataract and for `photo`.

Source: [2022 FIFA World Cup's first goal](https://commons.wikimedia.org/wiki/File:2022_FIFA_World_Cup's_first_goal_by_Enner_Valencia_of_Ecuador_against_Qatar.webm) by Mehr News Agency, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), trimmed and edited. [Details and commands](examples/README.md#penalty-goal-every-mode).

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

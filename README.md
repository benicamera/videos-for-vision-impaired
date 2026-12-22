# videos-for-vision-impaired

A Python CLI and data pipeline that makes video and images more accessible for people with visual impairments.

Given an input video or image, it can:

- **Enhance** it for a specific condition by restyling it with FLUX 3.1 Video / FLUX Video Edit (image models for stills) (e.g. higher contrast, edge emphasis, re-centred detail).
- **Simulate** the condition with deterministic, static filters, so you can preview what an affected viewer sees and compare before and after.

Supported conditions (initially):

| Condition | Simulation | Enhancement |
|---|---|---|
| Macular degeneration (central scotoma, distortion, lost contrast) | planned | planned |
| Cataract (haze, glare, yellowing, reduced contrast) | planned | planned |

> **Status:** planning. The repository contains documentation only, with no code yet.
> Simulations are approximations for design and awareness. They are not medical devices or diagnostic tools.

## Planned usage

```bash
# Simulate how a cataract patient might see a video (no network, deterministic)
vfvi simulate input.mp4 --condition cataract --severity 0.6 -o out_sim.mp4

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
- [docs/enhancement.md](docs/enhancement.md): FLUX-based enhancement
- [docs/flux-integration.md](docs/flux-integration.md): BFL API notes
- [docs/conventions.md](docs/conventions.md): code style and testing
- [docs/roadmap.md](docs/roadmap.md): milestones and open questions
- [docs/decisions/](docs/decisions/): architecture decision records

AI coding agents: start with [AGENTS.md](AGENTS.md).

## Requirements (target)

Python 3.11+, `ffmpeg` on `PATH`, and a BFL API key (`BFL_API_KEY`) for enhancement. Simulation needs no key.

## License

See [LICENSE](LICENSE).

# Examples

## Cataract simulation

| Input | Output, severity 0.6 |
|---|---|
| ![Rocket on a launch pad at dusk, with bright pad lights](rocket.jpg) | ![The same photo, blurred, hazy and yellowed, with glowing lights](rocket_cataract.jpg) |

Regenerate the output and its report from the repository root:

```bash
uv run vfvi simulate examples/rocket.jpg -c cataract -s 0.6 -o examples/rocket_cataract.jpg
```

## Classic cataract enhancement

The enhanced photo is meant to be seen through the cataract. Compare its simulated view with the simulated view of the original above.

| Enhanced, severity 0.6 | Simulated view of the enhanced photo |
|---|---|
| ![The same photo with higher contrast, sharper edges and a bluer sky](rocket_enhanced.jpg) | ![The enhanced photo, blurred by the simulation, with a blue sky and clearer towers](rocket_enhanced_cataract.jpg) |

Regenerate both and their reports from the repository root:

```bash
uv run vfvi enhance examples/rocket.jpg -c cataract -s 0.6 -o examples/rocket_enhanced.jpg
uv run vfvi simulate examples/rocket_enhanced.jpg -c cataract -s 0.6 -o examples/rocket_enhanced_cataract.jpg
```

## Macular degeneration simulation

| Input | Output, severity 0.6 |
|---|---|
| ![Rocket on a launch pad at dusk, with bright pad lights](rocket.jpg) | ![The same photo with a dim grey blur over the middle of the rocket, and bent lines around it](rocket_macular_degeneration.jpg) |

Regenerate the output and its report from the repository root:

```bash
uv run vfvi simulate examples/rocket.jpg -c macular-degeneration -s 0.6 -o examples/rocket_macular_degeneration.jpg
```

## FLUX enhancement of a clip

![The same clip three times: original, photo with a darker floor, and outline as a drawing with thick outlines](warehouse_comparison.gif)

The preview is also available as a [video](warehouse_comparison.mp4).

- Input: [warehouse.mp4](warehouse.mp4), 3 seconds of a worker walking through a warehouse
- Output, severity 1: [warehouse_enhanced.mp4](warehouse_enhanced.mp4), with a darker floor and the same scene. The effect is mild.
- Output with `--look outline`, severity 1: [warehouse_enhanced_outline.mp4](warehouse_enhanced_outline.mp4), a drawing with thick outlines. The effect is strong, but some details changed: the hazard tape lost its stripes, and the fire extinguisher is grey.
- Output for cataract, severity 1: [warehouse_enhanced_cataract.mp4](warehouse_enhanced_cataract.mp4), with clearer colours and more contrast, but darker.

[Trial results](../docs/enhancement.md#trial-results) has the details.

These commands need `BFL_API_KEY` and **cost money**. FLUX gives a slightly different result each time. Add `--dry-run` to only see what would be sent.

```bash
uv run vfvi enhance examples/warehouse.mp4 -c macular-degeneration -s 1 --backend bfl -o examples/warehouse_enhanced.mp4
uv run vfvi enhance examples/warehouse.mp4 -c macular-degeneration -s 1 --backend bfl --look outline -o examples/warehouse_enhanced_outline.mp4
uv run vfvi enhance examples/warehouse.mp4 -c cataract -s 1 --backend bfl -o examples/warehouse_enhanced_cataract.mp4
```

## Penalty goal, every mode

The [main README](../README.md#demo-a-penalty-goal) shows all versions. The files are in [goal/](goal/).

Free and deterministic (for a `_sim` file of an enhanced clip, run `simulate` on that clip with its condition at severity 0.6):

```bash
uv run vfvi simulate examples/goal/original.mp4 -c cataract -s 0.6 -o examples/goal/sim_cataract.mp4
uv run vfvi simulate examples/goal/original.mp4 -c macular-degeneration -s 0.6 -o examples/goal/sim_macular-degeneration.mp4
uv run vfvi enhance examples/goal/original.mp4 -c cataract -s 0.6 -o examples/goal/classic_cataract.mp4
```

These need `BFL_API_KEY` and **cost money**. FLUX gives a slightly different result each time:

```bash
uv run vfvi enhance examples/goal/original.mp4 -c cataract -s 1 --backend bfl -o examples/goal/flux_cataract.mp4
uv run vfvi enhance examples/goal/original.mp4 -c cataract -s 1 --backend bfl --focus -o examples/goal/flux_cataract_focus.mp4
uv run vfvi enhance examples/goal/original.mp4 -c macular-degeneration -s 1 --backend bfl -o examples/goal/flux_md_photo.mp4
uv run vfvi enhance examples/goal/original.mp4 -c macular-degeneration -s 1 --backend bfl --focus -o examples/goal/flux_md_photo_focus.mp4
uv run vfvi enhance examples/goal/original.mp4 -c macular-degeneration -s 1 --backend bfl --look outline -o examples/goal/flux_md_outline.mp4
uv run vfvi enhance examples/goal/original.mp4 -c macular-degeneration -s 1 --backend bfl --look outline --focus -o examples/goal/flux_md_outline_focus.mp4
```

## Limits and source

The simulations are approximations. They are not medical devices and must not be used for diagnosis.

`rocket.jpg` is a [SpaceX photo](https://www.flickr.com/photos/spacexphotos/16511594820/) released into the public domain. The copy comes from the [scikit-image sample data](https://github.com/scikit-image/scikit-image/blob/v0.24.0/skimage/data/rocket.jpg).

`warehouse.mp4` is cut from `worker-zone-detection.mp4` in Intel's [sample-videos](https://github.com/intel-iot-devkit/sample-videos), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: seconds 3 to 6 only, scaled to 1280x720, 24 fps, no audio. `warehouse_enhanced.mp4`, `warehouse_enhanced_outline.mp4`, and `warehouse_enhanced_cataract.mp4` are AI edits of that cut, made with FLUX. `warehouse_comparison.mp4` and `warehouse_comparison.gif` show the cut and the two edits for macular degeneration side by side. The same licence and credit apply to all of them.

`goal/original.mp4` is seconds 8.5 to 13.5 of the 480p version of [2022 FIFA World Cup's first goal](https://commons.wikimedia.org/wiki/File:2022_FIFA_World_Cup's_first_goal_by_Enner_Valencia_of_Ecuador_against_Qatar.webm) by Mehr News Agency (Mehdi Mortazavian), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: trimmed and re-encoded. The other files in `goal/` are filtered or AI-edited (FLUX) versions of it, and the same licence and credit apply. Some FLUX edits fade or remove the on-screen Mehr News logo. The licence is the agency's own and may not cover FIFA's rights in the match.

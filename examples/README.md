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

## Limits and source

The simulations are approximations. They are not medical devices and must not be used for diagnosis.

`rocket.jpg` is a [SpaceX photo](https://www.flickr.com/photos/spacexphotos/16511594820/) released into the public domain. The copy comes from the [scikit-image sample data](https://github.com/scikit-image/scikit-image/blob/v0.24.0/skimage/data/rocket.jpg).

`warehouse.mp4` is cut from `worker-zone-detection.mp4` in Intel's [sample-videos](https://github.com/intel-iot-devkit/sample-videos), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: seconds 3 to 6 only, scaled to 1280x720, 24 fps, no audio. `warehouse_enhanced.mp4`, `warehouse_enhanced_outline.mp4`, and `warehouse_enhanced_cataract.mp4` are AI edits of that cut, made with FLUX. `warehouse_comparison.mp4` and `warehouse_comparison.gif` show the cut and the two edits for macular degeneration side by side. The same licence and credit apply to all of them.

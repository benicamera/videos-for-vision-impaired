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

## Limits and source

The simulations are approximations. They are not medical devices and must not be used for diagnosis.

`rocket.jpg` is a [SpaceX photo](https://www.flickr.com/photos/spacexphotos/16511594820/) released into the public domain. The copy comes from the [scikit-image sample data](https://github.com/scikit-image/scikit-image/blob/v0.24.0/skimage/data/rocket.jpg).

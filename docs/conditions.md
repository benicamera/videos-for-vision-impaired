# Conditions

Each condition is a plugin implementing the `Condition` protocol (`docs/architecture.md`). `severity ∈ [0, 1]`.

> **Disclaimer (must appear in `vfvi conditions` output and in report files):** Simulations are approximations for awareness and design purposes. Real experience varies widely between individuals and is not captured by a single slider. This tool is not a medical device and must not be used for diagnosis.

## Macular degeneration (AMD)

Damage to the macula causes loss of **central** vision while peripheral vision is retained.

Visual effects in the simulation:

| Effect | Description | Parameter driver |
|---|---|---|
| Central scotoma | Dim, grey, blurred patch at the point of fixation | radius grows linearly with severity, from 5% to 30% of the frame's short side; opacity ∝ √severity; soft edge |
| Metamorphopsia | Straight lines look wavy in and around the scotoma | smooth displacement field, amplitude ∝ severity |
| Contrast loss | Reduced contrast in and around the scotoma | blend toward the local mean, weight ∝ severity |
| Colour desaturation | Weaker colour in and around the scotoma | blend toward the luminance, weight ∝ severity |

The rest of the frame does not change. The brain may fill in a scotoma with its surroundings ("perceptual completion"). The simulation does not model that. `docs/simulation.md` has the exact values.

Enhancement goals: keep important content (faces, text, action) away from the central scotoma zone is not feasible for generic video, so the planned strategy is: strong edges and local contrast, larger/thicker details, reduced fine texture, simplified high-contrast rendering of important subjects. See `docs/enhancement.md`.

Gaze: the scotoma is anchored to the viewer's fixation, not the frame. The simulation assumes that the viewer looks at the frame centre. A `--gaze X,Y` flag to change that is planned.

## Cataract

Clouding of the lens scatters light.

| Effect | Description | Parameter driver |
|---|---|---|
| Diffuse blur | Overall loss of sharpness | Gaussian σ ∝ severity |
| Contrast reduction | Washed-out look | blend toward the mean luminance |
| Yellow/brown tint | Reduced blue sensitivity | shift toward warm; blue channel attenuated |
| Glare / veiling light | Bright sources bloom and halo; low sun is very disabling | soft threshold on bright pixels, blend toward their large-radius blur |
| Reduced night vision | Dark regions crushed | gamma above 1 in linear light |

`docs/simulation.md` has the exact values.

Enhancement goals: raise local contrast, boost saturation of blue/green hues, reduce bright-source glare (tone-map highlights), crisp edges. The classic baseline inverts each effect in the table. See `docs/enhancement.md`.

## Adding a condition

1. Create `conditions/<name>.py` implementing `Condition`. Write its own `enhancement_prompts`, at least one (the first is the default), with positive phrasing, `strength(severity)`, and `edit_prompt` to add the shared parts (see `docs/enhancement.md`). Add an `enhance` method to offer it in `vfvi enhance` too.
2. Register it in `conditions/registry.py`.
3. Document effects and parameter mapping here.
4. Add tests that each effect grows with severity. `tests/conditions/test_every_condition.py` already checks every registered condition for the severity 0 copy, determinism, an unmodified input, and resolution independence. `tests/enhancement/test_prompts.py` checks its prompts.

Candidates later: glaucoma (tunnel vision), diabetic retinopathy (floaters/patches), colour-vision deficiency (protan/deutan/tritan).

# Conditions

Each condition is a plugin implementing the `Condition` protocol (`docs/architecture.md`). `severity ∈ [0, 1]`.

> **Disclaimer (must appear in `vfvi conditions` output and in report files):** Simulations are approximations for awareness and design purposes. Real experience varies widely between individuals and is not captured by a single slider. This tool is not a medical device and must not be used for diagnosis.

## Macular degeneration (AMD)

Damage to the macula causes loss of **central** vision while peripheral vision is retained.

Visual effects to model:

| Effect | Description | Parameter driver |
|---|---|---|
| Central scotoma | Dark/blurred/greyed region at the point of fixation; may be filled in by the brain ("perceptual completion") | radius ∝ severity (≈ 5% → 30% of the frame's short side); soft edge |
| Metamorphopsia | Straight lines look wavy/distorted near the scotoma | low-frequency displacement field, amplitude ∝ severity |
| Contrast loss | Reduced contrast sensitivity, especially in the affected region | blend toward local mean |
| Colour desaturation | Mild, in the central region | optional, severity-scaled |

Enhancement goals: keep important content (faces, text, action) away from the central scotoma zone is not feasible for generic video, so the strategy is: strong edges and local contrast, larger/thicker details, reduced fine texture, simplified high-contrast rendering of important subjects. See `docs/enhancement.md`.

Gaze: the scotoma is anchored to the viewer's fixation, not the frame. Default is frame centre; `--gaze X,Y` overrides.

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

1. Create `conditions/<name>.py` implementing `Condition`, with both `simulate` and `enhance`.
2. Register it in `conditions/registry.py`.
3. Document effects and parameter mapping here.
4. Add tests: severity 0 is (near-)identity; monotonic effect with severity; determinism.

Candidates later: glaucoma (tunnel vision), diabetic retinopathy (floaters/patches), colour-vision deficiency (protan/deutan/tritan).

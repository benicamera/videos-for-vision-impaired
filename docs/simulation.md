# Static simulation filters

Simulation is deterministic, AI-free, and runs per frame (`ndarray -> ndarray`). It lives in `simulation/filters.py` as composable primitives; each condition composes them in a fixed order.

The cataract filters are implemented. `radial_mask`, `apply_scotoma`, `warp_displacement`, and the AMD order are sketches.

## Primitives

| Primitive | Signature (sketch) | Notes |
|---|---|---|
| `gaussian_blur` | `(img, sigma)` | `cv2.GaussianBlur`; sigma scales with image size, not pixels. Wide blurs run on a reduced copy, because the cost grows with sigma |
| `adjust_contrast` | `(img, factor)` | scale around the mean luminance |
| `tint` | `(img, rgb_gain)` | per-channel gain in linear light |
| `bloom` | `(img, source, threshold, radius, strength)` | soft bright pass on `source` → big blur → blend `img` toward the glow. The weight rises from 0 at `threshold` to 1 at full brightness |
| `radial_mask` | `(shape, center, radius, softness)` | float mask 0..1 |
| `apply_scotoma` | `(img, mask, fill)` | `fill` ∈ `grey`, `blur`, `inpaint` (perceptual completion) |
| `warp_displacement` | `(img, mask, amplitude, scale, seed)` | smooth noise displacement field for metamorphopsia |
| `remove_bloom` | `(img, source, threshold, radius, strength)` | inverse of `bloom`, for enhancement |
| `sharpen` | `(img, sigma)` | partial inverse of `gaussian_blur`, for enhancement: add back what a blur of `sigma` removes |
| `shadow_crush` | `(img, gamma)` | raise linear light to `gamma`; reduced night vision |

## Rules

- Use a `cv2` or PIL function when one does the step. Write `numpy` only for steps that neither covers in float linear light, such as sRGB encoding and the bloom blend. PIL's filters mostly work on 8-bit images, so they fit only outside linear light.
- Work in **linear light** in every filter (convert from sRGB, convert back). Document where a primitive deliberately skips this.
- Sizes (σ, radii) are relative to `min(H, W)` so results look the same at any resolution.
- Anything stochastic takes an explicit `seed`. Displacement fields are generated **once per video** and reused every frame, so the distortion doesn't shimmer. Slow temporal drift is optional and is also seeded.
- Video frames are filtered one by one. `adjust_contrast` uses the mean luminance of each frame, so a large bright object that enters the scene shifts the rest of the picture slightly.
- Severity 0 must return the input unchanged (bit-exact for the identity path).
- Order matters. Cataract: tint → contrast → blur → bloom → shadow crush. AMD: warp → contrast loss → scotoma.

## Cataract pipeline

`severity` is `s`. This is what `conditions/cataract.py` does:

```python
def simulate(frame, s):
    if s == 0:
        return frame.copy()
    light = tint(to_linear(frame), gain=lerp((1, 1, 1), (1, 0.82, 0.45), s))
    x = adjust_contrast(light, factor=lerp(1, 0.55, s))
    x = gaussian_blur(x, sigma=0.012 * s)
    x = bloom(x, source=light, threshold=0.8, radius=0.05, strength=0.6 * s)
    x = shadow_crush(x, gamma=lerp(1, 1.2, s))
    return to_srgb(x)
```

- **Bloom reads the tinted light from before the contrast step.** Contrast loss pulls highlights below the threshold, so a bright pass after it would make glare vanish as severity rises.
- **Bloom blends, it does not add.** An added glow clips large white areas, such as paper or snow, and they lose their yellow tint.
- **The tint is stronger than it looks.** The contrast step mixes in neutral grey, which dilutes it.
- **Blur is proportional to severity**, so it starts from zero. A larger sigma hides the haze and glare.

The constants were tuned by eye on a few photos, not against published simulations or clinician feedback. Do that before relying on them, and record new values here. The classic enhancement inverts the same constants, so a change here changes the baseline too.

## Testing

Tests generate synthetic frames (edge, lamp on black, uniform grey, noise) and check properties:

- severity 0 is bit-exact, output is deterministic, and the input is not modified
- contrast and sharpness fall, and tint and halo grow, as severity rises
- the result does not depend on resolution, within a tolerance

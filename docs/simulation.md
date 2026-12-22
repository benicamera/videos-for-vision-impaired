# Static simulation filters

Simulation is deterministic, AI-free, and runs per frame (`ndarray -> ndarray`). It lives in `simulation/filters.py` as composable primitives; each condition composes them in a fixed order.

The filters below and the pipelines for cataract and macular degeneration (AMD) are implemented for images and video. Video runs the same filters on each frame.

## Primitives

| Primitive | Signature | Notes |
|---|---|---|
| `gaussian_blur` | `(img, sigma)` | `cv2.GaussianBlur`; sigma scales with image size, not pixels. Wide blurs run on a reduced copy, because the cost grows with sigma |
| `adjust_contrast` | `(img, factor)` | scale around the mean luminance |
| `tint` | `(img, gain)` | per-channel RGB gain in linear light |
| `desaturate` | `(img)` | replace each channel with the luminance |
| `bloom` | `(img, source, threshold, radius, strength)` | soft bright pass on `source` → big blur → blend `img` toward the glow. The weight rises from 0 at `threshold` to 1 at full brightness |
| `radial_mask` | `(shape, radius, softness)` | mask that is 1 at the image centre, one half at `radius`, and 0 further out. The smooth ramp is `softness` wide |
| `mix` | `(img, target, weight)` | blend `img` toward `target` by a per-pixel weight |
| `warp` | `(img, mask, amplitude, scale, seed)` | shift pixels along smooth seeded noise, for metamorphopsia. `mask` scales the shift and `scale` is the width of the waves |
| `remove_bloom` | `(img, source, threshold, radius, strength)` | inverse of `bloom`, for enhancement |
| `sharpen` | `(img, sigma)` | partial inverse of `gaussian_blur`, for enhancement: add back what a blur of `sigma` removes |
| `shadow_crush` | `(img, gamma)` | raise linear light to `gamma`; reduced night vision |

## Rules

- Use a `cv2` or PIL function when one does the step. Write `numpy` only for steps that neither covers in float linear light, such as sRGB encoding and the bloom blend. PIL's filters mostly work on 8-bit images, so they fit only outside linear light.
- Work in **linear light** in every filter (convert from sRGB, convert back). Document where a primitive deliberately skips this.
- Sizes (σ, radii) are relative to `min(H, W)` so results look the same at any resolution.
- Anything stochastic takes an explicit `seed`. The same seed and frame size give the same displacement field, so the distortion does not shimmer between video frames. Slow drift over time is a possible later option, also seeded.
- Video frames are filtered one by one. `adjust_contrast` uses the mean luminance of each frame, so a large bright object that enters the scene shifts the rest of the picture slightly.
- Severity 0 must return the input unchanged (bit-exact for the identity path).
- Order matters. Cataract: tint → contrast → blur → bloom → shadow crush. AMD: warp → local contrast loss → desaturation → scotoma.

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

## Macular degeneration pipeline

`severity` is `s`. This is what `conditions/macular_degeneration.py` does:

```python
def simulate(frame, s):
    if s == 0:
        return frame.copy()
    # Only the central square, side min(H, W). Every other pixel is copied.
    r = lerp(0.05, 0.30, s)
    affected = radial_mask(shape, radius=1.2 * r, softness=0.9 * r)
    scotoma = radial_mask(shape, radius=r, softness=r)
    x = warp(to_linear(square), affected, amplitude=0.03 * s, scale=0.12, seed=0)
    x = mix(x, gaussian_blur(x, sigma=0.04), affected * 0.6 * s)
    x = mix(x, desaturate(x), affected * 0.6 * s)
    fill = 0.35 * desaturate(gaussian_blur(x, sigma=0.08))
    x = mix(x, fill, scotoma * sqrt(s))
    return to_srgb(x)
```

- **Only the central square is processed.** Both masks reach 0 before its edge at every severity, so peripheral vision stays exactly as it was. The pattern does not depend on the aspect ratio. Long images also work, although `cv2.remap` fails when a side reaches 32,767 pixels.
- **The affected area is wider than the scotoma.** Bent lines and lost contrast stay visible around the patch.
- **The scotoma is a dimmed grey blur, not black.** A black disc would look like an object in the scene. The blur keeps some of the light around it, so the patch reads as missing detail.
- **The scotoma's opacity follows the square root of severity.** The patch is already noticeable at low severity, where it is small.
- **The centre and the seed are fixed.** The simulation assumes that the viewer looks at the frame centre. `--gaze` and `--seed` are planned.

The constants were tuned by eye on a photo, a grid, and a page of text. They have no clinical validation. Validate them before relying on them, and record new values here.

## Testing

Tests generate synthetic frames (edge, line, lamp on black, uniform colour, noise) and check these properties.

Every condition:

- severity 0 is bit-exact, output is deterministic, and the input is not modified
- the result does not depend on resolution, within a tolerance

Cataract:

- contrast and sharpness fall, and tint and halo grow, as severity rises

Macular degeneration:

- detail, brightness, and colour in the centre fall, and the affected area and the bend in straight lines grow, as severity rises
- pixels further from the centre than half the short side are bit-exact

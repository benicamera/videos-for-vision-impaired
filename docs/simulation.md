# Static simulation filters

Simulation is deterministic, AI-free, and runs per frame (`ndarray -> ndarray`). It lives in `simulation/filters.py` as composable primitives; each condition composes them in a fixed order.

## Primitives

| Primitive | Signature (sketch) | Notes |
|---|---|---|
| `gaussian_blur` | `(img, sigma)` | `cv2.GaussianBlur`; sigma scales with image size, not pixels |
| `adjust_contrast` | `(img, factor)` | scale around the mean luminance |
| `tint` | `(img, rgb_gain)` | per-channel gain in linear light |
| `bloom` | `(img, threshold, radius, strength)` | bright-pass → big blur → additive blend |
| `radial_mask` | `(shape, center, radius, softness)` | float mask 0..1 |
| `apply_scotoma` | `(img, mask, fill)` | `fill` ∈ `grey`, `blur`, `inpaint` (perceptual completion) |
| `warp_displacement` | `(img, mask, amplitude, scale, seed)` | smooth noise displacement field for metamorphopsia |
| `shadow_crush` | `(img, gamma)` | reduced night vision |

## Rules

- Work in **linear light** for blur, bloom, and tint (convert from sRGB, convert back). Document where a primitive deliberately skips this.
- Sizes (σ, radii) are relative to `min(H, W)` so results look the same at any resolution.
- Anything stochastic takes an explicit `seed`. Displacement fields are generated **once per video** and reused every frame, so the distortion doesn't shimmer. Slow temporal drift is optional and is also seeded.
- Severity 0 must return the input unchanged (bit-exact for the identity path).
- Order matters. Cataract: tint → contrast → blur → bloom → shadow crush. AMD: warp → contrast loss → scotoma.

## Example pseudo-code (cataract)

```python
def simulate(frame, severity, seed=0):
    x = to_linear(frame)
    x = tint(x, gain=lerp((1, 1, 1), (1.0, 0.9, 0.65), severity))
    x = adjust_contrast(x, factor=lerp(1.0, 0.55, severity))
    x = gaussian_blur(x, sigma=rel(0.004 + 0.012 * severity))
    x = bloom(x, threshold=0.8, radius=rel(0.05), strength=0.6 * severity)
    return to_srgb(x)
```

The numeric constants are starting points. Tune them against published simulations and clinician feedback, and record the final values in this file.

## Testing

- Golden-image tests on tiny synthetic frames (gradient, checkerboard, bright dot). Compare with a tolerance, not bit-exact, except for identity.
- Property tests: monotonicity (a higher severity gives a lower contrast or sharpness metric), determinism, resolution invariance (within tolerance).

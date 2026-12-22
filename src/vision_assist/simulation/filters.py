"""Deterministic image filters that conditions compose.

All filters are pure and take and return linear light. Displayable light is 0..1. The filters
that undo others may leave that range, and `to_srgb` clips to it. Sizes, such as `sigma` and
`radius`, are fractions of the image's short side, so a value looks the same at any resolution.
"""

import cv2
import numpy as np

from vision_assist.frames import FloatImage, Frame

_MAX_SIGMA_PX = 8.0

_LUMINANCE = np.array([[0.2126, 0.7152, 0.0722]], dtype=np.float32)

_CODES = np.arange(256) / 255
_SRGB_TO_LINEAR = np.where(
    _CODES <= 0.04045, _CODES / 12.92, ((_CODES + 0.055) / 1.055) ** 2.4
).astype(np.float32)


def to_linear(frame: Frame) -> FloatImage:
    """Decode sRGB code values to linear light."""
    return np.asarray(cv2.LUT(frame, _SRGB_TO_LINEAR), dtype=np.float32)


def to_srgb(img: FloatImage) -> Frame:
    """Encode linear light as sRGB code values."""
    x = np.clip(img, 0, 1)
    encoded = np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)
    return np.asarray(np.rint(encoded * 255), dtype=np.uint8)


def tint(img: FloatImage, gain: tuple[float, float, float]) -> FloatImage:
    """Multiply each RGB channel by its gain."""
    return np.asarray(cv2.transform(img, np.diag(gain)), dtype=np.float32)


def adjust_contrast(img: FloatImage, factor: float) -> FloatImage:
    """Scale each pixel's distance from the mean luminance by `factor`."""
    mean = cv2.mean(cv2.transform(img, _LUMINANCE))[0]
    return np.asarray(cv2.addWeighted(img, factor, img, 0, mean * (1 - factor)), dtype=np.float32)


def desaturate(img: FloatImage) -> FloatImage:
    """Replace each channel with the pixel's luminance."""
    return np.asarray(cv2.transform(img, _LUMINANCE.repeat(3, axis=0)), dtype=np.float32)


def gaussian_blur(img: FloatImage, sigma: float) -> FloatImage:
    """Blur with a Gaussian of standard deviation `sigma`."""
    height, width = img.shape[:2]
    sigma_px = sigma * min(height, width)
    # Cost grows with sigma. A wide blur leaves no fine detail, so a reduced copy will do.
    shrink = max(1.0, sigma_px / _MAX_SIGMA_PX)
    small = cv2.resize(
        img, (round(width / shrink), round(height / shrink)), interpolation=cv2.INTER_AREA
    )
    blurred = cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma_px / shrink), (width, height))
    return np.asarray(blurred, dtype=np.float32)


def sharpen(img: FloatImage, sigma: float) -> FloatImage:
    """Partly undo a `gaussian_blur` of the same `sigma`."""
    # One step only. Repeating it overshoots the displayable range and looks worse once clipped.
    return img + (img - gaussian_blur(img, sigma))


def bloom(
    img: FloatImage, source: FloatImage, threshold: float, radius: float, strength: float
) -> FloatImage:
    """Blend `img` toward the glow that the bright parts of `source` cast around them.

    A pixel starts to glow when its brightest channel passes `threshold` and glows fully at 1.
    """
    # Adding the glow instead would clip large white areas and lose their tint.
    light, weight = _glow(source, threshold, radius, strength)
    return img * (1 - weight) + light


def remove_bloom(
    img: FloatImage, source: FloatImage, threshold: float, radius: float, strength: float
) -> FloatImage:
    """Undo a `bloom` with the same `source` and parameters. `strength` must be below 1."""
    light, weight = _glow(source, threshold, radius, strength)
    return (img - light) / (1 - weight)


def _glow(
    source: FloatImage, threshold: float, radius: float, strength: float
) -> tuple[FloatImage, FloatImage]:
    """Return the light that the bright parts of `source` spread, and its blend weight."""
    red, green, blue = cv2.split(source)
    peak = cv2.max(cv2.max(red, green), blue)[..., np.newaxis]
    coverage = np.clip((peak - threshold) / (1 - threshold), 0, 1)
    glow = strength * gaussian_blur(np.concatenate([source * coverage, coverage], axis=2), radius)
    return glow[..., :3], glow[..., 3:]


def shadow_crush(img: FloatImage, gamma: float) -> FloatImage:
    """Raise to the power `gamma`. Above 1, shadows lose a larger share of light than highlights."""
    return np.asarray(cv2.pow(img, gamma), dtype=np.float32)


def radial_mask(shape: tuple[int, ...], radius: float, softness: float) -> FloatImage:
    """Return an (H, W, 1) mask that falls from 1 at the image centre to 0.

    It passes one half at `radius`. The smooth ramp between 1 and 0 is `softness` wide.
    """
    height, width = shape[:2]
    y, x = np.ogrid[:height, :width]
    distance = np.hypot(y - (height - 1) / 2, x - (width - 1) / 2) / min(height, width)
    ramp = np.clip((radius - distance) / softness + 0.5, 0, 1)
    return (ramp * ramp * (3 - 2 * ramp))[..., None].astype(np.float32)


def mix(img: FloatImage, target: FloatImage, weight: FloatImage) -> FloatImage:
    """Blend each pixel of `img` toward `target` by its `weight`, from 0 to 1."""
    return img * (1 - weight) + target * weight


def warp(
    img: FloatImage, mask: FloatImage, amplitude: float, scale: float, seed: int
) -> FloatImage:
    """Shift pixels by up to about `amplitude` times `mask`, in waves about `scale` wide."""
    height, width = img.shape[:2]
    side = min(height, width)
    cells = [max(1, round(length / side / scale)) for length in (height, width)]
    noise = np.random.default_rng(seed).uniform(-1, 1, (*cells, 2)).astype(np.float32)
    field = cv2.resize(noise, (width, height), interpolation=cv2.INTER_CUBIC)
    y, x = np.mgrid[:height, :width].astype(np.float32)
    source = np.stack([x, y], axis=2) + field * mask * amplitude * side
    warped = cv2.remap(img, source, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return np.asarray(warped, dtype=np.float32)

"""Array types shared by media I/O, filters, and conditions."""

import numpy as np
from numpy.typing import NDArray

Frame = NDArray[np.uint8]
"""An sRGB image of shape (H, W, 3), channels in RGB order."""

FloatImage = NDArray[np.float32]
"""A linear-light RGB image of shape (H, W, 3). Displayable values are 0..1."""

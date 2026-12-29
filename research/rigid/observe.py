"""Video masks and visible contour evidence. No pose labels."""
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import binary_dilation, binary_erosion

from research.push.observe import masks


@dataclass(frozen=True)
class Image:
    green: np.ndarray
    unknown: np.ndarray
    tip: np.ndarray | None
    width: float | None

    def cover(self, side):
        """Blank a half-plane in a fresh branch. The cut is not a real edge."""
        axis, high = divmod(side, 2)
        coordinate = np.nonzero(self.green)[1-axis]
        limit = int(np.quantile(coordinate, 0.65 if high else 0.35))
        plane = np.arange(self.green.shape[1-axis])
        cut = plane >= limit if high else plane <= limit
        if axis:
            cut = cut[:, None]
        return Image(self.green & ~cut, self.unknown | cut, self.tip, self.width), limit

    def evidence(self):
        y, x = np.nonzero(self.green)
        if len(x) < 200:
            return None
        center = np.array([x.mean(), y.mean()])
        edge = self.green & ~binary_erosion(self.green, border_value=1)
        if not edge.any():
            return None
        ey, ex = np.nonzero(edge & ~binary_dilation(self.unknown, iterations=3))
        return center, np.column_stack([ex, ey])


def extract(rgb):
    green, red = masks(rgb)
    g, r = (np.zeros(rgb.shape[:2], dtype=bool) for _ in range(2))
    g[green], r[red] = True, True
    y, x = red
    tip, width = None, None
    if len(x) >= 100:
        bottom = y.max()
        tip = np.array([np.median(x[y >= bottom-9]), bottom-5.0])
        row = x[y == bottom-6]
        if len(row):
            width = float(np.ptp(row)+1)
    return Image(g, r, tip, width)

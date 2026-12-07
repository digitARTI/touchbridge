from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

PointPair = Tuple[Tuple[float, float], Tuple[float, float]]  # ((u,v),(x,y))


def compute_affine(pairs: List[PointPair]) -> np.ndarray:
    """Compute affine transform from normalized device coords to screen coords.

    Returns matrix A (2x3) such that [x y]^T = A * [u v 1]^T
    """
    if len(pairs) < 3:
        raise ValueError("Need at least 3 calibration points")

    A = []
    b = []
    for (u, v), (x, y) in pairs:
        A.append([u, v, 1, 0, 0, 0])
        A.append([0, 0, 0, u, v, 1])
        b.extend([x, y])

    A = np.array(A)
    b = np.array(b)
    params, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
    return params.reshape(2, 3)


def apply_affine(u: float, v: float, mat: np.ndarray) -> Tuple[float, float]:
    vec = np.array([u, v, 1.0])
    xy = mat @ vec
    return float(xy[0]), float(xy[1])


@dataclass
class CalibrationState:
    pairs: List[PointPair] = field(default_factory=list)
    matrix: np.ndarray | None = None

    def add_pair(self, device_uv: Tuple[float, float], screen_xy: Tuple[float, float]):
        self.pairs.append((device_uv, screen_xy))
        if len(self.pairs) >= 3:
            self.matrix = compute_affine(self.pairs)

    def is_ready(self) -> bool:
        return self.matrix is not None

    def map_point(self, u: float, v: float) -> Tuple[float, float]:
        if self.matrix is None:
            # Fallback simple scaling assuming full screen
            return u, v
        return apply_affine(u, v, self.matrix)

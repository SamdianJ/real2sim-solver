"""Pinhole pose of the head camera fitted to the worktable."""

import math

import numpy as np
from scipy.spatial.transform import Rotation


def _pixels(v):
    fx, fy, elev, yaw, roll, x, y, z = v[:8]
    basis = (
        Rotation.from_euler("xyz", [math.pi / 2 - elev, 0, yaw]).as_matrix()
        @ Rotation.from_euler("z", roll).as_matrix()
    )
    return basis, np.array([x, y, z]), np.array([fx, -fy])

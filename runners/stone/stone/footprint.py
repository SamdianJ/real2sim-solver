"""Containment of deforming lower carton prisms against actual rotating walls."""

import numpy as np

# The short walls face along +x,-x, the long walls along +y,-y.
_INWARD = np.array([[1, 0], [-1, 0], [0, 1], [0, -1]], float)
_X_SIGN = np.array([-1, -1, 1, 1])
_Y_SIGN = np.array([-1, 1, -1, 1])


def margins(task, centers, rotations, indentation, angles):
    """Compute clearance using the occupied footprint *below* the actual rim.

    The core and both lower prisms have a bottom edge, the chamfer ends at
    toe_height, and vertical generatrices continue beyond the rim. Use their
    outer envelope at the bottom, chamfer and intersection with each rim plane.
    The walls are extended across the corner mitres, a conservative test.
    This test is meaningful in the near-upright regime; the environment has
    separate orientation, support, wall and velocity gates.
    """
    t = task
    core = t.width / 2 - t.lower_stroke - 0.0004
    side = t.width / 2 - indentation.reshape(-1, 2).repeat(2, axis=1)
    y = t.depth * 0.5 * _Y_SIGN
    base = centers - 0.5 * t.height * rotations[:, :, 2]
    long = base[:, None, :] + rotations[:, None, :, 1] * y[None, :, None]
    axis = rotations[:, None, :, 2]

    def at(x, z):
        return long + rotations[:, None, :, 0] * (x * _X_SIGN)[:, :, None] + axis * z

    foot = at(np.maximum(core, side - t.toe_width), 0.0)
    toe = at(np.maximum(core, side), t.toe_height + 0.00005)
    clearance = np.minimum(foot[:, :, 2], toe[:, :, 2]).min(axis=1) - t.floor / 2
    # Signed distance to the inward face. Its normal has a z component
    # whenever the hinge angle differs from pi/2.
    radius = np.array([t.tray_x, t.tray_x, t.tray_y, t.tray_y]) / 2
    s, c = np.sin(angles), np.cos(angles)
    hinge = (t.floor + t.board) / 2
    if t.gussets:
        from .gusset import dimensions

        rx, ry, e, _ = dimensions(t)
        hinge += e
        radius = np.array([rx, rx, ry, ry])
        normal_offset = np.array([-e, -e, e, e]) - t.board / 2
        top = hinge + t.tray_h * s + normal_offset * c
    else:
        top = hinge + t.tray_h * s - t.board * c / 2

    def distances(q):
        if t.gussets:
            return (
                (q[:, :, :2] @ _INWARD.T + radius) * s
                - (q[:, :, 2, None] - hinge) * c
                + normal_offset
            )
        return (
            (q[:, :, :2] @ _INWARD.T + radius) * s
            - (q[:, :, 2, None] - hinge) * c
            - t.board / 2
        )

    up = (axis[:, :, :2] @ _INWARD.T) * s - axis[:, :, 2, None] * c
    height = np.maximum(0.0, top - toe[:, :, 2, None]) / np.maximum(
        0.1, axis[:, :, 2, None]
    )
    edges = distances(toe)
    d = np.minimum(np.minimum(distances(foot), edges), edges + up * height)
    return d.min(axis=1).reshape(-1, 2, 2).min(axis=2), clearance

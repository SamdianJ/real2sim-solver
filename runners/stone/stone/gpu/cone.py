"""Conservative exclusion of opposite normals for a box and a small hull.

Let v be the unit measured normal. For any unit SAT candidate u satisfying
dot(u,v) < -0.99, |u+v| < sqrt(0.02). For any points x inside the hull and y
inside the box, the directed separation on u is at most dot(u,x-y), hence
at most -dot(v,x-y) + sqrt(0.02)*|x-y|. If a single box axis has a larger
gap, no maximizing SAT direction can be opposite. Otherwise do the full
test. This bound never removes a contact, adds one, or chooses a normal.
"""

from typing import Any

import warp as wp


@wp.func
def excludes_opposite(
    ra: wp.mat33d,
    rb: wp.mat33d,
    size: wp.vec3d,
    delta: wp.vec3d,
    points: wp.array(dtype=Any),
    first: int,
    n: int,
    measured: wp.vec3,
):
    v = wp.vec3d(wp.normalize(measured))
    local = wp.abs(wp.transpose(ra) * v)
    k = wp.where(local[0] > local[1], 0, 1)
    k = wp.where(local[k] > local[2], k, 2)
    axis = wp.normalize(wp.vec3d(ra[0, k], ra[1, k], ra[2, k]))
    direction = wp.transpose(rb) * axis
    radius = wp.dot(wp.abs(wp.transpose(ra) * axis), size)
    total = wp.vec3d(points[first])
    lo = wp.dot(direction, total)
    hi = lo
    for i in range(1, n):
        p = wp.vec3d(points[first + i])
        value = wp.dot(direction, p)
        total += p
        lo = wp.min(lo, value)
        hi = wp.max(hi, value)
    along = wp.dot(axis, delta)
    lower = wp.max(along + lo, -along - hi) - radius

    # The barycenter is inside any convex hull. Clamp the second point
    # to the actual local box, independent of the quality of the witnesses.
    x = delta + rb * (total / wp.float64(n))
    step = wp.min(size[0], wp.min(size[1], size[2]))
    y = wp.transpose(ra) * (x - v * step)
    for i in range(3):
        y[i] = wp.clamp(y[i], -size[i], size[i])
    diff = x - ra * y
    upper = -wp.dot(v, diff) + wp.float64(0.15) * wp.length(diff)
    # Extra room for fp32 input rotations and normalization. Non-finite
    # arithmetic cannot certify a direction.
    return (
        wp.isfinite(upper) and wp.isfinite(lower) and lower > upper + wp.float64(2.0e-6)
    )

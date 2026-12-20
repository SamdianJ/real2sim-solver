"""Independently check deep EPA results for pairs of small convex meshes.

The original two projections can disprove a penetration, but cannot establish
its value. The SAT variant instead checks every eligible deep witness against
the full set of face normals and edge products. A replacement needs a second GJK/EPA
solve and must match the independent axis and depth. MJWarp still clips
the features and solves all contact forces. No model-specific indices.
"""

# ruff: noqa: SIM102  (Warp static branches must disappear at compile time)
import warp as wp
from mujoco_warp._src import collision_gjk
from mujoco_warp._src.collision_core import Geom

# The native overflow bits of the checked MJWarp 4.1.0 ABI end at bit 12.
# Unrecoverable contacts invalidate the transition, including before reset.
INVALID_MESH_DEPTH = wp.constant(1 << 13)


@wp.func
def _bounds(g: Geom, direction: wp.vec3d):
    v = wp.transpose(wp.mat33d(g.rot)) * direction
    lo = wp.dot(wp.vec3d(g.vert[g.vertadr]), v)
    hi = lo
    for i in range(1, g.vertnum):
        x = wp.dot(wp.vec3d(g.vert[g.vertadr + i]), v)
        lo = wp.min(lo, x)
        hi = wp.max(hi, x)
    return lo, hi


@wp.func
def _compare(a: Geom, b: Geom, v: wp.vec3d, best: wp.float64, unit: wp.vec3d):
    if wp.length_sq(v) < wp.float64(1.0e-24):
        return best, unit
    axis = wp.normalize(v)
    a0, a1 = _bounds(a, axis)
    b0, b1 = _bounds(b, axis)
    delta = wp.dot(wp.vec3d(b.pos) - wp.vec3d(a.pos), axis)
    gap = delta + b0 - a1
    back = a0 - b1 - delta
    if gap > best:
        best = gap
        unit = axis
    if back > best:
        best = back
        unit = -axis
    return best, unit


@wp.func
def _edge(g: Geom, start: int, n: int, k: int):
    p = g.mesh_polyvert[start + k]
    q = g.mesh_polyvert[start + (k + 1) % n]
    # On a closed oriented boundary each undirected edge is visited twice.
    # Keep just one direction. Both signs are tested in _compare.
    if p >= q:
        return wp.vec3d()
    vector = wp.vec3d(g.vert[g.vertadr + q]) - wp.vec3d(g.vert[g.vertadr + p])
    return wp.mat33d(g.rot) * vector


@wp.func
def _separation(a: Geom, b: Geom):
    best = wp.float64(-1.0e30)
    unit = wp.vec3d()
    for i in range(a.mesh_polynum):
        axis = wp.mat33d(a.rot) * wp.vec3d(a.mesh_polynormal[a.mesh_polyadr + i])
        best, unit = _compare(a, b, axis, best, unit)
    for j in range(b.mesh_polynum):
        axis = wp.mat33d(b.rot) * wp.vec3d(b.mesh_polynormal[b.mesh_polyadr + j])
        best, unit = _compare(a, b, axis, best, unit)
    for i in range(a.mesh_polynum):
        f = a.mesh_polyadr + i
        na = a.mesh_polyvertnum[f]
        for u in range(na):
            ea = _edge(a, a.mesh_polyvertadr[f], na, u)
            if wp.length_sq(ea) == wp.float64(0.0):
                continue
            for j in range(b.mesh_polynum):
                h = b.mesh_polyadr + j
                nb = b.mesh_polyvertnum[h]
                for v in range(nb):
                    eb = _edge(b, b.mesh_polyvertadr[h], nb, v)
                    axis = wp.cross(ea, eb)
                    best, unit = _compare(a, b, axis, best, unit)
    return float(best), wp.vec3(unit)


@wp.func
def _contradiction(a: Geom, b: Geom, delta: wp.vec3, depth: float, tol: float):
    # Project on the local coordinate axis of each mesh closest to the
    # returned normal. These are cheap upper bounds on penetration even
    # on chamfered meshes where these axes are not the face normals.
    for i in range(2):
        mat = a.rot
        if i == 1:
            mat = b.rot
        aligned = wp.abs(wp.transpose(mat) * delta)
        k = wp.where(aligned[0] >= aligned[1], 0, 1)
        k = wp.where(aligned[k] >= aligned[2], k, 2)
        v = wp.vec3d(wp.vec3(mat[0, k], mat[1, k], mat[2, k]))
        bound, _axis = _compare(a, b, v, wp.float64(-1.0e30), wp.vec3d())
        if bound > wp.float64(depth + 4.0 * tol):
            return True
    return False


def _builder(submicron: bool, full_sat: bool = False, bidirectional: bool = False):
    @wp.func
    def _solve(
        tol: float,
        iterations: int,
        result: collision_gjk.GJKResult,
        a: Geom,
        b: Geom,
        ta: int,
        tb: int,
        vertices: wp.array[wp.vec3],
        ids: wp.array[int],
        face: wp.array[int],
        projection: wp.array[wp.vec3],
        norm2: wp.array[float],
        horizon: wp.array[int],
        warn: bool,
        world: int,
        overflow: wp.array[int],
    ):
        dist, count, p, q, index = collision_gjk.epa_phase(
            tol,
            iterations,
            result,
            a,
            b,
            ta,
            tb,
            vertices,
            ids,
            face,
            projection,
            norm2,
            horizon,
            warn,
            world,
            overflow,
        )
        # Filter only the *cost* of a check. Never clip penetration or omit a
        # candidate. This specialization is bound only to discrete mesh pairs.
        if (
            index < 0
            or count != 1
            or dist >= -128.0 * tol
            or a.margin != 0.0
            or b.margin != 0.0
            or a.vertnum < 4
            or a.vertnum > 24
            or b.vertnum < 4
            or b.vertnum > 24
            or a.mesh_polyadr < 0
            or b.mesh_polyadr < 0
            or a.mesh_polynum < 4
            or a.mesh_polynum > 32
            or b.mesh_polynum < 4
            or b.mesh_polynum > 32
        ):
            return dist, count, p, q, index
        if wp.static(not full_sat):
            if not _contradiction(a, b, p - q, dist, tol):
                return dist, count, p, q, index
        gap, normal = _separation(a, b)
        if wp.static(full_sat):
            if wp.abs(gap - dist) <= 4.0 * tol:
                return dist, count, p, q, index
        limit = tol
        required = tol
        if wp.static(submicron):
            # This pair already has a deep witness. A certified replacement
            # does not add a contact. For overlaps near zero, an absolute
            # tolerance alone can exceed the whole overlap. Require two
            # strict negative depths, a valid EPA face and agreement on the
            # displacement to within 10 percent, capped at the CCD tolerance.
            # An unresolved or separated case still rejects the transition.
            required = 0.0
            limit = wp.min(tol, -0.1 * gap)
        # For almost parallel thin meshes the native face can be too
        # shallow as well as too deep. Admit neither discrepancy. Retry
        # from the SAT axis in both cases, demanding the same independent
        # certificate on depth, direction, and witness displacement.
        discrepancy = gap - dist
        if wp.static(bidirectional):
            discrepancy = wp.abs(discrepancy)
        if gap < -required and discrepancy > 4.0 * tol:
            # Keep one GJK/EPA body in generated CUDA. Warp statically
            # unrolls range(8), duplicating the entire narrow phase.
            trial = int(0)  # noqa: UP018, RUF046
            while trial < 8:
                k = trial
                trial += 1
                seed = normal
                if k >= 2:
                    axis = k // 2 - 1
                    seed = wp.vec3(a.rot[0, axis], a.rot[1, axis], a.rot[2, axis])
                if k % 2:
                    seed = -seed
                other = collision_gjk.gjk(
                    tol, iterations, a, b, wp.vec3(0.0), seed, ta, tb, 0.0, True
                )
                if other.dim != 4 or other.separated or other.dist != 0.0:
                    continue
                a.index = other.index1
                b.index = other.index2
                depth, number, u, v, slot = collision_gjk.epa_phase(
                    tol,
                    iterations,
                    other,
                    a,
                    b,
                    ta,
                    tb,
                    vertices,
                    ids,
                    face,
                    projection,
                    norm2,
                    horizon,
                    warn,
                    world,
                    overflow,
                )
                if (
                    number == 1
                    and slot >= 0
                    and depth < -required
                    and wp.abs(depth - gap) <= limit
                    and wp.length((u - v) + gap * normal) <= limit
                    and wp.dot(wp.normalize(u - v), normal) > 0.99
                ):
                    wp.atomic_add(overflow, 2 * (overflow.shape[0] // 3) + world, 1)
                    return depth, number, u, v, slot
        # The original EPA face may have been overwritten. Retain its witness,
        # refuse to clip with stale scratch data, and flag this transition.
        wp.atomic_or(overflow, world, INVALID_MESH_DEPTH)
        return dist, count, p, q, -1

    return _solve


checked_epa = _builder(False)
precise_epa = _builder(True)
sat_strict_epa = _builder(False, True)
sat_epa = _builder(True, True)


bidirectional_epa = _builder(True, True, True)


def solver(submicron, full_sat, bidirectional=False):
    if bidirectional:
        if not (submicron and full_sat):
            raise ValueError("two-sided EPA requires full SAT")
        return bidirectional_epa
    if full_sat:
        return sat_epa if submicron else sat_strict_epa
    return precise_epa if submicron else checked_epa

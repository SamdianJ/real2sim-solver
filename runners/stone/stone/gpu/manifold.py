"""Condition a singular 4.1 CCD frame and optionally retry ambiguous EPA.

MJWarp forms one frame from the difference of witness points in slot 0.
On a grazing corner that difference can vanish in float32 while the same
clipped polygon has penetrating points. In that singular case alone,
permute one of those intact pairs into slot 0 before native frame creation.
The original GJK/EPA results, point midpoints, signed distances, multiplicity,
material mixing and per-point force solve are preserved by this permutation.

The separate retry option can recover previously missed manifolds. The
multi-axis path additionally rejects a reversed EPA solution only with
independent geometric evidence. In that case it recomputes both witnesses
and the clipped manifold. Flipping the frame at the old midpoint would
apply force at an incorrect location. No geometry names, prior impulses
or trajectory state are read.

This is an explicit numerical treatment. The baseline, native-contact
speed trials and same-state reference checks never use this specialization.
"""

# ruff: noqa: SIM102  (Warp removes the outer static branch at compile time)
import inspect
from contextlib import contextmanager
from copy import copy
from functools import cache
from types import FunctionType
from unittest.mock import patch

import warp as wp
from mujoco_warp._src import collision_convex, collision_driver, collision_gjk
from mujoco_warp._src.collision_core import Geom
from mujoco_warp._src.collision_gjk import multicontact as native_contacts
from mujoco_warp._src.types import GeomType, mat43

from .components import LOCK
from .cone import excludes_opposite


@wp.func
def pivot(n: int, a: mat43, b: mat43, d: wp.vec4):
    if n > 1 and wp.length_sq(a[0] - b[0]) == 0.0:
        index = int(0)  # noqa: UP018, RUF046 -- Warp loop variable
        best = float(0.0)  # noqa: UP018 -- Warp loop variable
        for i in range(1, n):
            delta = wp.length_sq(a[i] - b[i])
            if delta > best:
                best = delta
                index = i
        if index:
            pa = a[index]
            pb = b[index]
            gap = d[index]
            a[index] = a[0]
            b[index] = b[0]
            d[index] = d[0]
            a[0] = pa
            b[0] = pb
            d[0] = gap
    return a, b, d


@wp.func
def _conditioned(
    poly: wp.array[wp.vec3],
    clip: wp.array[wp.vec3],
    normals: wp.array[wp.vec3],
    offsets: wp.array[float],
    idx1: wp.array[int],
    idx2: wp.array[int],
    n1: wp.array[wp.vec3],
    n2: wp.array[wp.vec3],
    edge: wp.array[wp.vec3],
    end: wp.array[wp.vec3],
    f1: wp.array[wp.vec3],
    f2: wp.array[wp.vec3],
    vertices: wp.array[wp.vec3],
    ids: wp.array[int],
    face: int,
    p: wp.vec3,
    q: wp.vec3,
    gap: float,
    g1: Geom,
    g2: Geom,
    type1: int,
    type2: int,
):
    count, a, b, d = native_contacts(
        poly,
        clip,
        normals,
        offsets,
        idx1,
        idx2,
        n1,
        n2,
        edge,
        end,
        f1,
        f2,
        vertices,
        ids,
        face,
        p,
        q,
        gap,
        g1,
        g2,
        type1,
        type2,
    )
    x, y, z = pivot(count, a, b, d)
    return count, x, y, z


@wp.func
def _box_hull_axis(a: Geom, b: Geom, tol: float):
    """Double-precision SAT in the translated narrow-phase coordinates.

    Only used on ambiguous small box/hull pairs. Project the box analytically.
    The mesh face normals plus all chords crossed with the box edges contain
    every separating direction. Extra axes cannot enlarge the true minimum
    penetration of overlapping convex solids. For a retry we need proof
    of penetration beyond tol. As soon as any axis contradicts that
    assumption the maximum gap can never pass, so stop immediately.
    """
    ra, rb = wp.mat33d(a.rot), wp.mat33d(b.rot)
    delta = wp.vec3d(b.pos) - wp.vec3d(a.pos)
    best = wp.float64(-1.0e30)
    unit = wp.vec3d()
    nv, nf = b.vertnum, b.mesh_polynum
    for k in range(3 + nf + 3 * nv * nv):
        v = wp.vec3d()
        if k < 3:
            v = wp.vec3d(ra[0, k], ra[1, k], ra[2, k])
        elif k < 3 + nf:
            v = rb * wp.vec3d(b.mesh_polynormal[b.mesh_polyadr + k - 3])
        else:
            seq = k - 3 - nf
            i, j = (seq // 3) // nv, (seq // 3) % nv
            if i >= j:
                continue
            axis = seq % 3
            edge = wp.vec3d(b.vert[b.vertadr + i]) - wp.vec3d(b.vert[b.vertadr + j])
            v = wp.cross(wp.vec3d(ra[0, axis], ra[1, axis], ra[2, axis]), rb * edge)
        if wp.length_sq(v) < wp.float64(1.0e-24):
            continue
        v = wp.normalize(v)
        radius = wp.dot(wp.abs(wp.transpose(ra) * v), wp.vec3d(a.size))
        local = wp.transpose(rb) * v
        lo = wp.dot(local, wp.vec3d(b.vert[b.vertadr]))
        hi = lo
        for p in range(1, nv):
            coord = wp.dot(local, wp.vec3d(b.vert[b.vertadr + p]))
            lo = wp.min(lo, coord)
            hi = wp.max(hi, coord)
        along = wp.dot(delta, v)
        forward = along + lo - radius
        reverse = -along - hi - radius
        if forward > best:
            best = forward
            unit = v
        if reverse > best:
            best = reverse
            unit = -v
        if float(best) >= -tol:
            return float(best), wp.vec3()
    return float(best), wp.vec3(unit)


@cache
def _retry_builder(attempts, counted):
    @wp.func(module="unique")
    def _retry(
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
        # A non-separating tetrahedron can be classified as "on boundary"
        # during EPA initialization in fp32. Retry *only* that ambiguous case
        # on the discrete box-convex path. The shortest principal box axis is
        # independent of the original center-to-center guess.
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
        eligible = (
            ta == GeomType.BOX
            and tb == GeomType.MESH
            and a.margin == 0.0
            and b.margin == 0.0
            and result.dim == 4
            and not result.separated
            and result.dist == 0.0
            and count == 1
        )
        absent = eligible and dist == 0.0 and index < 0
        opposite = bool(False)  # noqa: UP018 -- Warp mutable control value
        direction = wp.vec3()
        gap = float(0.0)  # noqa: UP018 -- assigned inside a dynamic branch
        certified = bool(False)  # noqa: UP018 -- Warp mutable control value
        if wp.static(attempts > 1):
            small = (
                b.vertnum >= 4
                and b.vertnum <= 24
                and b.mesh_polyadr >= 0
                and b.mesh_polynum >= 4
                and b.mesh_polynum <= 32
            )
            suspicious = (
                eligible
                and index >= 0
                and dist < 0.0
                and wp.dot(b.pos - a.pos, p - q) < 0.0
            )
            if (
                small
                and suspicious
                and excludes_opposite(
                    wp.mat33d(a.rot),
                    wp.mat33d(b.rot),
                    wp.vec3d(a.size),
                    wp.vec3d(b.pos) - wp.vec3d(a.pos),
                    b.vert,
                    b.vertadr,
                    b.vertnum,
                    p - q,
                )
            ):
                return dist, count, p, q, index
            if small and (absent or suspicious):
                gap, direction = _box_hull_axis(a, b, tol)
                certified = True
                if gap >= -tol:
                    return dist, count, p, q, index
                # A rejected witness can be wrong in depth as well as sign.
                # Require the *new* search to match SAT in both respects.
                opposite = suspicious and wp.dot(wp.normalize(p - q), direction) < -0.99
        if absent or opposite:
            k = wp.where(a.size[0] <= a.size[1], 0, 1)
            k = wp.where(a.size[k] <= a.size[2], k, 2)
            # Start with the signed shortest axis. Additional searches, when
            # enabled, span both signs of each principal axis. Stop at the
            # first non-degenerate, sufficiently deep confirmation. The same
            # scratch buffers are safe because the original EPA had no face
            # or independent SAT rejected the face and both witnesses.
            trial = int(0)  # noqa: UP018, RUF046
            while trial < wp.static(attempts):
                j = (k + trial // 2) % 3
                axis = wp.vec3(a.rot[0, j], a.rot[1, j], a.rot[2, j])
                seed = axis * wp.where(wp.dot(b.pos - a.pos, axis) >= 0.0, 1.0, -1.0)
                if wp.static(attempts > 6):
                    if trial >= 6:
                        # Only an independently rejected, reversed face is
                        # eligible. SAT seeds two more *searches*, never a
                        # contact, an impulse, or a normal substitution.
                        if not (certified and opposite):
                            break
                        seed = direction
                if trial % 2:
                    seed = -seed
                trial += 1
                other = collision_gjk.gjk(
                    tol, iterations, a, b, wp.vec3(0.0), seed, ta, tb, 0.0, True
                )
                if other.dim == 4 and not other.separated and other.dist == 0.0:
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
                    # Below the resolution of the original narrow phase, a retry
                    # search cannot reliably tell touching from shallow penetration.
                    # This guard affects only prospective additions, never the
                    # pre-existing contacts, including arbitrarily small ones.
                    if (
                        number == 1
                        and depth < -tol
                        and slot >= 0
                        and wp.length_sq(u - v) > 0.0
                        and (
                            not certified
                            or (
                                wp.abs(gap - depth) <= tol
                                and wp.dot(wp.normalize(u - v), direction) > 0.99
                            )
                        )
                    ):
                        if wp.static(counted):
                            nworld = overflow.shape[0] // 3
                            slot_offset = wp.where(opposite, 2 * nworld, nworld)
                            wp.atomic_add(overflow, slot_offset + world, 1)
                        return depth, number, u, v, slot
            if opposite:
                # The original scratch face is no longer valid. Preserve
                # the rejected witness for the post-CCD fault check.
                return dist, count, p, q, -1
        return dist, count, p, q, index

    return _retry


def _bind(func, dependency, replacement):
    # Bind one dependency on a private function. Neither the module globals
    # nor the 4.1 kernel cache key of the native launcher can be shared here.
    f = inspect.unwrap(func)
    if f.__closure__ or dependency not in f.__globals__:
        raise RuntimeError("unexpected 4.1 CCD builder")
    scope = dict(f.__globals__)
    scope[dependency] = replacement
    return FunctionType(f.__code__, scope, f.__name__, f.__defaults__)


@cache
def launcher(
    retry=False,
    multi_axis=False,
    *,
    counted=False,
    mesh_depth=False,
    submicron=False,
    full_sat=False,
    axis_retry=False,
    bidirectional=False,
):
    builder = _bind(collision_convex.ccd_kernel_builder, "multicontact", _conditioned)
    if axis_retry and not multi_axis:
        raise ValueError("directed retries require principal-axis confirmation")
    attempts = 8 if axis_retry else 6 if multi_axis else 1
    robust = _bind(builder, "epa_phase", _retry_builder(attempts, counted))
    if mesh_depth:
        from .mesh_depth import solver

        if not (counted and multi_axis and retry):
            raise ValueError("mesh EPA requires the extended diagnostics buffer")
        guarded = _bind(
            builder, "epa_phase", solver(submicron, full_sat, bidirectional)
        )

    @cache
    def build(ta, tb, gjk_iterations, epa_iterations, *args):
        selected = builder
        if mesh_depth and ta == tb == GeomType.MESH:
            if gjk_iterations != epa_iterations:
                raise ValueError("unmatched native GJK and EPA limits")
            selected = guarded
        if retry and ta == GeomType.BOX and tb == GeomType.MESH:
            if gjk_iterations != epa_iterations:
                raise ValueError("unmatched native GJK and EPA limits")
            selected = robust
        return selected(ta, tb, gjk_iterations, epa_iterations, *args)

    return _bind(collision_convex.convex_narrowphase, "ccd_kernel_builder", build)


class SearchCounts:
    """Three consecutive per-world arrays with disjoint addresses.

    Native kernels only see the first slice, the original overflow register.
    The private CCD launcher also receives two separate counters. Retain the
    same underlying flag storage, atomic overflow writes and reset semantics.
    """

    def __init__(
        self,
        d,
        *,
        mesh_depth=False,
        submicron=False,
        full_sat=False,
        axis_retry=False,
        bidirectional=False,
    ):
        # Bind against the native 4.1 entry point before graph capture
        # temporarily installs dispatch hooks on both collision modules.
        self.launch = launcher(
            True,
            True,
            counted=True,
            mesh_depth=mesh_depth,
            submicron=submicron,
            full_sat=full_sat,
            axis_retry=axis_retry,
            bidirectional=bidirectional,
        )
        n = d.nworld
        if d.overflow.shape != (n,) or d.overflow.dtype != wp.int32:
            raise RuntimeError("unexpected 4.1 overflow register")
        self.storage = wp.zeros(3 * n, dtype=int, device=d.overflow.device)
        wp.copy(self.storage, d.overflow, count=n)
        d.overflow = self.storage[:n]
        self.recovered = self.storage[n : 2 * n]
        self.replaced = self.storage[2 * n :]

    def clear(self):
        self.recovered.zero_()
        self.replaced.zero_()

    def search(self, m, d, ctx, pairs):
        if d.overflow.ptr != self.storage.ptr or d.nworld * 3 != self.storage.size:
            raise RuntimeError("unmatched CCD diagnostics")
        local = copy(d)
        local.overflow = self.storage
        return self.launch(m, local, ctx, pairs)


@contextmanager
def capture(
    m,
    d,
    retry=False,
    multi_axis=False,
    mesh_depth=False,
    submicron=False,
    full_sat=False,
    axis_retry=False,
    bidirectional=False,
):
    with LOCK:
        native = collision_driver.convex_narrowphase
        if native is not collision_convex.convex_narrowphase:
            raise ValueError("unexpected MJWarp dispatch")
        counters = (
            SearchCounts(
                d,
                mesh_depth=mesh_depth,
                submicron=submicron,
                full_sat=full_sat,
                axis_retry=axis_retry,
                bidirectional=bidirectional,
            )
            if multi_axis
            else None
        )
        prepared = counters.search if counters else launcher(retry)
        calls = 0

        def choose(model, data, ctx, pairs):
            nonlocal calls
            if model is m and data.nacon is d.nacon:
                calls += 1
                return prepared(model, data, ctx, pairs)
            return native(model, data, ctx, pairs)

        with (
            patch.object(collision_driver, "convex_narrowphase", choose),
            patch.object(collision_convex, "convex_narrowphase", choose),
        ):
            yield counters
        if calls != 4:
            raise RuntimeError(f"expected 3 CCD streams and 1 boundary, got {calls}")

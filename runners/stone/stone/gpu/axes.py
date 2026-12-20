"""Complete a singular contact frame for convex polyhedra.

A single-point manifold may have nonzero signed distance but two identical
float32 witnesses. No other pair can be pivoted into its place. Compute a
minimum-translation axis in double precision on the *current GPU poses*.
Change only that invalid frame, keeping all contact geometry, material,
penetration and counts as emitted by the narrow phase.

The optional orientation check is limited to a box against a small mesh.
It rejects any independently confirmed inversion remaining after witness
recovery. A reversed contact cannot be fixed by changing the frame alone.
"""

from contextlib import contextmanager
from itertools import product
from unittest.mock import patch

import mujoco as mj
import numpy as np
import warp as wp
from mujoco_warp._src import constraint
from mujoco_warp._src.math import make_frame, quat_to_mat

from .components import LOCK
from .cone import excludes_opposite


def _hull_features(src, mesh):
    """Read the exact support vertices and triangles of the compiled convex hull.

    MuJoCo 4.1 stores two counts, vertex offsets, global indices, adjacency
    with one sentinel per vertex and finally triangles in mesh-local indices.
    Keep all triangular edges, including coplanar diagonals. Projection in
    extra directions cannot increase the true minimum penetration.
    """
    graph = src.mesh_graph
    start = int(src.mesh_graphadr[mesh])
    if start < 0:
        raise ValueError("large convex mesh has no compiled support graph")
    nv, nf = map(int, graph[start : start + 2])
    a = int(src.mesh_vertadr[mesh])
    vertices = src.mesh_vert[a : a + src.mesh_vertnum[mesh]].astype(float)
    i = start + 2 + nv
    ids = graph[i : i + nv]
    j = start + 2 + 3 * nv + 3 * nf
    faces = graph[j : j + 3 * nf].reshape(nf, 3)
    if (
        nf != 2 * nv - 4
        or len(np.unique(ids)) != nv
        or ids.min() < 0
        or ids.max() >= len(vertices)
        or not np.array_equal(np.sort(ids), np.unique(faces))
    ):
        raise ValueError("unexpected 4.1 convex support graph")
    p, q, r = vertices[faces].transpose(1, 0, 2)
    normals = np.cross(q - p, r - p)
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    unique, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    if np.any(counts != 2):
        raise ValueError("open convex boundary")
    directions = vertices[unique[:, 1]] - vertices[unique[:, 0]]
    for vectors in (normals, directions):
        length = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not np.isfinite(length).all() or np.any(length <= 0):
            raise ValueError("degenerate convex hull feature")
        vectors /= length
    return vertices[ids], normals, directions


def _features(src, g, *, hulls=False):
    if src.geom_type[g] == mj.mjtGeom.mjGEOM_BOX:
        v = np.array(list(product((-1, 1), repeat=3))) * src.geom_size[g]
        return v, np.eye(3), np.eye(3)
    if src.geom_type[g] != mj.mjtGeom.mjGEOM_MESH:
        return None
    j = src.geom_dataid[g]
    nv, nf = src.mesh_vertnum[j], src.mesh_polynum[j]
    if not (4 <= nv <= 24 and 4 <= nf <= 32):
        return _hull_features(src, j) if hulls else None
    i, k = src.mesh_vertadr[j], src.mesh_polyadr[j]
    v = src.mesh_vert[i : i + nv].astype(float)
    n = src.mesh_polynormal[k : k + nf].astype(float)
    edges = set()
    for f in range(k, k + nf):
        s = src.mesh_polyvertadr[f]
        ids = src.mesh_polyvert[s : s + src.mesh_polyvertnum[f]]
        for a, b in zip(ids, np.roll(ids, -1), strict=True):
            edges.add((min(a, b), max(a, b)))
    delta = np.array([v[a] - v[b] for a, b in sorted(edges)])
    return v, n, delta / np.linalg.norm(delta, axis=1, keepdims=True)


@wp.func
def _projection(
    v: wp.array[wp.vec3d],
    start: int,
    end: int,
    axis: wp.vec3d,
):
    low = wp.dot(v[start], axis)
    high = low
    for j in range(start + 1, end):
        t = wp.dot(v[j], axis)
        low = wp.min(low, t)
        high = wp.max(high, t)
    return low, high


@wp.kernel(enable_backward=False)
def _complete(
    count: wp.array[int],
    world: wp.array[int],
    geoms: wp.array[wp.vec2i],
    pos: wp.array2d[wp.vec3],
    quat: wp.array2d[wp.quat],
    ranges: wp.array[wp.vec4i],
    points: wp.array[wp.vec3d],
    tolerance: wp.array[float],
    dist: wp.array[float],
    frame: wp.array[wp.mat33],
    errors: wp.array[int],
    repairs: wp.array[int],
    hull_repairs: wp.array[int],
    orient: bool,
):
    j = wp.tid()
    if j >= count[0]:
        return
    measured = frame[j][0]
    regular = wp.length_sq(measured) != 0.0
    if regular and not orient:
        return
    w = world[j]
    a, b = geoms[j][0], geoms[j][1]
    if regular and wp.dot(pos[w, b] - pos[w, a], measured) >= 0.0:
        return
    x, y = ranges[a], ranges[b]
    if regular:
        # The candidate filter only limits work. The SAT and depth checks
        # below are mandatory. Geometry IDs, impulses and time play no role.
        if x[1] - x[0] != 8 or x[2] - x[1] != 3 or x[3] - x[2] != 3:
            return
        if y[1] - y[0] > 24 or y[2] - y[1] > 32 or y[2] - y[1] < 4:
            return
    if x[1] == x[0] or y[1] == y[0]:
        wp.atomic_or(errors, w, 8)
        return
    # Extend only box-hull contacts. Exclude two large meshes rather
    # than enumerating an unbounded cross product of two edge networks.
    large_x = x[1] - x[0] > 24 or x[2] - x[1] > 32
    large_y = y[1] - y[0] > 24 or y[2] - y[1] > 32
    box_x = x[1] - x[0] == 8 and x[2] - x[1] == 3 and x[3] - x[2] == 3
    box_y = y[1] - y[0] == 8 and y[2] - y[1] == 3 and y[3] - y[2] == 3
    if (large_x and not box_y) or (large_y and not box_x):
        wp.atomic_or(errors, w, 8)
        return
    ra = wp.mat33d(quat_to_mat(quat[w, a]))
    rb = wp.mat33d(quat_to_mat(quat[w, b]))
    delta = wp.vec3d(pos[w, b]) - wp.vec3d(pos[w, a])
    if regular and excludes_opposite(
        ra,
        rb,
        wp.abs(points[x[0]]),
        delta,
        points,
        y[0],
        y[1] - y[0],
        measured,
    ):
        return
    best = wp.float64(-1.0e30)
    normal = wp.vec3d()
    na, nb = x[2] - x[1], y[2] - y[1]
    stride = y[3] - y[2]
    for k in range(na + nb + (x[3] - x[2]) * stride):
        axis = wp.vec3d()
        if k < na:
            axis = ra * points[x[1] + k]
        elif k < na + nb:
            axis = rb * points[y[1] + k - na]
        else:
            p = k - na - nb
            axis = wp.cross(
                ra * points[x[2] + p // stride], rb * points[y[2] + p % stride]
            )
        if wp.length_sq(axis) < wp.float64(1.0e-24):
            continue
        axis = wp.normalize(axis)
        l1, h1 = _projection(points, x[0], x[1], wp.transpose(ra) * axis)
        l2, h2 = _projection(points, y[0], y[1], wp.transpose(rb) * axis)
        center = wp.dot(delta, axis)
        plus = l2 + center - h1
        minus = l1 - center - h2
        if plus > best:
            best = plus
            normal = axis
        if minus > best:
            best = minus
            normal = -axis
    tol = wp.float64(tolerance[w % tolerance.shape[0]])
    if regular and (
        best >= -tol or wp.dot(wp.vec3d(measured), normal) >= wp.float64(-0.99)
    ):
        return
    if not wp.isfinite(best) or wp.abs(best - wp.float64(dist[j])) > tol:
        wp.atomic_or(errors, w, 8)
        return
    if regular:
        wp.atomic_or(errors, w, 8)
        return
    frame[j] = make_frame(wp.vec3(normal))
    wp.atomic_add(repairs, w, 1)
    if large_x or large_y:
        wp.atomic_add(hull_repairs, w, 1)


class FrameCompletion:
    def __init__(self, src, m, d, fault, *, hulls=False, orient=False):
        offset, blocks = [], []
        total = 0
        for i in range(src.ngeom):
            row = [total]
            features = _features(src, i, hulls=hulls)
            if features is None:
                row *= 4
            else:
                for values in features:
                    blocks.append(values)
                    total += len(values)
                    row.append(total)
            offset.append(row)
        self.ranges = wp.array(np.asarray(offset, np.int32), dtype=wp.vec4i)
        self.points = wp.array(np.concatenate(blocks), dtype=wp.vec3d)
        self.m, self.d, self.fault = m, d, fault
        self.counts = wp.zeros(d.nworld, dtype=int)
        self.hull_counts = wp.zeros(d.nworld, dtype=int)
        self.orient = orient

    def apply(self, launch=wp.launch):
        m, d = self.m, self.d
        launch(
            _complete,
            dim=d.naconmax,
            block_dim=64,
            inputs=[
                d.nacon,
                d.contact.worldid,
                d.contact.geom,
                d.geom_xpos,
                d.geom_xquat,
                self.ranges,
                self.points,
                m.opt.ccd_tolerance,
                d.contact.dist,
                d.contact.frame,
                self.fault,
                self.counts,
                self.hull_counts,
                self.orient,
            ],
        )

    @contextmanager
    def capture(self):
        # Streams.make_constraint joins every CCD producer immediately before
        # this launch. The boundary forward uses the same contact initializer.
        with LOCK:
            m, d = self.m, self.d
            init = constraint._efc_contact_init(
                m.opt.cone, m.is_sparse, True, m.flg_adhesion
            )
            native = wp.launch
            calls = 0

            def dispatch(*args, **kwargs):
                nonlocal calls
                op = args[0] if args else kwargs.get("kernel")
                inputs = kwargs.get("inputs", ())
                if op is init and len(inputs) == 15 and inputs[7] is d.nacon:
                    if inputs[8] is not d.contact.dist:
                        raise RuntimeError("unexpected contact arrays")
                    self.apply(native)
                    calls += 1
                return native(*args, **kwargs)

            with patch.object(wp, "launch", dispatch):
                yield
            if calls != 2:
                raise RuntimeError("expected frame completion on step and boundary")

"""Keep the exact MJWarp 4.1 NXN filter, assign same pairs to adjacent lanes."""

from functools import cache

import warp as wp
from mujoco_warp._src import collision_driver as cd


@wp.kernel(enable_backward=False)
def _pack_pose(
    x: wp.array2d[wp.vec3],
    q: wp.array2d[wp.quat],
    xt: wp.array2d[wp.vec3],
    qt: wp.array2d[wp.quat],
):
    w, g = wp.tid()
    xt[g, w] = x[w, g]
    qt[g, w] = q[w, g]


@cache
def _cohorts(tile, filters):
    accepts = cd._broadphase_filter(filters, 1, 1, 1, 1, 1, 1)

    @wp.kernel(module="unique", enable_backward=False)
    def kernel(
        kind: wp.array[int],
        bounds: wp.array3d[wp.vec3],
        radius: wp.array2d[float],
        margin: wp.array2d[float],
        gap: wp.array2d[float],
        pm: wp.array2d[float],
        pg: wp.array2d[float],
        pairs: wp.array[wp.vec2i],
        meta: wp.array[wp.vec2i],
        x: wp.array2d[wp.vec3],
        q: wp.array2d[wp.quat],
        count: wp.array[int],
        selected: wp.array[wp.vec2i],
        ids: wp.array[wp.vec2i],
        owners: wp.array[int],
    ):
        group, i, lane = wp.tid()
        w = group * wp.static(tile) + lane
        if w >= x.shape[0]:
            return
        g = pairs[i][0]
        h = pairs[i][1]
        tag = meta[i]
        if (
            accepts(bounds, radius, margin, gap, pm, pg, x, q, g, h, tag[0], w)
            or tag[1] >= 0
        ):
            cd._add_geom_pair(
                owners.shape[0],
                g,
                h,
                kind[g],
                kind[h],
                w,
                tag,
                count,
                selected,
                ids,
                owners,
            )

    return kernel


class Cohorts:
    def __init__(self, m, d, *, tile=32):
        if (
            m.opt.enableflags
            or m.opt.disableflags
            or any(
                getattr(m, name).shape[0] != 1
                for name in [
                    "geom_aabb",
                    "geom_rbound",
                    "geom_margin",
                    "geom_gap",
                    "pair_margin",
                    "pair_gap",
                    "geom_dataid",
                ]
            )
        ):
            raise ValueError("requires uniform Stone worlds")
        self.tile = tile
        self.op = _cohorts(tile, int(m.opt.broadphase_filter))
        w, g = d.geom_xpos.shape
        self.x = wp.empty((g, w), dtype=wp.vec3)
        self.q = wp.empty((g, w), dtype=wp.quat)

    def find(self, m, d, ctx):
        x, q = d.geom_xpos, d.geom_xquat
        wp.launch(_pack_pose, dim=x.shape, inputs=[x, q, self.x, self.q])
        x = self.x.transpose((1, 0))
        q = self.q.transpose((1, 0))
        t = self.tile
        wp.launch(
            self.op,
            dim=((d.nworld + t - 1) // t, m.nxn_geom_pair_filtered.size, t),
            inputs=[
                m.geom_type,
                m.geom_aabb,
                m.geom_rbound,
                m.geom_margin,
                m.geom_gap,
                m.pair_margin,
                m.pair_gap,
                m.nxn_geom_pair_filtered,
                m.nxn_pairid_filtered,
                x,
                q,
                d.ncollision,
                ctx.collision_pair,
                ctx.collision_pairid,
                ctx.collision_worldid,
            ],
            block_dim=128,
        )

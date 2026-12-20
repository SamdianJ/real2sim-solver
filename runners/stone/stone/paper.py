"""Reduced-order bending of the two long walls with physical contact facets.

Each bottom cell pivots on the same scored heel. The triangle between cells
pivots around its left edge and is elastically joined at the opposite tip.
Both types carry mass and finite thickness. No target shape, clock, display
mesh warping or externally prescribed bending is used.
"""

from math import hypot

from .gusset import tension
from .scene import sub


def nodes(t):
    for side in ("south", "north"):
        for i in range(t.rail_cells + 1):
            yield side, f"{side}_rib{i}"
            if i < t.rail_cells:
                yield side, f"{side}_web{i}"


def pairs(t):
    for side, part in nodes(t):
        root = side + "_panel" if "_rib" in part else part.replace("_web", "_rib")
        yield root, part


def connectors(t):
    for side in ("south", "north"):
        for i in range(t.rail_cells):
            stem = f"{side}_join{i}"
            yield stem, stem + "_left", stem + "_right"


def rail_strip(w, tendons, panel, name, width, center, density, t):
    n = t.rail_cells
    h = t.tray_h
    root = 0.24 * h
    length = h - root
    edge = width * 2
    step = edge / n
    joints = []
    ribs = []
    webs = []
    panel(
        w,
        name + "_panel",
        [(0, -width), (root, -width), (root, width), (0, width)],
        center,
        t.board,
        density * edge * root,
    )

    def facet(body, key, vertices, area):
        # Around half a millimetre edge relief for thick material at a bend.
        # Keep the full areal inertia, including the mass on the fold lines.
        u0, v0 = (sum(a) / 3 for a in zip(*vertices))
        scale = 0.970
        shape = [(u0 + (u - u0) * scale, v0 + (v - v0) * scale) for u, v in vertices]
        panel(body, key, shape, center, t.board, density * area)

    for i in range(n + 1):
        v = -width + i * step
        key = f"{name}_rib{i}"
        b = sub(w, "body", name=key)
        ribs.append(b)
        joints.append(key)
        weight = (0.5 if i in (0, n) else 1) / n
        # The two end strips also carry the lossy corner overlap.
        damping = 0.018 * weight + (0.0040 if i in (0, n) else 0.0)
        sub(
            b,
            "joint",
            name=key,
            type="hinge",
            pos=(root, 0, center),
            axis=(0, -1, 0),
            stiffness=t.rail_root * weight,
            damping=damping,
            limited="false",
        )
        poly = [
            (root, max(-width, v - 0.5 * step)),
            (h, v),
            (root, min(width, v + 0.5 * step)),
        ]
        facet(b, key, poly, weight * edge * length / 2)
        sub(
            b,
            "site",
            name=key + "_tip",
            pos=(h, v, center),
            size=0.0003,
            rgba=(0, 0, 0, 0),
        )
    for i in range(n):
        v = -width + i * step
        joint = f"{name}_web{i}"
        web = sub(ribs[i], "body", name=joint)
        webs.append(web)
        hyp = hypot(length, 0.5 * step)
        sub(
            web,
            "joint",
            name=joint,
            type="hinge",
            pos=(root, v + 0.5 * step, center),
            axis=(length / hyp, -0.5 * step / hyp, 0),
            limited="false",
            damping=0.00018,
            stiffness=0.008,
        )
        facet(
            web,
            joint,
            [(root, v + 0.5 * step), (h, v), (h, v + step)],
            step * length / 2,
        )
        stem = f"{name}_join{i}"
        link = sub(
            tendons,
            "spatial",
            name=stem,
            stiffness=0,
            damping=0,
            springlength=0,
            width=0.0003,
            rgba=(0, 0, 0, 0),
            **tension(t, web=True),
        )
        for body, suffix in ((web, "left"), (ribs[i + 1], "right")):
            key = stem + "_" + suffix
            sub(
                body,
                "site",
                name=key,
                pos=(h, v + step, center),
                size=0.0003,
                rgba=(0, 0, 0, 0),
            )
            sub(link, "site", site=key)
        # Elastic energy from first and second differences in rotation.
        for mode, coeffs, stiffness in (
            ("twist", (1, -1), t.rail_shear / step),
            ("bend", (1, -2, 1), t.rail_bend * length**2 / step**3),
        ):
            if i + len(coeffs) > len(joints):
                continue
            law = sub(
                tendons,
                "fixed",
                name=f"{name}_{mode}{i}",
                stiffness=stiffness,
                springlength=0,
                damping=0.0003 * stiffness,
            )
            for j, q in enumerate(coeffs):
                sub(law, "joint", joint=joints[i + j], coef=q)
    return ribs, webs

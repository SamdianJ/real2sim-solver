"""Finite-thickness passive diagonal-fold tray, authored in MJCF.

The short ends carry a triangular wing on each diagonal. Each wing and its
neighbouring rail share the base corner by construction. Their other two
seam markers interact through a zero-rest-length spring. This is an
isotropic elastic connector with a passive high-strain tensile branch.
It has no angle or pose target. All exterior
and interior contact surfaces are collidable, including the wing against
its parent. Reserve trays retain the lower-order four-fold representation.
"""

from itertools import product
from math import atan, atan2, cos, pi, sin, sqrt

from .config import WALLS
from .scene import fric, rect, sub

CORNERS = tuple(product(WALLS[:2], WALLS[2:]))


def tension(t, web=False):
    """A local paper seam can wrinkle but cannot stretch without resistance.

    The limit acts along the separation of two sites on one sheet. The
    restoring force and the two endpoints rotate with the actual material.
    The threshold is an effective length to test, not a measured modulus.
    """
    gap = t.strip_slack if web else t.corner_slack
    if not gap or not web and not (t.seam_c or t.seam_k):
        return {"limited": "false"}
    return {
        "limited": "true",
        "range": (0, gap),
        "solreflimit": (t.tension_tc, 1),
        "solimplimit": (0.97, 0.997, 0.0006),
    }


def ideal(ang):
    """Only for stress-free initialization and geometry tests."""
    return 2 * atan(sin(ang)), 2 * atan2(cos(ang), sqrt(2) * sin(ang))


def dimensions(t):
    # The creased stock at the ends steps down to a thinner folding tab.
    # At zero lift the tab lies between the short end and the outer rail.
    g = 0.50 * t.board
    e = (g + t.board) / 2 + 0.00022
    return t.tray_x / 2 + e, t.tray_y / 2 - e, e, g


def make(world, asset, tendons, t, rest):
    x, y, a = t.tray_start
    z = rest[0][1] if rest is not None else t.floor / 2 + 0.0002
    base = sub(
        world, "body", name="tray", pos=(x, y, z), quat=(cos(a / 2), 0, 0, sin(a / 2))
    )
    sub(base, "freejoint", name="tray")
    rect(
        base,
        "deck",
        (t.tray_x, t.tray_y, t.floor),
        (0, 0, 0),
        mass=t.base_mass,
        material="kraft",
        friction=fric(t.tray_mu),
        priority=2,
    )
    rx, ry, e, g = dimensions(t)
    h = t.tray_h
    root = (t.floor + t.board) / 2 + e
    q = t.open_angle if t.start == "open" else t.short_fold
    rail, diag = ideal(q)
    # Nominal measured mass is not available. Preserve the previous area
    # mass prior, redistributed among the actual panels and folding wings.
    mass = 2 * t.wall_density * h * (t.tray_x + t.tray_y - 2 * h - 0.010)
    trim = 0.0025
    relief = e + t.board / 2 + 0.00055
    short_area = h * (2 * (ry - trim) - h)
    long_area = h * 2 * (rx - relief)
    tab_area = 0.5 * (h - 2 * trim) ** 2
    density = mass / (2 * (short_area + long_area) + 4 * tab_area * g / t.board)
    panels = {}
    rails = {}

    def panel(body, name, poly, zn, thick, mass):
        vertices = [
            v
            for z in (zn - thick / 2, zn + thick / 2)
            for u, w in poly
            for v in (u, w, z)
        ]
        sub(asset, "mesh", name=name + "_shape", vertex=vertices, inertia="convex")
        sub(
            body,
            "geom",
            name=name,
            type="mesh",
            mesh=name + "_shape",
            material="blue",
            mass=mass,
            priority=2,
            friction=fric(t.tray_mu),
        )
        sub(
            body,
            "geom",
            name=name + "_liner",
            type="mesh",
            mesh=name + "_shape",
            pos=(0, 0, -0.00009),
            material="liner",
            mass=0,
            contype=0,
            conaffinity=0,
            group=2,
        )

    for j, (name, yaw) in enumerate(zip(WALLS, (0, pi, pi / 2, -pi / 2), strict=True)):
        end = j < 2
        offset, center, span = (rx, -e, ry) if end else (ry, e, rx)
        start = q if end else rail
        ca, sa = cos(yaw / 2), sin(yaw / 2)
        cw, sw = cos(start / 2), sin(start / 2)
        w = sub(
            base,
            "body",
            name=name,
            pos=(-offset * cos(yaw), -offset * sin(yaw), root),
            quat=(ca * cw, sa * sw, -ca * sw, sa * cw),
        )
        panels[name] = w
        low = t.short_fold if end else ideal(t.short_fold)[0]
        mid = (t.open_angle + low) / 2
        half = (t.open_angle - low) / 2
        ratio = 1 if end else t.rail_ratio
        k = t.crease_k * ratio
        sub(
            w,
            "joint",
            name=name,
            type="hinge",
            axis=(0, -1, 0),
            ref=start,
            limited="false",
            stiffness=(-k, 0, k / half**2),
            springref=mid,
            damping=t.crease_drag * ratio,
            frictionloss=t.crease_loss * ratio,
            solreffriction=(0.003, 1),
        )
        over = sub(
            tendons,
            "fixed",
            name=name + "_overfold",
            stiffness=t.overfold_k,
            springlength=(-pi, t.open_angle),
        )
        sub(over, "joint", joint=name, coef=1)
        width = span - (trim if end else relief)
        free = width - h if end else width
        if not end and t.rail_cells:
            from .paper import rail_strip

            rails[name] = rail_strip(w, tendons, panel, name, width, center, density, t)
        else:
            panel(
                w,
                name + "_panel",
                [(0, -width), (h, -free), (h, free), (0, width)],
                center,
                t.board,
                density * (short_area if end else long_area),
            )
        edge_body = rails[name][0][t.rail_cells // 2] if name in rails else w
        sub(
            edge_body,
            "site",
            name=name + "_edge",
            pos=(h, 0, center),
            size=0.001,
            rgba=(0, 0, 0, 0),
        )
        for i in range(3 if end else 5):
            v = (i - 1) * (span - h - 0.016) if end else (i - 2) * t.tray_x * 0.840 / 4
            bw = w
            if name in rails:
                a0, a1 = rails[name]
                vv = (v + width) / (width * 2) * t.rail_cells
                bw = a0[round(vv)] if abs(vv - round(vv)) < 0.25 else a1[int(vv)]
            for part, u, dy, r, color, dz in (
                ("mark", 0, 0, 0.006, "ivory", 0.00014),
                ("hole", 0.001, 0, 0.004, "blue", 0.00042),
                ("dot", 0.005, 0.005, 0.002, "ivory", 0.00070),
            ):
                sub(
                    bw,
                    "geom",
                    name=f"{name}_{part}{i}",
                    type="cylinder",
                    pos=(0.025 + u, v + dy, center + t.board / 2 + dz),
                    size=(r, 0.000135),
                    material=color,
                    mass=0,
                    contype=0,
                    conaffinity=0,
                    group=2,
                )

    for end, side in CORNERS:
        sign = (1 if end == "west" else -1) * (1 if side == "south" else -1)
        stem = f"{end}_{side}"
        axis = (-sign / sqrt(2), -1 / sqrt(2), 0)
        wing = sub(
            panels[end],
            "body",
            name=stem + "_wing",
            pos=(0, -sign * ry, 0),
            quat=(cos(diag / 2), *(v * sin(diag / 2) for v in axis)),
        )
        sub(
            wing,
            "joint",
            name=stem + "_diag",
            type="hinge",
            axis=axis,
            ref=diag,
            damping=t.diagonal_drag,
            limited="false",
        )
        # Recesses around the score and the bonded edge are relief, not
        # collision filters. The opposite faces can make contact on closing.
        poly = [(2 * trim, sign * trim), (h, sign * trim), (h, sign * (h - trim))]
        panel(wing, stem + "_tab", poly, 0, g, density * tab_area * g / t.board)
        tip = rails[side][0][0 if sign < 0 else -1] if side in rails else panels[side]
        for body, suffix, xyz in (
            (wing, "leaf", (h, 0, 0)),
            (tip, "rail", (h, sign * rx, 0)),
        ):
            sub(
                body,
                "site",
                name=stem + "_" + suffix,
                pos=xyz,
                size=0.0004,
                rgba=(0, 0, 0, 0),
            )
        seam = sub(
            tendons,
            "spatial",
            name=stem + "_seam",
            stiffness=t.seam_k,
            damping=t.seam_c,
            springlength=0,
            width=0.0003,
            rgba=(0, 0, 0, 0),
            **tension(t),
        )
        for suffix in ("leaf", "rail"):
            sub(seam, "site", site=stem + "_" + suffix)

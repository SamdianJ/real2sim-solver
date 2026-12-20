"""Generate a self-contained MJCF. No model callbacks, grasp welds or moving fixtures."""

import xml.etree.ElementTree as ET
from itertools import combinations, product
from math import cos, pi, sin

from .config import PAIRED_CAMERA, SIDES, WALLS, Task

# Cartesian impedance devices. In the wrist frame +Z points back toward the palm.
HOME = ((-0.49, -0.21, 0.46, 0.0, 0.0, 0.095), (0.39, -0.25, 0.49, 0.0, 0.0, 0.095))
AXES = ("x", "y", "z", "yaw", "pitch")
LIMITS = (
    (-0.89, 0.89),
    (-0.61, 0.45),
    (-0.075, 0.82),
    (-3.65, 3.65),
    (-1.72, 1.72),
    (0.0, 0.112),
)
RATES = (0.65, 0.65, 0.65, 2.1, 2.1, 0.18)


def fmt(x):
    if isinstance(x, str):
        return x
    if isinstance(x, (list, tuple)):
        return " ".join(fmt(q) for q in x)
    return f"{x:.11g}"


def sub(parent, tag, **kw):
    return ET.SubElement(parent, tag, {k.rstrip("_"): fmt(v) for k, v in kw.items()})


def rect(body, name, size, pos, **kw):
    return sub(
        body, "geom", name=name, type="box", size=[s / 2 for s in size], pos=pos, **kw
    )


def visual(body, name, size, pos, material, **kw):
    return rect(
        body,
        name,
        size,
        pos,
        material=material,
        mass=0,
        contype=0,
        conaffinity=0,
        group=2,
        **kw,
    )


def inertia(body, dims, mass, pos=(0, 0, 0)):
    a, b, c = (x * x for x in dims)
    sub(
        body,
        "inertial",
        pos=pos,
        mass=mass,
        diaginertia=[mass / 12 * x for x in (b + c, a + c, a + b)],
    )


def fric(mu):
    # Only sliding friction is used (condim=3). Patch moments arise from contact geometry.
    return (mu, 0.001, 0.0001)


def make_hand(world, act, t, side, home, details):
    b = sub(world, "body", name=side, pos=home[:3], gravcomp=1)
    sub(
        b, "inertial", pos=(0, 0, 0.055), mass=0.66, diaginertia=(0.0016, 0.0021, 0.002)
    )
    for i, (label, axis) in enumerate(
        zip(AXES, [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, 1), (0, 1, 0)])
    ):
        key = f"{side}_{label}"
        sub(
            b,
            "joint",
            name=key,
            type="slide" if i < 3 else "hinge",
            axis=axis,
            range=LIMITS[i],
            ref=home[i],
            armature=0.12 if i < 3 else 0.012,
        )
        k, d, f = (11000, 195, 110) if i < 3 else (125, 2.9, 9)
        sub(
            act,
            "position",
            name=key,
            joint=key,
            kp=k,
            kv=d,
            ctrlrange=LIMITS[i],
            forcerange=(-f, f),
        )
    rect(
        b,
        side + "_palm",
        (0.136, 0.051, 0.042),
        (0, 0, 0.070),
        material="graphite",
        friction=fric(0.38),
    )
    sub(
        b,
        "geom",
        name=side + "_wrist",
        type="cylinder",
        size=(0.037, 0.037),
        pos=(0, 0, 0.128),
        material="silver",
    )
    visual(
        b,
        side + "_band",
        (0.135, 0.052, 0.006),
        (0, 0, 0.081),
        "aqua" if side == "left" else "gold",
    )
    if details:
        visual(b, side + "_rail", (0.129, 0.053, 0.010), (0, 0, 0.061), "steel")
        for j, (z, r) in enumerate(((0.096, 0.0375), (0.143, 0.0375), (0.162, 0.0375))):
            sub(
                b,
                "geom",
                type="cylinder",
                name=side + f"_ring{j}",
                pos=(0, 0, z),
                size=(r, 0.0025),
                material="steel",
                mass=0,
                contype=0,
                conaffinity=0,
                group=2,
            )
        sub(
            b,
            "geom",
            type="cylinder",
            name=side + "_cover",
            pos=(0, 0, 0.165),
            size=(0.023, 0.0015),
            material="graphite",
            mass=0,
            contype=0,
            conaffinity=0,
            group=2,
        )
        for j in range(6):
            a = j * pi / 3
            sub(
                b,
                "geom",
                name=side + f"_bolt{j}",
                type="cylinder",
                pos=(0.030 * cos(a), 0.030 * sin(a), 0.165),
                size=(0.0028, 0.001),
                material="steel",
                contype=0,
                conaffinity=0,
                mass=0,
                group=2,
            )
    sub(b, "site", name=side + "_tcp", size=0.002, rgba=(1, 0, 0, 0))
    for sign, label in ((-1, "minus"), (1, "plus")):
        key = f"{side}_{label}"
        f = sub(
            b, "body", name=key, pos=(sign * (home[5] + t.pad_t) / 2, 0, 0), gravcomp=1
        )
        inertia(f, (t.pad_t, t.pad_breadth, t.pad_length), 0.045, (0, 0, 0.014))
        sub(
            f,
            "joint",
            name=key,
            type="slide",
            axis=(sign, 0, 0),
            ref=home[5] / 2,
            range=(0, LIMITS[5][1] / 2),
            armature=0.015,
        )
        sub(
            act,
            "position",
            name=key,
            joint=key,
            kp=t.jaw_k,
            kv=31,
            ctrlrange=(0, LIMITS[5][1] / 2),
            forcerange=(-t.force_limit, t.force_limit),
        )
        rect(
            f,
            key + "_pad",
            (t.pad_t, t.pad_breadth, t.pad_length),
            (0, 0, 0),
            material="rubber",
            friction=fric(t.pad_mu),
            priority=5,
        )
        rect(
            f,
            key + "_stem",
            (0.008, 0.028, 0.025),
            (sign * (0.008 - t.pad_t) / 2, 0, t.pad_length / 2 + 0.0125),
            material="steel",
            friction=fric(0.38),
        )
    return b


def pile_rest(t):
    """Initial guess only. Each panel remains a DOF during free settling.

    A horizontal upper deck loads the inner tips of the four folded panels.
    Balance their combined torque and an estimate for panel self-weight.
    A fully flattened lower tray is supported by its own deck. The 2 um
    gaps avoid starting with intersections from rounded XML coordinates.
    """
    n = len(t.tray_prefixes)
    half = (t.open_angle - t.fold_angle) / 2
    walls = 2 * t.wall_density * t.tray_h * (t.tray_x + t.tray_y - 2 * t.tray_h - 0.010)

    def angle(i):
        load = i * (walls + t.base_mass) * 9.81
        lo, hi = 0.0, t.fold_angle
        for _ in range(48):
            q = (lo + hi) / 2
            lever = t.tray_h * cos(q) - t.board / 2 * sin(q)
            dist = t.fold_angle + half - q
            torque = 4 * t.crease_k * dist * ((dist / half) ** 2 - 1)
            if torque > load * lever + walls * 9.81 * t.tray_h * 0.46 * cos(q):
                lo = q
            else:
                hi = q
        return lo

    angles = [angle(i) for i in range(n)]
    z = [t.floor / 2 + 0.000002] * n
    for i in range(n - 2, -1, -1):
        q = angles[i + 1]
        z[i] = (
            z[i + 1]
            + t.floor
            + t.board * (1 + cos(q)) / 2
            + t.tray_h * sin(q)
            + 0.000002
        )
    return list(zip(angles, z, strict=True))


def make_tray(world, asset, tendons, t, level=0, rest=None):
    if t.gussets and level == 0:
        from .gusset import make

        return make(world, asset, tendons, t, rest)
    x, y, a = t.tray_start
    spare = level > 0
    prefix = t.tray_prefixes[level]
    z = t.floor / 2 + 0.0002
    if rest is not None:
        z = rest[level][1]
    elif t.start == "full" and t.spare:
        if spare:
            y += t.feed_stagger
        else:
            z += t.floor + t.board + t.tray_h * sin(t.fold_angle) + 0.0003
    b = sub(
        world,
        "body",
        name=prefix + "tray",
        pos=(x, y, z),
        quat=(cos(a / 2), 0, 0, sin(a / 2)),
    )
    sub(b, "freejoint", name=prefix + "tray")
    rect(
        b,
        prefix + "deck",
        (t.tray_x, t.tray_y, t.floor),
        (0, 0, 0),
        mass=t.base_mass,
        material="kraft",
        friction=fric(t.tray_mu),
        priority=2,
    )
    q0 = t.fold_angle if t.start != "open" else t.open_angle
    if rest is not None:
        q0 = rest[level][0]
    # The torque is the negative gradient of a two-well potential in q.
    mid = (t.open_angle + t.fold_angle) / 2
    half = (t.open_angle - t.fold_angle) / 2
    # 45 degree mitres allow folding without hidden intersections or contact exclusions.
    # Each plate is defined in its folded local frame, with +X pointing inwards.
    for j, (name, yaw) in enumerate(zip(WALLS, (0, pi, pi / 2, -pi / 2))):
        span = t.tray_y if j < 2 else t.tray_x
        offset = t.tray_x / 2 if j < 2 else t.tray_y / 2
        h = t.tray_h
        verts = []
        for z in (-t.board / 2, t.board / 2):
            for u in (0, h):
                for s in (-1, 1):
                    verts.extend([u, s * (span / 2 - u - 0.0025), z])
        if not spare or (t.gussets and level == 1):
            sub(asset, "mesh", name=name + "_shape", vertex=verts, inertia="convex")
        # Rotation Rz(yaw) Ry(-q0) takes the inward edge upwards.
        c, s = cos(yaw / 2), sin(yaw / 2)
        u, v = cos(q0 / 2), sin(q0 / 2)
        w = sub(
            b,
            "body",
            name=prefix + name,
            pos=(-offset * cos(yaw), -offset * sin(yaw), (t.floor + t.board) / 2),
            quat=(c * u, s * v, -c * v, s * u),
        )
        sub(
            w,
            "joint",
            name=prefix + name,
            type="hinge",
            axis=(0, -1, 0),
            ref=q0,
            **(
                {"range": (0.035, t.wall_limit)}
                if t.wall_limit
                else {"limited": "false"}
            ),
            stiffness=(-t.crease_k, 0, t.crease_k / half**2),
            springref=mid,
            damping=t.crease_c,
            solreflimit=(0.003, 1),
        )
        if t.overfold_k:
            # A tension-only equivalent for a corner tab going taut. This
            # spring acts solely on the flap hinge, never on the payload.
            spring = sub(
                tendons,
                "fixed",
                name=prefix + name + "_overfold",
                stiffness=t.overfold_k,
                springlength=(-pi, t.open_angle),
            )
            sub(spring, "joint", joint=prefix + name, coef=1)
        sub(
            w,
            "geom",
            name=prefix + name + "_panel",
            type="mesh",
            mesh=name + "_shape",
            material="blue",
            mass=t.wall_density * h * (span - h - 0.005),
            priority=2,
            friction=fric(t.tray_mu),
        )
        if t.hand == "2f85":
            sub(
                w,
                "geom",
                name=prefix + name + "_paper",
                type="mesh",
                mesh=name + "_shape",
                pos=(0, 0, -0.00014),
                material="liner",
                mass=0,
                contype=0,
                conaffinity=0,
                group=2,
            )
        if span > 0.24:
            for l in range(5 if j >= 2 else 3):
                k = l - (2 if j >= 2 else 1)
                v = k * (span - 0.126) / (4 if j >= 2 else 2)
                if t.pile_layers and j >= 2:
                    # Four printed intervals along the long rail. This
                    # rendering hypothesis has no collision or inertia.
                    v = k * span * (0.840 if t.paired_camera else 0.818) / 4
                if t.hand == "2f85":
                    for part, x, y, r, color, z in (
                        ("mark", 0, 0, 0.006, "ivory", 0.00015),
                        ("hole", 0.001, 0, 0.004, "blue", 0.00045),
                        ("dot", 0.005, 0.005, 0.002, "ivory", 0.00075),
                    ):
                        u0 = h * 0.52
                        if t.paired_camera and j >= 2:
                            # Keep the endpoint prints inside the mitres.
                            u0 = min(u0, 0.025)
                            if k > 0:
                                y = -y
                        sub(
                            w,
                            "geom",
                            name=prefix + name + f"_{part}{l}",
                            type="cylinder",
                            pos=(u0 + x, v + y, t.board / 2 + z),
                            size=(r, 0.00015),
                            material=color,
                            mass=0,
                            contype=0,
                            conaffinity=0,
                            group=2,
                        )
                else:
                    visual(
                        w,
                        prefix + name + f"_badge{l}",
                        (0.012, 0.007, 0.0003),
                        (h * 0.48, v, t.board / 2 + 0.00015),
                        "ivory",
                        euler=(0, 0, -0.43),
                    )
        sub(
            w,
            "site",
            name=prefix + name + "_edge",
            pos=(h, 0, 0),
            size=0.001,
            rgba=(1, 1, 1, 0),
        )
    # Each fixed tendon stores 1/2*k*(q_i-q_j)^2. No target-time coupling.
    for i in WALLS[:2]:
        for j in WALLS[2:]:
            f = sub(
                tendons,
                "fixed",
                name=prefix + f"{i}_{j}",
                stiffness=t.corner_k,
                damping=0.00075 if t.corner_k else 0,
                springlength=0,
            )
            sub(f, "joint", joint=prefix + i, coef=1)
            sub(f, "joint", joint=prefix + j, coef=-1)


def make_cap(asset, t):
    # Convex chamfer along the upper fold. The side plate slides inwards,
    # covering a small void above the product. No contact pairs are disabled.
    y = t.depth / 2
    wall = t.lip_width
    lip = t.shoulder
    h = t.face_height
    vertices = []
    for yy in (-y, y):
        for xx, zz in (
            (0, 0),
            (0, h - t.chamfer_drop),
            (-lip, h),
            (-lip - wall, h),
            (-lip - wall, 0),
        ):
            vertices.extend((xx, yy, zz))
    sub(asset, "mesh", name="cap_shape", vertex=vertices, inertia="convex")
    if t.lower:
        # A chamfer at either end avoids a fictitious horizontal ledge when
        # the upper pinch surface and the lower side move different amounts.
        lip = t.lower_stroke + 0.0004
        H = t.height - t.face_height - 0.0001
        lower = [
            (-lip, 0),
            (-t.toe_width, 0),
            (0, t.toe_height),
            (0, H - t.toe_height),
            (-t.toe_width, H),
            (-lip, H),
        ]
        sub(
            asset,
            "mesh",
            name="lower_shape",
            vertex=[v for yy in (-y, y) for xx, zz in lower for v in (xx, yy, zz)],
            inertia="convex",
        )


def make_carton(world, t, i, details):
    x, y = t.stock(i)
    w, d, h = t.width, t.depth, t.height
    key = f"box{i}"
    b = sub(world, "body", name=key, pos=(x, y, h / 2 + 0.0002))
    sub(b, "freejoint", name=key)
    common = {"material": "copper", "friction": fric(t.carton_mu), "priority": 1}
    if not t.compliant:
        inertia(b, (w, d, h), t.mass, (0, 0, t.com_z))
        rect(b, key, (w, d, h), (0, 0, 0), **common)
    else:
        band = t.face_height
        m = min(0.008, t.mass * 0.025)
        side_mass = min(0.014, t.mass * 0.04) if t.lower else 0
        root = t.mass - 2 * m - 2 * side_mass
        z = h / 2 - band
        # Match total mass and neutral center of mass; inertias are a box approximation.
        inertia(
            b,
            (w, d, h),
            root,
            (
                0,
                0,
                (t.mass * t.com_z - 2 * m * (z + band / 2) + side_mass * band) / root,
            ),
        )
        inner = w - 2 * (t.lower_stroke + 0.0004) if t.lower else w
        rect(b, key, (inner, d, h - band), (0, 0, -band / 2), **common)
        core = w - 2 * (t.shoulder + t.lip_width)
        rect(b, key + "_top", (core, d, band), (0, 0, z + band / 2), **common)
        for s, label in ((-1, "minus"), (1, "plus")):
            name = key + "_" + label
            body = sub(
                b,
                "body",
                name=name,
                pos=(s * w / 2, 0, z),
                quat=(1, 0, 0, 0) if s == 1 else (0, 0, 0, 1),
            )
            inertia(
                body,
                (t.shoulder + t.lip_width, d, band),
                m,
                (
                    -0.0028 if t.hand == "ideal" else -(t.shoulder + t.lip_width) / 2,
                    0,
                    band / 2,
                ),
            )
            sub(
                body,
                "joint",
                name=name,
                type="slide",
                axis=(-1, 0, 0),
                range=(-0.0003, t.face_stroke),
                stiffness=t.face_k,
                damping=t.face_c,
                armature=0.008,
                solreflimit=(0.002, 1),
            )
            sub(body, "geom", name=name, type="mesh", mesh="cap_shape", **common)
            if t.lower:
                name = key + "_base_" + label
                body = sub(
                    b,
                    "body",
                    name=name,
                    pos=(s * w / 2, 0, -h / 2 + 0.00005),
                    quat=(1, 0, 0, 0) if s == 1 else (0, 0, 0, 1),
                )
                inertia(
                    body,
                    (t.lower_stroke + 0.0004, d, h - band),
                    side_mass,
                    (-t.lower_stroke / 2, 0, (h - band) / 2),
                )
                sub(
                    body,
                    "joint",
                    name=name,
                    type="slide",
                    axis=(-1, 0, 0),
                    range=(-0.0003, t.lower_stroke),
                    stiffness=t.lower_k,
                    damping=t.lower_c,
                    armature=0.008,
                    solreflimit=(0.002, 1),
                )
                sub(body, "geom", name=name, type="mesh", mesh="lower_shape", **common)
    if not details:
        return
    if t.hand == "2f85":
        carton_print(b, key, t, i)
        return
    # Legacy ideal-finger model.
    for j in (-1, 1):
        xx = j * (w / 2 + 0.0001)
        visual(
            b,
            key + f"_label{j}",
            (0.0002, d * 0.98, h * 0.16),
            (xx, 0, h * 0.31),
            "leaf",
        )
        visual(
            b,
            key + f"_print{j}",
            (0.0002, d * 0.80, h * 0.062),
            (xx, 0, h * 0.145),
            "ivory",
        )
        visual(
            b,
            key + f"_color{j}",
            (0.0002, d * 0.98, h * 0.29),
            (xx, 0, -h * 0.34),
            "gold",
        )
    visual(
        b,
        key + "_info",
        (w * 0.82, 0.0002, h * 0.73),
        (0, -d / 2 - 0.0001, -0.012),
        "ivory" if i % 3 == 0 else "rust",
    )
    for j in range(4):
        visual(
            b,
            key + f"_line{j}",
            (w * (0.56 if j < 3 else 0.39), 0.0003, h * 0.011),
            (0, -d / 2 - 0.00035, h * (0.12 - j * 0.045)),
            "rust" if i % 3 == 0 else "ivory",
        )
    visual(
        b,
        key + "_sku",
        (w * 0.64, 0.0003, h * 0.053),
        (0, -d / 2 - 0.00035, -h * 0.27),
        "gold",
    )
    visual(
        b, key + "_seam", (w * 0.08, d * 0.99, 0.0002), (0, 0, h / 2 + 0.0001), "rust"
    )
    visual(
        b,
        key + "_tab",
        (w * 0.6, d * 0.20, 0.0002),
        (0, -d * 0.37, h / 2 + 0.0003),
        "ivory",
    )


def carton_print(b, key, t, i):
    # The narrow label remains on the central spine. Large side graphics
    # travel with the corresponding collidable plate, including during a pinch.
    w, d, h = t.width, t.depth, t.height
    plate = h - (t.face_height if t.compliant else 0.0)
    for j, label in ((-1, "minus"), (1, "plus")):
        body = b.find(f"./body[@name='{key}_base_{label}']") if t.lower else b
        xx = 0.00013 if t.lower else j * (w / 2 + 0.00013)
        z0 = 0 if t.lower else -h / 2
        for part, z, frac, ink in (
            ("bar", 0.845, 0.082, "leaf"),
            ("title", 0.69, 0.10, "ivory"),
            ("accent", 0.596, 0.027, "gold"),
            ("bowl", 0.263, 0.29, "amber"),
        ):
            visual(
                body,
                key + f"_{part}{j}",
                (0.00026, d * (0.76 if part == "title" else 0.96), plate * frac),
                (xx, 0, z0 + plate * z),
                ink,
            )
        for k in range(4):
            yy = (k - 1.5) * d * 0.185
            for n, r, ink in ((1, 0.016, "gold"), (2, 0.007, "amber")):
                sub(
                    body,
                    "geom",
                    name=key + f"_grain_{j}_{k}_{n}",
                    type="cylinder",
                    size=(r, 0.00011),
                    pos=(
                        xx + (1 if t.lower else j) * (0.00025 + 0.00022 * (n - 1)),
                        yy,
                        z0 + plate * (0.26 + 0.04 * (k % 2)),
                    ),
                    euler=(0, pi / 2, 0),
                    material=ink,
                    mass=0,
                    contype=0,
                    conaffinity=0,
                    group=2,
                )
    panel = min(0.58 * w, w - 2 * (t.lower_stroke + 0.001)) if t.lower else 0.79 * w
    dark = i in (2, 3, 5, 8)
    y = -d / 2
    visual(
        b,
        key + "_info",
        (panel, 0.0004, plate * 0.84),
        (0, y - 0.00020, -h / 2 + plate * 0.46),
        "rust" if dark else "ivory",
    )
    for j in range(9):
        visual(
            b,
            key + f"_line{j}",
            (
                panel * (0.82 if j % 3 else 0.54),
                0.00028,
                h * (0.014 if j == 0 else 0.0046),
            ),
            (0, y - 0.00054, -h / 2 + plate * (0.78 - j * 0.054)),
            "ivory" if dark else "rust",
        )
    visual(
        b,
        key + "_sku",
        (panel * 0.77, 0.00032, h * 0.05),
        (0, y - 0.00056, -h / 2 + 0.15 * plate),
        "gold",
    )
    max_print = (
        min(w * 0.47, w - 2 * (t.shoulder + t.lip_width) - 0.002)
        if t.compliant
        else w * 0.62
    )
    visual(
        b,
        key + "_seam",
        (w * 0.043, d * 0.997, 0.00032),
        (0, 0, h / 2 + 0.00016),
        "rust",
    )
    visual(
        b,
        key + "_tab",
        (max_print, d * 0.19, 0.0004),
        (0, d * 0.39, h / 2 + 0.00052),
        "ivory",
    )
    visual(
        b,
        key + "_band",
        (max_print, d * 0.05, 0.00045),
        (0, d * 0.27, h / 2 + 0.00052),
        "azure",
    )
    for k in range(3):
        visual(
            b,
            key + f"_lid{k}",
            (max_print * (0.9 if k == 0 else 0.64), 0.014, 0.00038),
            (0, d * (0.025 - 0.091 * k), h / 2 + 0.00053),
            "gold" if k != 1 else "ivory",
        )


def contact_pairs(t):
    """Explicit friction by substrate. No extra contact exclusions or actuators.

    The only parent/child pairs allowed are the deck against its own four
    panels on the pile scenes. All other overrides are already collidable.
    """
    if t.pile_layers:
        for p in t.tray_prefixes:
            for w in WALLS:
                yield p + "deck", p + w + "_panel", t.friction("pile_mu")
        if t.gussets:
            from .gusset import CORNERS

            for end, rail in CORNERS:
                yield "deck", end + "_" + rail + "_tab", t.friction("pile_mu")
                yield end + "_panel", end + "_" + rail + "_tab", t.friction("pile_mu")
        if t.rail_cells:
            from .paper import pairs

            for a, b in pairs(t):
                yield a, b, t.friction("pile_mu")
    if not t.pair_keys:
        return
    sheets = [[p + "deck", *(p + w + "_panel" for w in WALLS)] for p in t.tray_prefixes]
    if t.gussets:
        from .gusset import CORNERS

        sheets[0].extend(end + "_" + rail + "_tab" for end, rail in CORNERS)
    explicit = set()
    if t.rail_cells:
        from .paper import nodes, pairs

        sheets[0].extend(part for _, part in nodes(t))
        explicit = {frozenset(pair) for pair in pairs(t)}
    if t.pile_mu is not None:
        for sheet in sheets:
            for a, b in combinations(sheet[1:], 2):
                if t.gussets and b.endswith("_tab") and a == b.split("_")[0] + "_panel":
                    continue
                if explicit and frozenset((a, b)) in explicit:
                    continue
                yield a, b, t.pile_mu
        for left, right in combinations(sheets, 2):
            for a, b in product(left, right):
                yield a, b, t.pile_mu
    for sheet in sheets:
        for a in sheet:
            if t.table_tray_mu is not None:
                yield "table", a, t.table_tray_mu
            if t.pad_tray_mu is not None:
                for side, label in product(SIDES, ("minus", "plus")):
                    yield side + "_" + label + "_pad", a, t.pad_tray_mu


def build_xml(t: Task | None = None, details=True, meshdir=None):
    t = t or Task.reach()
    r = ET.Element("mujoco", model="Stone | carton display tray")
    sub(r, "compiler", angle="radian", autolimits="true", inertiafromgeom="auto")
    sub(
        r,
        "option",
        timestep=t.dt,
        solver="Newton",
        cone="elliptic",
        integrator="implicitfast",
        iterations=40,
        tolerance=1e-10,
        impratio=t.impratio,
        gravity=(0, 0, -9.81),
    )
    sub(r, "size", memory="24M")
    vi = sub(r, "visual")
    sub(vi, "global", offwidth=1280, offheight=960, azimuth=90, elevation=-35)
    sub(vi, "quality", shadowsize=2048, offsamples=2)
    sub(vi, "map", znear=0.012, zfar=8, shadowscale=1.2)
    sub(
        vi,
        "headlight",
        ambient=(0.39, 0.39, 0.39),
        diffuse=(0.39, 0.39, 0.39),
        specular=(0.08, 0.08, 0.08),
    )
    sub(r, "statistic", center=(0, 0, 0.13), extent=1.7)
    default = sub(r, "default")
    sub(
        default,
        "geom",
        condim=3,
        solref=(t.solref, 1),
        solimp=(0.95, 0.995, 0.0007),
        friction=fric(0.38),
    )
    asset = sub(r, "asset")
    colors = {
        "silver": "b2c0ce",
        "steel": "667888",
        "graphite": "273344",
        "rubber": "1a2127",
        "aqua": "2ad6d6",
        "copper": "c75f26",
        "rust": "943a1a",
        "leaf": "538250",
        "ivory": "fff1c6",
        "gold": "ffb445",
        "kraft": "d9ac71",
        "blue": "24499a",
        "slate": "354351",
        "table": "a3a9b2",
    }
    if t.hand == "2f85":
        colors.update(
            copper="a7482c",
            rust="873725",
            leaf="6f9847",
            amber="cf7527",
            azure="318ec5",
            liner="c99761",
            kraft="d3a066",
            blue="21428a",
            table="a5a8ac",
        )
    for name, hexcol in colors.items():
        sub(
            asset,
            "material",
            name=name,
            rgba=[n / 255 for n in bytes.fromhex(hexcol)] + [1],
            specular=0.15,
            shininess=0.3,
        )
    world = sub(r, "worldbody")
    sub(
        world,
        "light",
        pos=(-0.65, -0.65, 2.1),
        dir=(0.28, 0.26, -1),
        diffuse=(0.65, 0.65, 0.65),
        specular=(0.25, 0.25, 0.25),
    )
    # To match the input's anisotropic sampling use width/height = fy/fx
    # for this camera and resample the resulting frame to a square.
    sub(
        world,
        "camera",
        name="calibrated",
        pos=(-0.027998, -0.688301, 0.774137),
        xyaxes=(0.999993, 0.002039, 0.003137, -0.003604, 0.749802, 0.661652),
        fovy=75.77368,
    )
    sub(
        world,
        "camera",
        name="overview",
        pos=(0, -1.64, 1.55),
        xyaxes=(1, 0, 0, 0, 0.659, 0.752),
        fovy=37,
    )
    sub(
        world,
        "camera",
        name="bench",
        pos=(0.06, -1.70, 1.31),
        xyaxes=(1, 0, 0, 0, 0.56, 0.828),
        fovy=34,
    )
    sub(
        world,
        "camera",
        name="feed",
        pos=(-1.00, -0.97, 0.59),
        xyaxes=(0.805, -0.593, 0, 0.307, 0.417, 0.857),
        fovy=43,
    )
    sub(
        world,
        "camera",
        name="front",
        pos=(0, -1.09, 0.74),
        xyaxes=(1, 0, 0, 0, 0.477, 0.879),
        fovy=43,
    )
    sub(
        world,
        "camera",
        name="top",
        pos=(0, 0, 1.76),
        xyaxes=(1, 0, 0, 0, 1, 0),
        fovy=40,
    )
    sub(
        world,
        "camera",
        name="detail",
        pos=(0.41, -0.68, 0.59),
        xyaxes=(0.86, 0.51, 0, -0.265, 0.45, 0.85),
        fovy=39,
    )
    if t.hand == "2f85":
        sub(
            world,
            "camera",
            name="expert",
            pos=(0.099813, -0.676792, 0.772460),
            xyaxes=(0.999596, 0.027286, 0.007937, -0.025687, 0.748177, 0.663001),
            fovy=75.7229394,
        )
        if t.paired_camera:
            from math import atan2, degrees

            from .video import _pixels

            basis, origin, f = _pixels(PAIRED_CAMERA)
            sub(
                world,
                "camera",
                name="registered",
                pos=tuple(origin),
                xyaxes=tuple(basis.T[:2].ravel()),
                fovy=degrees(2 * atan2(128, -f[1])),
            )
        sub(
            world,
            "camera",
            name="insert",
            pos=(0.27, -1.13, 0.66),
            xyaxes=(0.97, 0.24, 0, -0.063, 0.253, 0.967),
            fovy=40,
        )
    rect(
        world,
        "table",
        (t.table_length, t.table_depth, 0.055),
        (0, t.table_y, -0.0275),
        material="table",
        friction=fric(t.table_mu),
        priority=3,
    )
    rect(world, "ground", (20, 20, 0.1), (0, 0, -0.80), material="slate")
    for i in (-1, 1):
        for j in (-1, 1):
            rect(
                world,
                f"leg{i}_{j}",
                (0.049, 0.049, 0.695),
                (
                    i * (t.table_length / 2 - 0.075),
                    t.table_y + j * (t.table_depth / 2 - 0.077),
                    -0.4025,
                ),
                material="steel",
            )
    if details:
        visual(
            world,
            "trim",
            (t.table_length - 0.01, 0.001, 0.008),
            (0, t.table_y - t.table_depth / 2 - 0.0005, -0.043),
            "steel",
        )
        for j in range(-7, 8):
            visual(
                world,
                f"tick{j}",
                (0.002, 0.001, 0.012),
                (j * 0.1, t.table_y - t.table_depth / 2 - 0.0005, -0.017),
                "steel",
            )
    act = sub(r, "actuator")
    tendons = sub(r, "tendon")
    if t.hand == "2f85":
        from .linkage import install

        install(r, asset, world, act, tendons, t, meshdir)
    else:
        for side, home in zip(SIDES, HOME):
            make_hand(world, act, t, side, home, details)
    rest = pile_rest(t) if t.pile_layers and t.start == "full" else None
    make_tray(world, asset, tendons, t, rest=rest)
    if t.rail_cells and t.panel_tc:
        from .paper import connectors

        for stem, a, b in connectors(t):
            sub(
                r.find("equality"),
                "connect",
                name=stem,
                site1=a,
                site2=b,
                solref=(t.panel_tc, 1),
                solimp=(0.98, 0.997, 0.0006),
            )
    if t.compliant:
        make_cap(asset, t)
    for i in range(t.ncartons):
        make_carton(world, t, i, details)
    for i in range(1, len(t.tray_prefixes)):
        make_tray(world, asset, tendons, t, level=i, rest=rest)
    if t.pile_layers or t.pair_keys:
        contact = r.find("contact")
        if contact is None:
            contact = sub(r, "contact")
        for a, b, mu in contact_pairs(t):
            sub(
                contact,
                "pair",
                geom1=a,
                geom2=b,
                condim=3,
                friction=(mu, mu, 0.001, 0.0001, 0.0001),
                solref=(t.solref, 1),
                solimp=(0.95, 0.995, 0.0007),
            )
    if t.hand == "2f85":
        from .motion import Drive, motor_targets

        sub(
            sub(r, "keyframe"),
            "key",
            name="home",
            ctrl=motor_targets(Drive(t).target, t).tolist(),
        )
    ET.indent(r)
    return ET.tostring(r, encoding="unicode") + "\n"

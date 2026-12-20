"""Action perturbations derived from wrist evidence. No force or state injection."""

from math import cos, sin

from .policy import at, tray_pose


def shallow_tip(r):
    """A shallow nip, skew insertion and continued contact against the tray lip."""
    t = r.t
    # Finger center 11 mm ABOVE the carton edge means ~8 mm insertion.
    # The gripper keeps its 56 mm free-space target until after the support phase.
    gap = 0.056
    yield from r.pick(0, depth=-0.011, closure=gap)
    if r.aborted:
        return
    o, a = tray_pose(r.d)
    sx, sy, sz = getattr(r, "catch_x", -0.243), -0.020, getattr(r, "catch_z", 0.081)
    yaw = a + 0.59
    z = t.height + 0.011
    yield from r.move(
        "approach tray",
        1.35,
        L=[*at(o, a, sx, sy, sz), a - 0.38, -0.62, 0.005],
        R=[*at(o, a, 0.006, 0, z + 0.130), yaw, 0, gap],
    )
    pivot = at(o, a, -0.012, -0.016, 0.0)

    def goal(q, x=0.0):
        u = t.width / 2 * cos(q) + z * sin(q) + x
        h = t.floor + z * cos(q) - 0.5 * t.width * sin(q) + 0.007
        return [*at(pivot, yaw, u, 0, h), yaw, q, gap]

    yield from r.move("skew", 1.05, R=goal(-0.286))
    yield from r.move("push", 0.55, R=goal(-0.336, -0.043))
    yield from r.move("wait", 0.33)
    yield from r.move(
        "lift left",
        0.52,
        L=[*at(o, a, sx + 0.019, sy, sz + 0.029)],
        R=[None, None, z + 0.114, None, 0, gap],
    )
    yield from r.move(
        "leave",
        0.75,
        L=[*at(o, a, -0.38, -0.08, 0.23)],
        R=[None, None, z + 0.126, None, None, 0.080],
    )
    yield from r.move("settle", 0.75)


def rear_grasp(r):
    """Weak shallow pinch and lateral drag. Does not clear the height of the rim."""
    r.index = r.order[3]
    t = r.t
    x, y = r.d.body(f"box{r.index}").xpos[:2]
    z = t.height + getattr(r, "bridge_height", 0.008)
    gap = 0.067
    entry = x - 0.003
    yield from r.move("approach", 1.10, R=[entry, y, z + 0.129, 0, 0, 0.078])
    yield from r.move("above", 0.52, R=[entry, y, z + 0.072])
    yield from r.move("descend", 1.0, R=[entry, y, z])
    yield from r.move("squeeze", 0.48, R=[x, y, z, 0, 0, gap])
    yield from r.move("pause", 0.2)
    yield from r.move(
        "turn out",
        0.68,
        R=[x - getattr(r, "bridge_pull", 0.098), y - 0.01, z + 0.008, 0, -0.22, gap],
    )
    yield from r.move(
        "up", 0.55, R=[x - 0.140, y - 0.035, z + 0.139, 0, -0.22, gap + 0.007]
    )
    yield from r.move("wait", 0.6)
    yield from r.move("back", 0.82, R=[x, y, z + 0.15, 0, 0, 0.085])
    yield from r.move("settle", 1.1)


def over_edge(r):
    """Bring a marginal pinch forward while pitching the wrist, with fixed closure."""
    t = r.t
    yield from r.brace()
    gap = 0.071
    yield from r.pick(5, depth=0.010, closure=gap, high=True)
    if r.aborted:
        return
    z = t.height - 0.010 + 0.393
    yield from r.move("fly", 1.9, R=[0.105, -0.078, z, 0.82, 0, gap])
    yield from r.move("turn out", 0.74, R=[0.098, -0.325, z - 0.022, 1.045, -0.42, gap])
    yield from r.move("slip", 0.44, R=[0.083, -0.254, z + 0.032, 1.075, -0.30, gap])
    yield from r.move("settle", 1.05)


def failure(r):
    yield from {"tip": shallow_tip, "bridge": rear_grasp, "drop": over_edge}[
        r.scenario
    ](r)

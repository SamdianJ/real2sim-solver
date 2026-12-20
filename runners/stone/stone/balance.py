"""Independent Newtonian load check, stepping only the exported XML and control series.

Uses the public MuJoCo contact wrench API instead of the RL monitor's raw
constraint rows. No environment, controller or force callback is needed.
For randomized starts reconstruct the initial free-joint offsets from the
seed before settling. Never use a saved state as an integration input.
"""

from __future__ import annotations

import hashlib
from os.path import relpath
from pathlib import Path

import mujoco as mj
import numpy as np

from .config import ROOT, WALLS, Task
from .rollout import load, write_json


def sampled_scene(path, record, t):
    """Export exactly the realized MJCF, retaining paths relative to the run."""
    from .invariants import fingerprint
    from .linkage import ORIGINAL
    from .scene import build_xml

    if fingerprint(t) != record["model"]["fingerprint"]:
        raise ValueError("model no longer matches the realized sample")
    xml = path / "realized.xml"
    code = build_xml(t, meshdir=relpath(ORIGINAL / "assets", path))
    if xml.exists() and xml.read_text() != code:
        raise ValueError(
            "realized.xml has different contents, specify the matching MJCF using --xml"
        )
    if not xml.exists():
        xml.write_text(code)
    return xml


def initial_layout(d, t, seed):
    """Independent reconstruction of the tray and row poses at time zero."""
    if not t.jitter_xy and not t.jitter_yaw:
        return
    rng = np.random.default_rng(seed)
    layout = np.random.default_rng(rng.integers(0, 2**63))
    xy = layout.uniform(-1.0, 1.0, (t.rows + 1, 2)) * t.jitter_xy
    tray = d.joint("tray").qpos
    tray[:2] += xy[0]
    yaw = t.tray_start[2] + layout.uniform(-1.0, 1.0) * t.jitter_yaw
    tray[3:] = [np.cos(0.5 * yaw), 0.0, 0.0, np.sin(0.5 * yaw)]
    for i in range(t.ncartons):
        row = i // 5 + 1
        yrow = 1 if t.row_gap < 2 * t.jitter_xy else row
        d.joint(f"box{i}").qpos[:2] += [xy[row, 0], xy[yrow, 1]]


def verify(path, xml=None, *, contact_trace=None):
    path = Path(path)
    r, s = load(path)
    t = Task(**r["realized"])
    if not t.wrist_roll:
        raise ValueError("use a wrist-roll scene")
    randomized = bool(t.jitter_xy or t.jitter_yaw or t.material_variation)
    if xml is None:
        xml = (
            sampled_scene(path, r, t)
            if randomized
            else ROOT / "scenes" / t.profile / (t.start + ".xml")
        )
    xml = Path(xml)
    m = mj.MjModel.from_xml_path(str(xml))
    if m.nq != s["qpos"].shape[1] or not np.isclose(
        m.opt.timestep, t.dt, atol=1.0e-12, rtol=0.0
    ):
        raise ValueError(
            "use --xml with a matching scene, including timestep and reserve count"
        )
    d = mj.MjData(m)
    mj.mj_resetDataKeyframe(m, d, 0)
    if randomized:
        initial_layout(d, t, r["seed"])
        layout_hash = hashlib.sha256(d.qpos.tobytes()).hexdigest()
        if layout_hash != r["initial_qpos_sha256"]:
            raise ValueError("pre-settle joint configuration does not match")
    # The portable MJCF formats floats with 11 significant digits. Restore
    # only the full-precision commanded servo endpoints. The final substep's
    # interpolated controls may differ by an ulp after subtraction/addition.
    from .linkage import targets

    commands = np.stack([targets(pose) for pose in s["target"]])
    key_error = float(abs(commands[0] - d.ctrl).max())
    command_error = float(abs(commands - s["ctrl"]).max())
    if key_error > 1e-9 or command_error > 1e-12:
        raise ValueError("command mismatch")
    d.ctrl[:] = commands[0]
    mj.mj_step(m, d, nstep=round(t.pre_roll_s / t.dt))
    mj.mj_forward(m, d)
    # Linear momentum of an entire free subtree. Internal hinges and
    # compression forces cancel, even with changing inertia.
    ids = np.array(
        [m.body("tray").id] + [m.body(f"box{i}").id for i in range(t.ncartons)]
    )
    if t.pile_layers and t.start == "full":
        ids = np.array([*ids, *(m.body(p + "tray").id for p in t.tray_prefixes[1:])])
    root = np.full(m.nbody, -1, dtype=int)
    root[ids] = np.arange(len(ids))
    owners = root[m.body_rootid[m.geom_bodyid]]
    masses = m.body_subtreemass[ids]
    fingers = {
        m.geom(side + "_" + tip + "_pad").id: k
        for k, side in enumerate(("left", "right"))
        for tip in ("minus", "plus")
    }
    walls = {m.geom(x + "_panel").id: i for i, x in enumerate(WALLS)}
    if t.gussets:
        from .gusset import CORNERS
        from .paper import nodes

        walls.update(
            {m.geom(a + "_" + b + "_tab").id: WALLS.index(a) for a, b in CORNERS}
        )
        if t.rail_cells:
            walls.update(
                {m.geom(name).id: WALLS.index(side) for side, name in nodes(t)}
            )
    # With an observer, also log signed impulses for each contact partner.
    # The integration, object states and force measurements stay private to this check.
    detailed = contact_trace is not None and hasattr(contact_trace, "partner")
    if detailed:
        names = [m.geom(i).name for i in range(m.ngeom)]
    hinge = np.array([m.joint(w).id for w in WALLS])
    hinge_q = m.jnt_qposadr[hinge]
    opening_work = np.zeros((2, 4))
    paired_opening = 0
    last_angle = d.qpos[hinge_q].copy()
    slide = np.array(
        [
            j
            for j in range(m.njnt)
            if m.jnt_type[j] == mj.mjtJoint.mjJNT_SLIDE
            and m.body_rootid[m.jnt_bodyid[j]] in ids[1:]
        ],
        int,
    )
    stroke_margin = np.full(len(slide), np.inf)
    other_hand = {m.body("right").id, m.body("left").id}

    def momentum():
        mj.mj_subtreeVel(m, d)
        return d.subtree_linvel[ids] * masses[:, None]

    p0 = momentum()
    if detailed:
        contact_trace.centres(0, d.subtree_com[ids].copy(), p0.copy())
    worst = np.zeros_like(p0)
    sq = np.zeros_like(p0)
    integrated = np.zeros_like(p0)
    count = 0
    airborne = np.zeros(len(ids), int)
    supported = np.zeros((len(ids), 5))
    worst_cone_excess = 0.0
    min_normal = 0.0
    max_gap = 0.0
    maxq = float(np.abs(s["qpos"][0] - d.qpos).max())
    maxv = float(np.abs(s["qvel"][0] - d.qvel).max())
    fractions = np.linspace(1 / t.substeps, 1, t.substeps)[:, None]
    f = np.empty(6)
    dt = m.opt.timestep
    for i in range(1, len(s["ctrl"])):
        q = commands[i - 1]
        impulse = np.zeros((len(ids), 5, 3))
        # Labels select the reporting window only. Work, moment arms and
        # simultaneous engagement are measured from the actual contacts.
        opening = str(s["phase"][i]).startswith("spread ")
        for substep, ctrl in enumerate(q + fractions * (commands[i] - q)):
            d.ctrl[:] = ctrl
            mj.mj_step(m, d)
            if opening:
                now = d.qpos[hinge_q]
                dq = now - last_angle
                touched = [set(), set()]
            if len(slide):
                np.minimum(
                    stroke_margin,
                    m.jnt_range[slide, 1] - d.qpos[m.jnt_qposadr[slide]],
                    out=stroke_margin,
                )
            c = d.contact
            # Handle each physical contact once. Both members of a
            # carton/carton or tray/carton pair contribute opposite impulses.
            for j, (left, right) in enumerate(c.geom):
                u, v = owners[left], owners[right]
                if (u < 0 and v < 0) or u == v or c.efc_address[j] < 0:
                    continue
                mj.mj_contactForce(m, d, j, f)
                F = f[:3] @ c.frame[j].reshape(3, 3)
                if opening and (
                    (left in walls and right in fingers)
                    or (right in walls and left in fingers)
                ):
                    panel, pad, sign = (
                        (left, right, -1) if left in walls else (right, left, 1)
                    )
                    k, h = walls[panel], fingers[pad]
                    pivot = hinge[k]
                    tau = (
                        np.cross(c.pos[j] - d.xanchor[pivot], sign * F) @ d.xaxis[pivot]
                    )
                    opening_work[h, k] += tau * dq[k]
                    if f[0] > 0.15 and 0.32 < now[k] < 1.35:
                        touched[h].add(k)
                min_normal = min(min_normal, f[0])
                worst_cone_excess = max(
                    worst_cone_excess, np.hypot(f[1], f[2]) - c.friction[j, 0] * f[0]
                )
                max_gap = max(max_gap, c.dist[j] if f[0] > 0.1 else 0.0)
                for box, other, sgn in ((u, right, -1), (v, left, 1)):
                    if box < 0:
                        continue
                    category = (
                        0
                        if other in fingers
                        else 1
                        if m.body_rootid[m.geom_bodyid[other]] in other_hand
                        else 2
                        if other in walls
                        else 3
                        if 1 <= owners[other] <= t.ncartons
                        else 4
                    )
                    impulse[box, category] += sgn * dt * F
                    if detailed and box <= t.ncartons:
                        contact_trace.partner(
                            i, substep, box, names[other], sgn * dt * F, dt * f[0]
                        )
                    elif (
                        not detailed
                        and contact_trace is not None
                        and box == contact_trace.box_id + 1
                        and i > contact_trace.first
                    ):
                        contact_trace.add(
                            i, m.geom(other).name, sgn * dt * F, dt * f[0]
                        )
                count += 1
            if opening:
                paired_opening += int(
                    bool(
                        touched[0] and touched[1] and len(touched[0] | touched[1]) >= 2
                    )
                )
                last_angle = now
        if not opening:
            last_angle = d.qpos[hinge_q].copy()
        mj.mj_forward(m, d)
        p = momentum()
        if detailed:
            contact_trace.centres(i, d.subtree_com[ids].copy(), p.copy())
        delta = (p - p0) / t.control_dt
        residual = delta - (
            impulse.sum(axis=1) / t.control_dt + m.opt.gravity * masses[:, None]
        )
        integrated += residual * t.control_dt
        np.maximum(worst, abs(residual), out=worst)
        sq += residual**2
        p0 = p
        maxq = max(maxq, float(abs(s["qpos"][i] - d.qpos).max()))
        maxv = max(maxv, float(abs(s["qvel"][i] - d.qvel).max()))
        for j in range(len(ids)):
            # Sample only cleanly suspended intervals, identified by recorded
            # stage labels for the decomposition, never for the balance test.
            if j:
                active = s["index"][i] == j - 1 and s["phase"][i] in (
                    "carry",
                    "clear stock",
                )
            else:
                active = s["phase"][i] == "turn"
            if active:
                airborne[j] += 1
                supported[j] += impulse[j, :, 2]
    matrix = np.divide(
        supported,
        airborne[:, None] * t.control_dt * 9.81 * masses[:, None],
        out=np.zeros_like(supported),
        where=airborne[:, None] > 0,
    )
    row = {
        "xml": xml.name,
        "xml_sha256": hashlib.sha256(xml.read_bytes()).hexdigest(),
        "keyframe_ctrl_roundoff": key_error,
        "last_substep_ctrl_roundoff": command_error,
        "trajectory_sha256": r["trajectory_sha256"],
        "mujoco": mj.__version__,
        "samples": len(s["ctrl"]) - 1,
        "wrench_queries": count,
        "measured": "Isotropic friction. Every 40 ms, compare total contact force plus gravity to change in subtree linear momentum per second. Legacy scalar arrays report z. Opening work covers pad contact torques about hinges in spread phases only.",
        "qpos_peak_error": maxq,
        "qvel_peak_error": maxv,
        "exact_states": bool(maxq < 1e-8 and maxv < 1e-7),
        "objects": [m.body(i).name for i in ids],
        "mass_kg": masses.tolist(),
        "peak_balance_residual_N": worst[:, 2].tolist(),
        "rms_balance_residual_N": np.sqrt(sq[:, 2] / (len(s["ctrl"]) - 1)).tolist(),
        "net_impulse_residual_Ns": integrated[:, 2].tolist(),
        "peak_balance_xyz_N": worst.tolist(),
        "peak_by_axis_N": worst.max(axis=0).tolist(),
        "net_impulse_xyz_Ns": integrated.tolist(),
        "minimum_remaining_inward_stroke_mm": float(1000 * stroke_margin.min())
        if len(slide)
        else None,
        "opening_work_J_left_right_by_wall": opening_work.tolist(),
        "opening_work_J_left_right": opening_work.sum(axis=1).tolist(),
        "opening_simultaneous_pad_time_s": paired_opening * dt,
        "max_friction_cone_excess_N": float(worst_cone_excess),
        "max_active_positive_gap_mm": float(max_gap * 1000),
        "minimum_normal_N": float(min_normal),
        "carry_window_s": (airborne * t.control_dt).tolist(),
        "load_fraction_columns": [
            "pads",
            "other_hand_parts",
            "walls",
            "cartons",
            "other",
        ],
        "carry_load_fraction": matrix.tolist(),
        "warnings": d.warning.number.tolist(),
        "passed": bool(
            maxq < 1.0e-8
            and maxv < 1.0e-7
            and worst.max() < 0.05
            and worst_cone_excess < 1.0e-5
            and min_normal > -0.00001
            and max_gap < 1.0e-6
            and not d.warning.number.any()
        ),
    }
    if randomized:
        row.update(
            seed=r["seed"],
            initial_qpos_sha256=layout_hash,
            realized_model=r["model"]["fingerprint"],
        )
    write_json(path / "balance.json", row)
    return row

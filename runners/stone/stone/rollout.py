"""Record action-only runs. State playback is reserved for rendering."""

from __future__ import annotations

import csv
import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import mujoco
import numpy as np

from .config import ROOT, Task
from .env import PackingEnv
from .invariants import check_model, fingerprint
from .scene import build_xml


def write_json(path, obj):
    Path(path).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    )


def build(out=ROOT / "scenes" / "gusset", task=None):
    t = task or Task.gusset()
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    rows = {}
    for start in ("full", "folded", "open"):
        cfg = t.variant(start=start)
        path = out / (start + ".xml")
        from os.path import relpath

        from .linkage import ORIGINAL

        path.write_text(build_xml(cfg, meshdir=relpath(ORIGINAL / "assets", out)))
        m = mujoco.MjModel.from_xml_path(str(path))
        rows[start] = {
            "nq": m.nq,
            "nv": m.nv,
            "nu": m.nu,
            "ngeom": m.ngeom,
            "neq": m.neq,
            "nmocap": m.nmocap,
            "check": check_model(m, cfg),
            "fingerprint": fingerprint(cfg),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    write_json(out / "config.json", t.to_dict())
    write_json(out / "models.json", rows)
    return rows


def bodies(env):
    """Carton/hand/wall contact flags at the end of the policy interval."""
    m, d, a = env.model, env.data, env.audit
    c = d.contact
    g = c.geom[c.efc_address >= 0]
    roots = m.body_rootid[m.geom_bodyid[g]]
    active = []
    rim = np.array(
        [m.geom(w + "_panel").id for w in ("west", "east", "south", "north")]
    )
    if env.task.gussets:
        from .gusset import CORNERS

        rim = np.r_[rim, [m.geom(x + "_" + y + "_tab").id for x, y in CORNERS]]
    if env.task.rail_cells:
        from .paper import nodes

        rim = np.r_[rim, [m.geom(k).id for _, k in nodes(env.task)]]
    left = m.body("left").id
    right = m.body("right").id
    for box in a.box_ids:
        other = np.r_[g[roots[:, 0] == box, 1], g[roots[:, 1] == box, 0]]
        other_root = m.body_rootid[m.geom_bodyid[other]]
        active.append(
            [
                left in other_root,
                right in other_root,
                np.isin(other, rim).any(),
                m.geom("table").id in other,
                m.geom("deck").id in other,
            ]
        )
    return np.array(active)


def failure_witness(tr):
    """Classify the observed event without consulting the scenario label."""
    pos = tr["box_xyz"]
    flags = tr["touch"]
    tilt = tr["tilt_deg"]
    lift = tr["lifted"]
    tray = tr["tray_xyz"]
    times = tr["time"]
    events = []
    off = np.flatnonzero(tray[:, 2] < -0.05)
    if len(off) and tray[0, 1] - tray[off[0], 1] > 0.10:
        events.append(
            {
                "event": "tray_over_edge",
                "time_s": float(times[off[0]]),
                "box": None,
                "travel_m": float(tray[0, 1] - tray[off[0], 1]),
            }
        )
    for i in range(pos.shape[1]):
        high = np.flatnonzero(pos[:, i, 2] > pos[0, i, 2] + 0.06)
        fallen = np.flatnonzero(tilt[:, i] > 62)
        off = np.flatnonzero(pos[:, i, 2] < -0.05)
        rec = None
        if len(off) and len(high) and high[0] < off[0] and lift[:, i].any():
            after = np.flatnonzero((np.arange(len(times)) > high[0]) & ~flags[:, i, 1])
            index = after[0] if len(after) else off[0]
            rec = {
                "event": "lost_over_edge",
                "time_s": float(times[index]),
                "off_table_s": float(times[off[0]]),
            }
        elif len(fallen):
            contacts = np.flatnonzero(flags[:, i, 2] & (tilt[:, i] > 45))
            if (
                len(contacts)
                and (flags[:, i, 3] & flags[:, i, 2] & (tilt[:, i] > 60)).any()
                and not lift[:, i].any()
            ):
                rec = {
                    "event": "bridge_from_stock",
                    "time_s": float(times[contacts[0]]),
                }
            elif len(contacts) and lift[:, i].any():
                support = np.flatnonzero(flags[:, i, 0] & (tilt[:, i] > 25))
                rec = {
                    "event": "tip_over_rim",
                    "time_s": float(times[fallen[0]]),
                    "left_support_s": float(len(support) * (times[1] - times[0])),
                    "first_support_s": float(times[support[0]])
                    if len(support)
                    else None,
                }
        if rec:
            rec.update(
                box=i,
                peak_tilt_deg=float(tilt[:, i].max()),
                last_relative_xy_m=(pos[-1, i, :2] - tray[-1, :2]).tolist(),
            )
            events.append(rec)
    return events


def _state(env, action, phase, idx, reward, obs):
    t, a, d = env.task, env.audit, env.data
    loads = a.force[15 : 15 + t.ncartons].copy()
    normals = a.force[15 + t.ncartons :].reshape(2, 2, -1)
    q = d.qpos.copy()
    return {
        "time": env.steps * t.control_dt,
        "phase": phase,
        "index": idx,
        "action": action.copy(),
        "qpos": q,
        "qvel": d.qvel.copy(),
        "obs": obs.copy(),
        "target": env.drive.target.copy(),
        "ctrl": d.ctrl.copy(),
        "reward": reward,
        "packed": env.npacked,
        "stable": env.streak * t.control_dt,
        "open": env.open,
        "integrity": a.integrity,
        "tray_pad_Fz_N": a.tray_fz,
        "wrist_xyz": np.stack([d.body(s).xpos for s in ("left", "right")]),
        "wrist_quat": np.stack([d.body(s).xquat for s in ("left", "right")]),
        "pad_center_xyz": np.stack(
            [
                0.5 * (d.geom(k + "_plus_pad").xpos + d.geom(k + "_minus_pad").xpos)
                for k in ("left", "right")
            ]
        ),
        "tray_quat": d.xquat[a.tray_body].copy(),
        "shoulder_wrist_m": a.arm_lengths.copy(),
        "angles": env.angles.copy(),
        **(
            {
                "diagonal": d.qpos[a.diag_ids].copy(),
                "seam_m": d.ten_length[a.seam_ids].copy(),
            }
            if t.gussets
            else {}
        ),
        **(
            {
                "panel_q": d.qpos[a.flex_ids].copy(),
                "panel_join_m": d.ten_length[a.join_ids].copy(),
            }
            if t.rail_cells
            else {}
        ),
        "tray_xyz": d.xpos[a.tray_body].copy(),
        "box_xyz": d.xpos[a.box_ids].copy(),
        "box_quat": d.xquat[a.box_ids].copy(),
        "tilt_deg": np.rad2deg(env.tilt),
        "touch": bodies(env),
        "lifted": a.lifted.copy(),
        "carried": a.carried.copy(),
        "seated": env.seated.copy(),
        "deck_N": loads,
        "normal_N": normals.copy(),
        "grasp_Fz_N": a.fz.copy(),
        "force_max": a.interval_max.copy(),
        "min_clearance_m": env.margins.min(axis=1),
        "overlap_mm": a.interval_depth * 1000,
        "peak_N": a.interval_peak,
        "servo_N": d.actuator_force.copy(),
        "face_m": d.qpos[a.face_q].copy() if a.face_q is not None else np.empty(0),
        "lower_m": d.qpos[a.lower_q].copy() if a.lower_q is not None else np.empty(0),
        "delivered": a.delivered.copy(),
        "link_N": a.link_force.copy(),
        "link_peak_N": a.interval_links.copy(),
        "hands_off": env.hands_off,
        "ft_local": d.sensordata.copy(),
        "gap_m": np.array(
            [
                np.linalg.norm(
                    d.geom(k + "_plus_pad").xpos - d.geom(k + "_minus_pad").xpos
                )
                - t.pad_t
                for k in ("left", "right")
            ]
        ),
    }


def csv_trace(path, tr):
    n = tr["box_xyz"].shape[1]
    with Path(path).open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "time_s",
                "phase",
                "box_id",
                "packed",
                "stable_s",
                "reward",
                "max_overlap_mm",
                "peak_contact_N",
                "west_deg",
                "east_deg",
                "south_deg",
                "north_deg",
                "tray_x_m",
                "tray_y_m",
                "tray_z_m",
                "active_x_m",
                "active_y_m",
                "active_z_m",
                "active_tilt_deg",
                "left_tray_pad_peak_N",
                "right_tray_pad_peak_N",
                "right_minus_N",
                "right_plus_N",
                "pad_vertical_N",
                "deck_N",
                "active_margin_mm",
                "integrity",
                "hands_off",
            ]
            + [f"box{i}_seated" for i in range(n)]
        )
        for i, j in enumerate(tr["index"]):
            active = [] if j < 0 else [*tr["box_xyz"][i, j], tr["tilt_deg"][i, j]]
            forces = (
                []
                if j < 0
                else [
                    *tr["normal_N"][i, 1, :, j],
                    tr["grasp_Fz_N"][i, j],
                    tr["deck_N"][i, j],
                    tr["min_clearance_m"][i, j] * 1000,
                ]
            )
            row = [
                tr["time"][i],
                tr["phase"][i],
                j,
                tr["packed"][i],
                tr["stable"][i],
                tr["reward"][i],
                tr["overlap_mm"][i],
                tr["peak_N"][i],
                *np.rad2deg(tr["angles"][i]),
                *tr["tray_xyz"][i],
                *(active or [""] * 4),
                tr["force_max"][i, 7:9].max(),
                tr["force_max"][i, 9:11].max(),
                *(forces or [""] * 5),
                tr["integrity"][i],
                tr["hands_off"][i],
                *tr["seated"][i],
            ]
            w.writerow(
                [
                    round(float(x), 7) if isinstance(x, (float, np.floating)) else x
                    for x in row
                ]
            )


@dataclass
class Controls:
    """Open-loop wrist commands, with inert labels for recording and review.

    Row zero is the first command. No simulator state or handle is accepted.
    """

    action: np.ndarray
    phases: np.ndarray
    indices: np.ndarray
    draw_command: tuple[float, float] | None = None

    def validate(self, task, shape):
        n = len(self.action)
        if (
            n == 0
            or self.action.shape != (n, *shape)
            or self.phases.shape != (n,)
            or self.indices.shape != (n,)
            or self.phases.dtype.kind != "U"
            or self.indices.dtype.kind not in "iu"
            or self.action.dtype.kind != "f"
            or not np.isfinite(self.action).all()
            or np.max(abs(self.action)) > 1
            or self.indices.min() < -1
            or self.indices.max() >= task.ncartons
        ):
            raise ValueError("malformed open-loop wrist commands")
        if (
            task.draw_required
            and task.start == "full"
            and (
                np.shape(self.draw_command) != (2,)
                or not np.isfinite(self.draw_command).all()
                or self.draw_command[0] < 0
                or self.draw_command[1] <= 0
            )
        ):
            raise ValueError("invalid draw metadata for open-loop commands")

    def actions(self):
        for a, phase, index in zip(self.action, self.phases, self.indices, strict=True):
            self.phase = str(phase)
            self.index = int(index)
            yield a


def run(
    task: Task,
    scenario="nominal",
    seed=0,
    out=None,
    record=True,
    trace=False,
    closure_mm=None,
    controls: Controls | None = None,
    opening_checkpoint=None,
    on_transition=None,
):
    """Generate the full trajectory using wrist actions or the privileged teacher."""
    if (
        not task.gussets
        or task.start != "full"
        or scenario not in ("nominal", "tip", "bridge", "drop")
    ):
        raise ValueError("expected the full C10 tray and a known scenario")
    if opening_checkpoint is not None and (
        scenario != "nominal" or controls is not None
    ):
        raise ValueError("the opening policy must be embedded in the nominal teacher")
    tick = time.monotonic()
    env = PackingEnv(task)
    obs, info = env.reset(seed=seed)
    if controls is None:
        from .fold_control import PaperTeacher

        mode = "guided" if scenario == "nominal" else scenario
        if opening_checkpoint is None:
            policy = PaperTeacher(env, mode, trace, closure_mm)
        else:
            from .train_opening import OpeningTransfer

            policy = OpeningTransfer(
                env, mode, trace, closure_mm, checkpoint=opening_checkpoint
            )
    else:
        controls.validate(task, env.action_space.shape)
        policy = controls
    X = []
    if record:
        X.append(
            _state(
                env, np.zeros(env.action_space.shape, np.float32), "start", -1, 0.0, obs
            )
        )
    total = 0.0
    for action in policy.actions():
        obs, reward, term, trunc, info = env.step(action)
        total += reward
        if on_transition is not None:
            on_transition(env, term, trunc)
        if record:
            X.append(_state(env, action, policy.phase, policy.index, reward, obs))
        if term or trunc:
            break
    elapsed = time.monotonic() - tick
    a = env.audit
    tr = {k: np.array([s[k] for s in X]) for k in X[0]} if X else None
    witnesses = failure_witness(tr) if tr else []
    outcome = info["outcome"]
    if outcome == "running":
        outcome = witnesses[0]["event"] if witnesses else "policy_ended"
    result = {
        "scenario": scenario,
        "closure_mm": closure_mm,
        "seed": seed,
        "task": task.to_dict(),
        "realized": env.task.to_dict(),
        "outcome": outcome,
        "info": info,
        "audit": a.report(),
        "steps": env.steps,
        "sim_s": env.steps * task.control_dt,
        "cpu_wall_s": elapsed,
        "ret": total,
        "mechanism_events": witnesses,
        "final_tilt_deg": np.degrees(env.tilt).tolist(),
        "final_cartons_in_tray_frame_m": env.local.tolist(),
        "final_margin_mm": (env.margins * 1e3).tolist(),
        "min_angle_rad": float(env.angles.min()),
        "model": {
            "mujoco": mujoco.__version__,
            "nu": env.model.nu,
            "nbody": env.model.nbody,
            "nv": env.model.nv,
            "neq": env.model.neq,
            "nmocap": env.model.nmocap,
            "fingerprint": fingerprint(env.task),
            "check": env.structure,
        },
        "observed_shape": list(obs.shape),
        "initial_qpos_sha256": hashlib.sha256(env.initial_qpos.tobytes()).hexdigest(),
    }
    if controls is not None:
        result["open_loop"] = {
            "commands_sha256": hashlib.sha256(controls.action.tobytes()).hexdigest(),
            "length": len(controls.action),
        }
    if opening_checkpoint is not None:
        result["learned_opening"] = {
            "policy_sha256": hashlib.sha256(
                Path(opening_checkpoint).read_bytes()
            ).hexdigest(),
            "decisions": policy.decisions,
        }
    if hasattr(policy, "insertion"):
        result["insertion"] = policy.insertion
    result["draw_command_m_s"] = list(policy.draw_command)
    if out is not None:
        out = Path(out)
        out.mkdir(exist_ok=True, parents=True)
        if tr:
            np.savez_compressed(out / "trajectory.npz", **tr)
            result["trajectory_sha256"] = hashlib.sha256(
                (out / "trajectory.npz").read_bytes()
            ).hexdigest()
            csv_trace(out / "trace.csv", tr)
        write_json(out / "result.json", result)
    env.close()
    return result


def load(path):
    path = Path(path)
    result = json.loads((path / "result.json").read_text())
    with np.load(path / "trajectory.npz", allow_pickle=False) as f:
        tr = {k: f[k] for k in f.files}
    return result, tr


WALL_MODELS = {"reach": (1.675, 0.0), "elastic": (0.0, 3.0), "unrestrained": (0.0, 0.0)}


def replay(path, *, save=False, dt=None, extra_s=0.0, walls=None, impratio=None):
    """Re-integrate from reset with archived actions only, compare but never assign the states."""
    src, tr = load(path)
    digest = hashlib.sha256((Path(path) / "trajectory.npz").read_bytes()).hexdigest()
    if "trajectory_sha256" in src and digest != src["trajectory_sha256"]:
        raise ValueError("trajectory digest mismatch")
    if (
        not np.all(np.isfinite(tr["action"]))
        or np.max(abs(tr["action"])) > 1
        or len(tr["action"]) != src["steps"] + 1
    ):
        raise ValueError("malformed action record")
    t = Task(**src["task"])
    if walls is not None:
        if walls not in WALL_MODELS:
            raise ValueError("unknown flap model")
        limit, k = WALL_MODELS[walls]
        t = t.variant(wall_limit=limit, overfold_k=k)
    if dt is not None:
        t = t.variant(dt=dt)
    if impratio is not None:
        t = t.variant(impratio=float(impratio))
    if extra_s < 0 or (extra_s and not src["info"]["is_success"]):
        raise ValueError("extra_s is a non-negative post-success dwell")
    extra = int(np.ceil(extra_s / t.control_dt))
    required = t.dwell
    if extra:
        # Only lengthen the scoring window and timeout, preserving dynamics.
        t = t.variant(
            dwell=t.dwell + (extra + 1) * t.control_dt,
            horizon_s=t.horizon_s + extra_s + 1.0,
        )
    env = PackingEnv(t)
    obs, info = env.reset(seed=src["seed"])
    model_id = fingerprint(env.task)
    matches_model = model_id == src["model"]["fingerprint"]
    mismatch = 0
    drift = 0.0
    qerror = float(np.max(abs(env.data.qpos - tr["qpos"][0])))
    verror = float(np.max(abs(env.data.qvel - tr["qvel"][0])))
    oerror = float(np.max(abs(obs - tr["obs"][0])))
    rerror = 0.0
    valid_drift = 0.0
    steps = 0
    rollout = []

    def witness():
        a = env.audit
        d = env.data
        return {
            "time": env.steps * t.control_dt,
            "box_xyz": d.xpos[a.box_ids].copy(),
            "tray_xyz": d.xpos[a.tray_body].copy(),
            "lifted": a.lifted.copy(),
            "touch": bodies(env),
            "carried": a.carried.copy(),
            "integrity": a.integrity,
            "normal_N": a.force[15 + t.ncartons :].reshape(2, 2, -1).copy(),
            "tilt_deg": np.rad2deg(env.tilt),
        }

    rollout.append(witness())
    for i, action in enumerate(tr["action"][1:], 1):
        obs, reward, term, trunc, info = env.step(action)
        oerror = max(oerror, float(np.max(abs(obs - tr["obs"][i]))))
        rerror = max(rerror, float(abs(reward - tr["reward"][i])))
        rollout.append(witness())
        qerror = max(qerror, float(np.max(abs(env.data.qpos - tr["qpos"][i]))))
        verror = max(verror, float(np.max(abs(env.data.qvel - tr["qvel"][i]))))
        drift = max(
            drift,
            float(
                np.linalg.norm(
                    env.data.xpos[env.audit.box_ids] - tr["box_xyz"][i], axis=1
                ).max()
            ),
        )
        if info["integrity"] and tr["integrity"][i]:
            valid_drift = drift
        mismatch += int(info["packed"] != tr["packed"][i])
        steps = i
        if term or trunc:
            break
    same = bool(
        not extra
        and matches_model
        and steps == src["steps"]
        and mismatch == 0
        and qerror < 1e-8
        and verror < 1e-7
        and oerror < 1e-6
        and rerror < 1e-8
        and info["is_success"] == src["info"]["is_success"]
    )
    measured = {k: np.array([s[k] for s in rollout]) for k in rollout[0]}
    events = failure_witness(measured)

    def keys(items):
        return [(e["event"], e["box"]) for e in items]

    example = src["mechanism_events"]
    extra_drift = 0.0
    tail_stable = True
    ended = 0
    final_positions = env.data.xpos[env.audit.box_ids].copy()
    for _ in range(extra):
        if env.done:
            break
        _, _, _, _, info = env.step(np.zeros(env.action_space.shape, np.float32))
        tail_stable &= info["stable_s"] > 0
        extra_drift = max(
            extra_drift,
            float(
                np.linalg.norm(
                    env.data.xpos[env.audit.box_ids] - final_positions, axis=1
                ).max()
            ),
        )
        ended += 1
    retained = bool(
        ended == extra
        and tail_stable
        and info["stable_s"] + 1e-9 >= required + extra * t.control_dt
    )
    accepted = retained if extra else info["is_success"]
    same_mechanism = bool(
        (example or accepted)
        and keys(events) == keys(example)
        and accepted == src["info"]["is_success"]
        and (not t.gussets or (src["info"]["integrity"] and info["integrity"]))
    )
    result = {
        "mechanism_events": events,
        "same_mechanism": same_mechanism,
        "fingerprint": model_id,
        "source_model_matches": matches_model,
        "source_trajectory_sha256": digest,
        "exact_replay": same,
        "dt": t.dt,
        "steps": steps,
        "source_steps": src["steps"],
        "extra_dwell_s": ended * t.control_dt,
        "retained_success": retained,
        "extra_drift_mm": extra_drift * 1e3,
        "max_drift_while_both_valid_mm": valid_drift * 1e3,
        "obs_max_abs_error": oerror,
        "reward_max_error": rerror,
        "qpos_max_abs_error": qerror,
        "qvel_max_abs_error": verror,
        "maximum_box_drift_mm": drift * 1e3,
        "packed_count_mismatch_steps": mismatch,
        "info": info,
        "audit": env.audit.report(),
    }
    # Compare at the last common time before contact breaks and again after
    # the first impact. Never align the states by a fitted time warp.
    if src["scenario"] in ("tip", "drop", "bridge") and src["task"]["wrist_roll"]:
        from .evidence import EVENTS, loss

        mode = src["scenario"]
        j, _ = EVENTS[mode]
        measured["index"] = tr["index"][: steps + 1]
        try:
            orig = loss(tr, mode)
            actual = loss(measured, mode)
        except ValueError as exc:
            result["release"] = {"unobserved": str(exc)}
        else:
            drift_mm = 1e3 * np.linalg.norm(
                measured["box_xyz"][:, j] - tr["box_xyz"][: steps + 1, j], axis=1
            )
            invalid = env.audit.first_violation
            result["release"] = {
                "box": j,
                "time_s": float(measured["time"][actual]),
                "timing_delta_s": (actual - orig) * t.control_dt,
                "valid_at_loss": bool(measured["integrity"][actual]),
                "peak_drift_through_first_loss_mm": float(
                    drift_mm[: min(orig, actual) + 1].max()
                ),
                "first_violation_s": None if invalid is None else invalid - env.time0,
            }
    suffix = ("_" + str(dt) if dt is not None else "") + (
        f"_hold{extra_s:g}" if extra else ""
    )
    if walls is not None:
        result["wall_model"] = walls
        suffix += "_walls_" + walls
    if impratio is not None:
        result["impratio"] = t.impratio
        suffix += f"_impratio{t.impratio:g}"
    if save:
        write_json(Path(path) / ("replay" + suffix + ".json"), result)
    env.close()
    return result

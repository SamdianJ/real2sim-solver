"""Scientific replay. Run once to archive the force paths, controls and negative cases."""

import hashlib
import json
import time
from pathlib import Path

import mujoco as mj
import numpy as np
from ego5.engine import SIGNALS, Engine, expand
from ego5.judge import evaluate
from ego5.tasks import FPS, RATE, TOUCH, demo

DEADLINE = {"C18": 450, "C19": 380, "C20": 2025, "C21": 506, "C22": 378}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump(p, doc):
    def fallback(x):
        if isinstance(x, np.ndarray):
            return x.tolist()
        if hasattr(x, "item"):
            return x.item()
        raise TypeError(type(x))

    p.write_text(
        json.dumps(doc, indent=2, allow_nan=False, default=fallback) + "\n",
        encoding="utf8",
    )


class Scientific(Engine):
    """Check all substeps for external drives and accumulate actual component maxima."""

    def sample(self, t):
        out = super().sample(t)
        if t == 0:
            self.peak_by_channel = np.zeros(self.m.nu)
            self.peak_touch = np.zeros(self.m.nsensor)
            self.limits = np.zeros(self.m.nu)
            self.min_coord = np.full(self.m.nu, np.inf)
            self.max_coord = np.full(self.m.nu, -np.inf)
            self.peak_external = 0.0
            self.peak_passive_qfrc = 0.0
            self.peak_off = 0.0
            self.worst_step = 0.0
            self.raw_state = []
        d, m = self.d, self.m
        self.peak_external = max(
            self.peak_external,
            float(np.max(np.abs(d.qfrc_applied))),
            float(np.max(np.abs(d.xfrc_applied))),
        )
        self.peak_off = max(
            self.peak_off, float(np.max(np.abs(d.qfrc_actuator[m.nu :])))
        )
        self.peak_by_channel = np.maximum(
            self.peak_by_channel, np.abs(d.actuator_force)
        )
        self.peak_touch = np.maximum(self.peak_touch, d.sensordata)
        self.min_coord = np.minimum(self.min_coord, d.qpos[: m.nu])
        self.max_coord = np.maximum(self.max_coord, d.qpos[: m.nu])
        self.peak_passive_qfrc = max(
            self.peak_passive_qfrc, float(np.abs(d.qfrc_passive[m.nu :]).max())
        )
        self.worst_step = max(self.worst_step, abs(d.time - self._counter * self.dt))
        self.raw_state.append(
            np.concatenate(
                [d.qpos, d.qvel, d.ctrl, d.actuator_force, d.sensordata, d.ten_length]
            )
        )
        return out


def negative(k, u):
    v = u.copy()
    if k in ["C18", "C20"]:
        v[:, 3] = 0.0475
    elif k == "C19":
        v[:, :3] = v[0, :3]
        v[:, 3] = 0.025
    elif k == "C21":
        v[:, 3] = np.maximum(v[:, 3], 0.040)
    elif k == "C22":
        v[:, 0] += 0.04
    return v


def pairs(e):
    summary = {}
    names = []
    chunks = []
    for (a, b), contacts in sorted(e.pairs.items()):
        z = np.array(contacts)
        name = e.names[a] + " -> " + e.names[b]
        names.append(name)
        chunks.append(np.column_stack([np.full(len(z), len(names) - 1), z]))
        summary[name] = {
            "points": len(z),
            "start_s": z[0, 0],
            "last_s": z[-1, 0],
            "impulse_Ns": z[:, 1].sum() * e.dt,
            "force_z_on_second_Ns": z[:, 2].sum() * e.dt,
            "peak_point_N": z[:, 1].max(),
            "peak_depth_mm": z[:, 3].max() * 1e3,
        }
    return summary, {
        "pair_names": np.array(names, dtype=str),
        "point_contacts": np.vstack(chunks) if chunks else np.empty((0, 5)),
    }


def summary(
    k,
    path,
    label,
    rate=RATE,
    cut=False,
    miss=False,
    pretty=False,
    variation=None,
    save=True,
    model=None,
    frame_callback=None,
):
    e = Scientific(k, rate, pretty, cut=cut, model=model)
    m, d = e.m, e.d
    ref = demo(k)
    if miss:
        ref = negative(k, ref)
    a = e.reset(ref[0], log_pairs=True, variation=variation)
    wall = time.perf_counter()
    chunks = []
    if frame_callback:
        frame_callback(e, 0)
    for index, u in enumerate(ref[1:], 1):
        chunks.append(e.step(u))
        if frame_callback:
            frame_callback(e, index)
    y = np.vstack(chunks)
    wall = time.perf_counter() - wall
    assert np.isfinite(y).all()
    q = evaluate(k, y, rate, e.breaks)
    q.update(
        case=k,
        arm=label,
        rate=rate,
        intervals=len(y),
        wall_s=wall,
        solver=mj.mj_versionString(),
        reference_frames=[e.task.first, e.task.last],
        cut_target_contact=bool(cut),
        variation=variation or {},
        right_effort_N=e.peak_by_channel[:5],
        peak_touch_N=e.peak_touch,
        peak_abs_actuator=e.peak_by_channel,
        min_servo_qpos=e.min_coord,
        max_servo_qpos=e.max_coord,
        max_clock_error_s=e.worst_step,
        warnings=d.warning.number.tolist(),
        min_clearance_reset_mm=-1000 * a[11],
        peak_external=e.peak_external,
        peak_off_axis_drive=e.peak_off,
        min_effort_headroom_N=np.min(m.actuator_forcerange[:, 1] - e.peak_by_channel),
        command_min=np.min(ref, axis=0),
        command_max=np.max(ref, axis=0),
        max_cmd_violation_m=np.max(
            np.maximum(
                0,
                np.maximum(
                    np.stack([expand(x) for x in ref]) - m.actuator_ctrlrange[:, 1],
                    m.actuator_ctrlrange[:, 0] - np.stack([expand(x) for x in ref]),
                ),
            )
        ),
        nominal_clock=(len(ref) - 1) / FPS,
        active_state_mj_names=[m.joint(i).name for i in range(m.nu)],
    )
    q["gates"]["left_tip_force"] = e.left_peak <= 40.0
    q["success"] = all(q["gates"].values())
    if miss or cut:
        deadline = DEADLINE[k]
        partial = y[: (deadline - e.task.first) * e.sub]
        failed = {
            "C18": "no lid pinch",
            "C19": "no release of the first surface bond",
            "C20": "no opposed loading of wrap",
            "C21": "first trigger cycle missed",
            "C22": "no unassisted open cap",
        }[k]
        q.update(
            failure_at={
                "frame": deadline,
                "time_s": (deadline - e.task.first) / FPS,
                "diagnostic": failed,
                "peak_attributed_load_N": float(np.max(partial[:, 1] + partial[:, 2])),
                "peak_broken": int(partial[:, 24].max()),
                "peak_joint": float(partial[:, 16].max()),
                "peak_opposition_N": float(
                    np.max(np.minimum(partial[:, 1], partial[:, 2]))
                ),
            }
        )
    if k in ("C18", "C20"):
        ids = {m.geom_bodyid[g] for g in e.target}
        weight = sum(m.body_mass[b] for b in ids) * 9.81
        air = y[:, 21] > (0.056 if k == "C18" else 0.099)
        support = np.sum(y[air, 5:8], axis=1)
        q["support"] = {
            "weight_N": weight,
            "intervals": int(air.sum()),
            "vertical_N": np.mean(support) if air.any() else None,
            "relative_error": abs(np.mean(support) - weight) / weight
            if air.any()
            else None,
            "no_contact_s": float(
                np.count_nonzero(
                    air
                    & (np.sum(y[:, 1:5], axis=1) < TOUCH)
                    & (y[:, 8] + y[:, 9] < TOUCH)
                )
                / rate
            ),
        }
    channels = ["qpos", "qvel", "ctrl", "actuator", "sensors", "lengths"]
    vectors = np.split(
        np.array(e.raw_state), np.cumsum([m.nq, m.nv, m.nu, m.nu, m.nsensor]), axis=1
    )
    pair_summary, extra = pairs(e)
    q["pairs"] = pair_summary
    if save:
        dest = path / (label + ".npz")
        np.savez_compressed(
            dest,
            **dict(zip(channels, vectors)),
            **extra,
            diagnostics=y,
            signal_names=SIGNALS,
            commanded=ref,
            rate=rate,
            frame=np.arange(e.task.first, e.task.last + 1),
            reset=a,
            breaks=np.array(e.breaks).reshape(-1, 3),
        )
        q["archive_sha256"] = sha(dest)
    return q, vectors[0]

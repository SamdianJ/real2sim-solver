"""Measurements on the actual sheet and controlled folded-table trials."""

from __future__ import annotations

import csv
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import mujoco as mj
import numpy as np

from .config import Task
from .env import PackingEnv
from .fold_control import PaperTeacher
from .rollout import load, write_json
from .scene import build_xml


class Edges:
    """Top-edge sagitta in the instantaneous tray frame, independent of cameras.

    Remove translation, tilt and the straight chord between the *current*
    endpoints. Positive displacement bows out of the tray. Also report each
    end's height. A straight wall can rotate but has zero sagitta.
    """

    def __init__(self, m, t):
        self.base = m.body("tray").id
        self.n = t.rail_cells
        if self.n:
            self.ids = np.array(
                [
                    [m.site(side + f"_rib{i}_tip").id for i in range(self.n + 1)]
                    for side in ("south", "north")
                ]
            )

    def points(self, d):
        return (d.site_xpos[self.ids] - d.xpos[self.base]) @ d.xmat[self.base].reshape(
            3, 3
        )

    def bow(self, d):
        if not self.n:
            return np.zeros(2)
        p = self.points(d)
        v = p[:, -1, :2] - p[:, 0, :2]
        n = np.c_[-v[:, 1], v[:, 0]]
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1.0e-9)
        n *= np.sign(n[:, 1:]) * np.array([[-1], [1]])
        return ((p[:, self.n // 2, :2] - p[:, 0, :2]) * n).sum(axis=1) * 1e3


def measure_edges(path):
    path = Path(path)
    r, tr = load(path)
    t = Task(**r["realized"])
    m = mj.MjModel.from_xml_string(build_xml(t))
    d = mj.MjData(m)
    beam = Edges(m, t)
    series = []
    points = []
    for i, q in enumerate(tr["qpos"]):
        # Forward kinematics only. These states are not simulator inputs for
        # training, causal experiments, or the independent replay.
        d.qpos[:] = q
        mj.mj_kinematics(m, d)
        mj.mj_camlight(m, d)
        # mj_fwdPosition updates all site transforms and contact geometry.
        mj.mj_fwdPosition(m, d)
        series.append(beam.bow(d))
        points.append(beam.points(d))
    samples = np.asarray(series)
    with (path / "bow.csv").open("w") as f:
        out = csv.writer(f)
        out.writerow(["step", "time_s", "south_mm", "north_mm"])
        out.writerows(
            (i, float(tr["time"][i]), *map(float, v)) for i, v in enumerate(samples)
        )
    np.savez_compressed(
        path / "edges.npz",
        sagitta_mm=samples,
        tip_local_m=np.asarray(points),
        sides=["south", "north"],
        source=r["trajectory_sha256"],
    )
    p = (tr["time"] >= 28) & (tr["time"] <= 35)
    k = int(np.where(p, abs(samples).max(axis=1), 0.0).argmax())
    return {
        "peak_s": tr["time"][k].item(),
        "peak_bow_mm": samples[k].tolist(),
        "before_mm": samples[725].tolist(),
        "unloaded_mm": samples[850].tolist(),
    }


def case(job):
    name, params, controls = job
    t = Task.gusset(start="folded", **params)
    e = PackingEnv(t)
    e.reset(seed=0)
    p = PaperTeacher(e)
    for key, value in controls.items():
        if not hasattr(p, key):
            raise ValueError(key)
        setattr(p, key, value)
    beam = Edges(e.model, t)
    before = None
    peak = np.zeros(2)
    maxlead = 0.0
    rows = []
    release = None
    try:
        for a in p.unfold():
            _, _, ended, trunc, info = e.step(a)
            bow = beam.bow(e.data)
            ang = np.rad2deg(e.angles)
            if p.phase.startswith("spread"):
                maxlead = max(maxlead, float(ang[2:].mean() - ang[:2].mean()))
            if p.phase == "push long" and before is None:
                before = bow.tolist()
            if p.phase in ("push long", "hold long", "ease long"):
                peak = np.maximum(peak, bow)
            if p.phase == "back off" and release is None:
                release = ang.tolist()
            rows.append(
                [
                    e.steps * t.control_dt,
                    *ang.tolist(),
                    *bow.tolist(),
                    e.audit.interval_peak,
                    1e3 * e.audit.interval_depth,
                ]
            )
            if ended or trunc:
                break
        a = e.audit
        return {
            "name": name,
            "config": params,
            "actions": controls,
            "status": info["outcome"],
            "valid": info["integrity"],
            "open": info["open"],
            "witnessed": info["setup_witnessed"],
            "end_step": e.steps,
            "phase": p.phase,
            "loaded_both_s": float(a.pair_load_s),
            "free_open_s": info["free_open_s"],
            "lead_deg": maxlead,
            "prior_bow_mm": before,
            "peak_bow_mm": peak.tolist(),
            "unloaded_bow_mm": bow.tolist(),
            "withdraw_degrees": release,
            "final_degrees": ang.tolist(),
            "peak_N": float(a.peak_contact),
            "depth_mm": info["max_depth_mm"],
            "max_join_mm": float(getattr(a, "max_join", 0.0) * 1000),
            "max_seam_mm": float(a.max_seam * 1000),
            "max_bend_rad": float(getattr(a, "max_bend", 0.0)),
            "records": rows,
        }
    finally:
        e.close()


def plan():
    for n in (4, 6, 8, 10, 12):
        for dt in (0.00025, 0.0004, 0.0005, 0.0008, 0.001):
            yield f"n{n}_us{round(dt * 1e6)}", {"dt": dt, "rail_cells": n}, {}
    yield "rigid_rails", {"rail_cells": 0}, {}
    yield "skip_long_push", {}, {"do_square": False}
    yield "retract_early", {}, {"spread_stop": 0.51, "do_square": False}
    yield "right_stationary", {}, {"two_hands": False, "do_square": False}
    yield "miss_high", {}, {"engage": -0.006, "do_square": False}
    yield "cut_corner_bonds", {"seam_k": 0.0, "seam_c": 0.0}, {"do_square": False}
    yield "no_reinforcement", {"corner_slack": 0.0, "strip_slack": 0.0}, {}
    for k in (0.75, 1.25):
        t = Task.gusset()
        yield (
            f"stiffness_{k}",
            {
                "rail_bend": k * t.rail_bend,
                "rail_shear": k * t.rail_shear,
                "rail_root": k * t.rail_root,
            },
            {},
        )
    for press in (-0.003, 0.001, 0.003, 0.007):
        yield f"reach_{press}", {}, {"press": press}


def study(workers, out):
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=mp.get_context("spawn")
    ) as proc:
        rows = list(proc.map(case, plan()))
    history = {row["name"]: np.asarray(row.pop("records")) for row in rows}
    np.savez_compressed(
        out / "curves.npz",
        **history,
        columns=[
            "t_s",
            "west_deg",
            "east_deg",
            "south_deg",
            "north_deg",
            "south_mm",
            "north_mm",
            "point_N",
            "depth_mm",
        ],
    )
    write_json(out / "tests.json", rows)
    for row in rows:
        print(
            row["name"], row["valid"], row["witnessed"], np.round(row["peak_bow_mm"], 2)
        )
    return rows


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.resolve().is_relative_to(Path(__file__).resolve().parent):
        p.error("write test outputs outside the stone package")
    study(args.workers, args.out)

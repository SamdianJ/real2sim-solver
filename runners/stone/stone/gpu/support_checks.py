"""Cross-check device support loss against frozen poses without Warp.

All loads are from actual CUDA contacts. CPU and SAT distances refer to the
same pre-integration state and must not be used as reconstructed forces.
"""

import mujoco as mj
import numpy as np

from ..config import Task
from ..env import PackingEnv
from .record import NQ, WIDTH, I, R, X, rotations
from .verify_frames import separating_axis

FIELDS = ("support_index", "support_pose", "support_count", "support_rows")


def _evidence(parts, tol):
    """Require independent agreement beyond the resolution of collision queries."""
    if any(p["active"] for p in parts):
        return "active_constraints"
    if any(p["points"] for p in parts):
        return "inactive_contacts"
    if any(max(p["cpu_gap_m"], p["sat_gap_m"]) < -tol for p in parts):
        return "overlap_without_contacts"
    if all(min(p["cpu_gap_m"], p["sat_gap_m"]) > tol for p in parts):
        return "separated"
    return "near_touch_or_disagreement"


def _snapshot(env, pose, c, box, expected):
    m, d = env.model, env.data
    d.qpos[:] = pose[:NQ]
    mj.mj_normalizeQuat(m, d.qpos)
    mj.mj_fwdPosition(m, d)
    deviation = float(abs(d.xpos.ravel() - pose[X:R]).max())
    quat = pose[R:I].reshape(-1, 4).astype(float)
    orientation = float(abs(d.xmat - rotations(quat)).max())
    if (
        deviation > 2e-6
        or orientation > 5e-6
        or abs(np.linalg.norm(quat, axis=1) - 1).max() > 2e-6
    ):
        raise ValueError("incorrect pre-integration coordinates")
    ids = c[:, :2].astype(int)
    if not (
        np.array_equal(ids, c[:, :2]) and (ids >= 0).all() and (ids < m.ngeom).all()
    ):
        raise ValueError("bad geometry ID")
    deck = m.geom("deck").id
    assigned = env.audit.a[deck] == 15 + box
    g, h = ids.T
    selected = ((g == deck) & assigned[h]) | ((h == deck) & assigned[g])
    measured = c[selected & (c[:, 3] >= 0)]
    total = float(measured[:, 4].sum(dtype=float))
    if abs(total - expected) > 1e-8:
        raise ValueError("inconsistent support load")
    parts = []
    for geom in np.flatnonzero(assigned):
        dist = float(mj.mj_geomDistance(m, d, deck, geom, 0.01, None))
        gap, _ = separating_axis(m, d, deck, geom)
        pair = c[selected & ((g == geom) | (h == geom))]
        parts.append(
            {
                "geom": m.geom(geom).name,
                "sat_gap_m": float(gap),
                "cpu_gap_m": dist,
                "gpu_gap_m": float(pair[:, 2].min()) if len(pair) else None,
                "points": len(pair),
                "active": int((pair[:, 3] >= 0).sum()),
            }
        )
    if len(parts) != 6 or m.geom_margin[deck] or m.geom_margin[assigned].any():
        raise ValueError("incomplete deck contact set")
    # Bound the displacement of any point on the two bodies between the
    # stored fp32 transforms and the independent float64 reconstruction.
    # Widen the uncertainty band for this diagnostic only. The task's
    # support rule and the simulator's collision margin are untouched.
    targets = np.r_[deck, np.flatnonzero(assigned)]
    bodies = m.geom_bodyid[targets]
    arms = np.linalg.norm(m.geom_pos[targets], axis=1) + m.geom_rbound[targets]
    shift = np.linalg.norm(d.xpos - pose[X:R].reshape(-1, 3), axis=1)
    turn = np.linalg.norm(d.xmat - rotations(quat), axis=1)
    error = shift[bodies] + turn[bodies] * arms
    tol = float(m.opt.ccd_tolerance + error[0] + error[1:].max())
    return {
        "force_N": total,
        "points": int(selected.sum()),
        "active": len(measured),
        "position_error_m": deviation,
        "rotation_error": orientation,
        "uncertainty_m": tol,
        "evidence": _evidence(parts, tol),
        "parts": parts,
    }


def inspect(row, arrays, summary):
    key = row["period_key"]
    table, poses, counts, rows = [arrays[key + "_" + k] for k in FIELDS]
    loads = arrays[key + "_support"]
    first = {}
    for hit in summary["losses"]:
        first.setdefault(
            hit["world"], [hit[k] for k in ("step", "world", "box", "min_tick")]
        )
    wanted = [first[w] for w in sorted(first)]
    wanted.append([summary["start_step"] + loads.shape[1] // 2, 0, 1, 40])
    n = len(wanted)
    if not (
        np.array_equal(table, wanted)
        and table.dtype == counts.dtype == np.int32
        and poses.shape == (n, 3, I)
        and counts.shape == (n, 3)
        and rows.ndim == 4
        and rows.shape[:2] == (n, 3)
        and rows.shape[-1] == WIDTH
        and rows.dtype == poses.dtype == np.float32
        and np.isfinite(poses).all()
        and np.isfinite(rows).all()
        and np.all((counts > 0) & (counts <= rows.shape[2]))
    ):
        raise ValueError("invalid withdrawal witnesses")
    result = []
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        for i, (step, w, box, hit) in enumerate(wanted):
            start = min(max(hit, 1), 78) - 1
            frames = []
            for j in range(3):
                tick = start + j
                count = counts[i, j]
                if rows[i, j, count:].any():
                    raise ValueError("extra support witness rows")
                c = rows[i, j, :count]
                expected = loads[w, step - summary["start_step"], tick, box]
                frames.append(
                    {"tick": tick, **_snapshot(env, poses[i, j], c, box, expected)}
                )
            result.append(
                {
                    "step": step,
                    "world": w,
                    "box": box,
                    "hit": hit,
                    "control": i == n - 1,
                    "frames": frames,
                }
            )
    return result

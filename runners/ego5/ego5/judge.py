"""Evaluate intermediate and final events using contact pairs and measured states."""

import numpy as np

from .engine import S
from .tasks import (
    BONDS,
    FPS,
    HOLD,
    LID_GOAL,
    PACK_GOAL,
    RIM,
    SAFE_FORCE,
    SAFE_OVERLAP,
    TAPE_Z,
    TASKS,
    TOUCH,
)


def first(mask, default=None):
    rows = np.flatnonzero(mask)
    return int(rows[0]) if len(rows) else default


def trigger_cycles(q, load):
    """Return completed strokes without counting jitter at the hard stop."""
    peaks = []
    current = None
    for i in np.flatnonzero(((q >= 0.27) & (load > TOUCH)) | (q < 0.065)):
        if q[i] >= 0.27:
            if current is None or load[i] > load[current]:
                current = int(i)
        elif current is not None:
            peaks.append((current, int(i)))
            current = None
    return peaks, current is not None


def evaluate(key, y, rate, breaks=(), invalid=False):
    """y contains integration intervals only. F0 denotes the sample BEFORE y[0]."""
    if not len(y):
        return {"success": False, "invalid": True, "gates": {"nonempty": False}}
    clip = TASKS[key]
    dt = 1 / rate
    tail = y[-int(rate * HOLD / FPS) :]
    t = y[:, 0]
    f = lambda n: y[:, S[n]]
    time = lambda i: float(t[i]) if i is not None else None
    g = (f("R0") > TOUCH) & (f("R1") > TOUCH)
    load = f("R0") + f("R1")
    peak = float(max(np.max(y[:, 1:5]), np.max(y[:, 14:16])))
    q = f("q")
    stats = {
        "peak_digit_N": peak,
        "peak_nontarget_pair_N": float(f("peak_nontarget").max()),
        "max_overlap_mm": float(f("max_penetration").max() * 1000),
        "peak_effort_N": float(f("peak_actuator").max()),
        "slide_excess_mm": float(f("constraint_violation").max() * 1000),
        "right_bilateral_s": float(np.count_nonzero(g) * dt),
        "first_target_contact_s": time(first(load > TOUCH)),
        "right_contact_s": float(np.count_nonzero(load > TOUCH) * dt),
        "right_pair_peak_N": float(np.max(load)),
        "normal_impulse_Ns": [float(np.sum(y[:, i]) * dt) for i in range(1, 5)],
        "up_impulse_Ns": {
            n: float(f(n).sum() * dt) for n in ("up_tool", "up_mat", "up_other")
        },
        "last_xyz_m": y[-1, 18:21].tolist(),
    }
    gates = {
        "complete": len(y) == clip.length * (rate // FPS),
        "valid": not invalid and np.isfinite(y).all(),
        "force": peak <= SAFE_FORCE,
        "overlap": stats["max_overlap_mm"] <= SAFE_OVERLAP * 1e3,
    }
    if key in ("C18", "C19", "C20"):
        gates["opposition"] = stats["right_bilateral_s"] >= 0.08
    if key in ("C18", "C20"):
        limit, drift, goal = (
            (0.025, 0.004, LID_GOAL) if key == "C18" else (0.035, 0.005, PACK_GOAL)
        )
        drift_value = np.max(np.linalg.norm(tail[:, 18:21] - tail[0, 18:21], axis=1))
        xy_error = np.linalg.norm(y[-1, 18:20] - goal)
        stats.update(
            goal_error_mm=xy_error * 1000,
            drift_mm=drift_value * 1000,
            mat_hold_N=np.mean(tail[:, 6]),
            mat_min_N=np.min(tail[:, 8]),
            floor_peak_mm=f("floor").max() * 1000,
        )
        gates.update(
            goal=xy_error <= limit,
            supported=np.min(tail[:, 8]) > TOUCH,
            stable=drift_value < drift,
            released=np.max(tail[:, 1:5]) < TOUCH,
        )
        dt_air = f("floor") > (0.056 if key == "C18" else RIM + 0.003)
        stats["airborne_s"] = dt_air.sum() * dt
        stats["airborne_grip_s"] = (g & dt_air).sum() * dt
        stats["airborne_support_N"] = (
            float(np.mean(f("up_tool")[dt_air])) if dt_air.any() else None
        )
    if key == "C18":
        sep = f("floor") - f("pot_z") - 0.027
        events = [time(first(sep > 0.002))]
        stats.update(
            lift_mm=(f("z").max() - 0.063) * 1000,
            pot_motion_mm=float(np.linalg.norm(y[-1, 27:29])) * 1000,
            final_lateral_mm=np.linalg.norm(y[-1, 18:20] - y[-1, 27:29]) * 1000,
            pot_tilt_deg=float(np.rad2deg(np.max(f("pot_tilt")))),
            pot_hold_s=float(np.sum((f("pot_grip") > TOUCH) & g) * dt),
        )
        gates.update(
            lift=stats["lift_mm"] >= 16,
            braced=stats["pot_hold_s"] >= 0.08 and stats["pot_tilt_deg"] < 12,
            separated=stats["final_lateral_mm"] >= 65,
        )
    elif key == "C19":
        events = [float(breaks[0][0]) if len(breaks) else None]
        order = [int(b[1]) for b in breaks]
        n = len({b[0] for b in breaks})
        stats.update(
            broken=len(breaks),
            fraction=len(breaks) / BONDS,
            break_order=order,
            rupture_s=[float(b[0]) for b in breaks],
            rupture_mm=[float(b[2]) * 1e3 for b in breaks],
            end_lift_mm=(y[-1, 20] - TAPE_Z) * 1000,
        )
        gates.update(
            far_end=len(order) < BONDS,
            peeled=len(order) >= 0.6 * BONDS,
            progressive=n >= 3
            and order == list(range(BONDS - 1, BONDS - len(order) - 1, -1)),
            lifted=stats["end_lift_mm"] >= 70,
        )
    elif key == "C20":
        hi = f("floor") > RIM + 0.003
        over = first(hi)
        cross = first(f("y") < -0.078)
        events = [time(over)]
        comp = f("comp0") + f("comp1")
        stats.update(
            crush_mm=comp.max() * 1000,
            recovery_mm=np.max(np.abs(tail[:, 22:24]).sum(axis=1)) * 1000,
            cross_s=time(cross),
            cross_clearance_mm=float(1000 * (f("floor")[cross] - RIM))
            if cross is not None
            else None,
        )
        gates.update(
            clear=over is not None and cross is not None and over < cross and hi[cross],
            compression=stats["crush_mm"] >= 0.5,
            recovery=stats["recovery_mm"] < 0.5,
        )
    elif key == "C21":
        strokes, incomplete = trigger_cycles(q, load)
        events = [time(k[0]) for k in strokes]
        stats.update(
            strokes=len(strokes),
            peak_rad=float(q.max()),
            final_rad=float(q[-1]),
            release_s=[time(k[1]) for k in strokes],
            load_peaks_N=[float(load[k[0]]) for k in strokes],
        )
        gates.update(
            four_cycles=len(strokes) == 4 and not incomplete,
            returned=q[-1] < 0.065,
            released=np.max(tail[:, 1:3]) < TOUCH,
        )
    elif key == "C22":
        events = [time(first(q > np.pi / 4))]
        stats.update(
            peak_deg=float(np.rad2deg(q.max())),
            retained_deg=float(np.rad2deg(tail[:, 16].min())),
            tip_s=float(np.count_nonzero((f("tip0") + f("tip1")) > TOUCH) * dt),
        )
        gates.update(
            tip=stats["tip_s"] >= 0.03,
            open=stats["peak_deg"] >= 100,
            retained=stats["retained_deg"] >= 95,
            released=np.max(tail[:, 1:3]) < TOUCH,
        )
    ef = [clip.first + FPS * x if x is not None else None for x in events]
    ref = list(clip.frame_events)
    err = [round(x - r, 4) if x is not None else None for x, r in zip(ef, ref)]
    alignment = len(ef) == len(ref) and all(e is not None and abs(e) <= 15 for e in err)
    gates = {k: bool(v) for k, v in gates.items()}
    return {
        "success": all(gates.values()),
        "invalid": not gates["valid"],
        "gates": gates,
        "metrics": stats,
        "reference_events": ref,
        "sim_event_frames": ef,
        "event_error_frames": err,
        "temporal_fit": alignment,
    }

"""Shared timing statistics for Stone on CPU and CUDA."""

import json

import numpy as np


def write(path, value):
    def convert(obj):
        if isinstance(obj, np.generic):
            return obj.item()
        raise TypeError(type(obj))

    path.write_text(
        json.dumps(value, indent=2, allow_nan=False, default=convert) + "\n"
    )


def timing(periods, dt=0.04):
    n = len(periods)
    width = min(n, round(1 / dt))
    windows = np.convolve(periods, np.ones(width), mode="valid")
    return {
        "sim_s": n * dt,
        "wall_s": float(periods.sum()),
        "rtf": float(n * dt / periods.sum()),
        "slowest_second_rtf": float(width * dt / windows.max()),
        "p95_period_ms": float(1000 * np.percentile(periods, 95)),
        "p50_period_ms": float(1000 * np.median(periods)),
        "worst_period_ms": float(1000 * periods.max()),
        "slow_window_start_s": float(dt * np.argmax(windows)),
    }


def classify(log):
    terminal, trunc, success, packed, integrity, spill, errors, finite = log.T
    valid = bool(integrity.all() and not errors.any() and finite.all())
    passed = bool(
        valid
        and not trunc.any()
        and not spill.any()
        and not terminal[:-1].any()
        and terminal[-1]
        and not success[:-1].any()
        and success[-1]
        and packed[-1] == 6
    )
    return valid, passed


def distances(tr, ref):
    if len(tr["time"]) != len(ref["time"]) or not np.allclose(
        tr["time"], ref["time"], rtol=0, atol=1e-8
    ):
        raise ValueError("unaligned trajectory comparison")
    tray = 1e3 * np.linalg.norm(tr["tray_xyz"] - ref["tray_xyz"], axis=-1)
    box = 1e3 * np.linalg.norm(tr["box_xyz"] - ref["box_xyz"], axis=-1)
    both = np.column_stack([tray, box])
    # Anchor transport on the baseline centres, 6 cm above their initial z.
    # Use the same mask for both traces even when a candidate misses a lift.
    lifted = ref["box_xyz"][:, :, 2] > ref["box_xyz"][0, :, 2] + 0.06
    return {
        "position_rms_mm": float(np.sqrt(np.mean(both**2))),
        "carry_rms_mm": float(np.sqrt(np.mean(box[lifted] ** 2)))
        if lifted.any()
        else None,
        "carry_samples": int(lifted.sum()),
        "max_position_mm": float(both.max()),
        "max_tray_mm": float(tray.max()),
        "max_box_mm": float(box.max()),
        "peak_force_delta_N": float(tr["peak_N"].max() - ref["peak_N"].max()),
        "peak_depth_delta_mm": float(tr["overlap_mm"].max() - ref["overlap_mm"].max()),
    }


def batch_outcomes(log, reward, full_steps):
    """Classify each world without allowing a later reset to erase a failure."""
    if (
        log.ndim != 3
        or log.shape[-1] != 8
        or log.shape[:2] != reward.shape
        or log.shape[0] < 1
        or not 0 < log.shape[1] <= full_steps
        or not np.isfinite(reward).all()
        or (log[:, :, 3] < 0).any()
        or not np.isin(log[:, :, [0, 1, 2, 4, 5, 7]], [0, 1]).all()
    ):
        raise ValueError("invalid batched rollout record")
    worlds, steps = log.shape[:2]
    end = np.logical_or(log[:, :, 0], log[:, :, 1])
    stopped = np.where(end.any(axis=1), end.argmax(axis=1) + 1, 0)
    result = [classify(world) for world in log]
    valid, passed = np.array(result).T
    if steps < full_steps:
        passed = np.zeros(worlds, dtype=bool)
    return {
        "valid_worlds": int(valid.sum()),
        "passed_worlds": int(passed.sum()),
        "valid": valid.tolist(),
        "passed": passed.tolist(),
        "early_ends": int(((stopped > 0) & (stopped < full_steps)).sum()),
        "first_end_steps": stopped.tolist(),
        "final_packed": log[:, -1, 3].tolist(),
        "integrity_failures": int((~log[:, :, 4].astype(bool).all(axis=1)).sum()),
        "error_worlds": int(log[:, :, 6].any(axis=1).sum()),
        "reward_sum": reward.sum(axis=1, dtype=float).tolist(),
    }

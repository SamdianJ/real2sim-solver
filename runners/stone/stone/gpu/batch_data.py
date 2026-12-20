"""Offline verification for the interleaved full-batch benchmark.

Archive the complete decision log and reward for every world and cycle.
Retain a per-frame mean square and peak over 11 origins. For wrist forces
and torques keep sums of squares and maxima in one-second intervals. The
large, per-world state streams can be regenerated separately.
"""

from hashlib import sha256

import numpy as np

from ..v41 import digest, metadata, read_episode
from .grip_checks import inspect
from .stats import batch_outcomes
from .support_checks import FIELDS as SUPPORT_FIELDS
from .support_checks import inspect as support_checks

MODES = ("paced", "success")
HZ = 25
GRIP_KEYS = ("grip_witness", "grip_pose", "grip_count", "grip_contacts")


def support_summary(row, history, loads):
    """Verify the support latch at every recorded substep before resetting.

    Gate all attempts, including any reset suffix. Only list losses while
    following the original commands up to and including the first end.
    """
    from .incidents import THRESHOLD

    n = row["control_steps"]
    length = row["support_steps"]
    start = n - length
    if (
        length != min(n, 98)
        or loads.shape != (row["worlds"], length, 80, 10)
        or loads.dtype != np.float64
        or not np.isfinite(loads).all()
        or np.any(loads < 0)
    ):
        raise ValueError("invalid withdrawal support trace")
    supported = (loads > THRESHOLD).all(axis=2)
    if not np.array_equal(supported, history[:, start:] & 8 != 0):
        raise ValueError("support flag disagrees with tray loads")
    steps = np.arange(start, n)
    ends = np.array([v or n for v in row["first_end_steps"]])
    prior = (history[:, np.maximum(steps - 1, 0)] & 32) != 0
    matched = (steps[None] < ends[:, None]) & (steps[None] > 0)
    eligible = prior & matched[:, :, None]
    selected = eligible & ~supported
    result = []
    for w, k, i in zip(*np.nonzero(selected), strict=True):
        trace = loads[w, k, :, i]
        below = np.flatnonzero(trace <= THRESHOLD)
        result.append(
            {
                "world": int(w),
                "step": int(start + k + 1),
                "box": int(i),
                "first_tick": int(below[0]),
                "min_tick": int(trace.argmin()),
                "count": len(below),
                "longest": int(
                    max(
                        map(
                            len, np.split(below, np.flatnonzero(np.diff(below) > 1) + 1)
                        )
                    )
                ),
                "min_N": float(trace.min()),
                "mean_N": float(trace.mean()),
            }
        )
    return {
        "start_step": start + 1,
        "threshold_N": THRESHOLD,
        "prior_eligible": int(eligible.sum()),
        "losses": result,
        "worlds_with_loss": int(selected.any(axis=(1, 2)).sum()),
    }


def endpoints(row, arrays, folder=None):
    """Check failed nonterminal final cycles with the original host meter."""
    from ..config import Task
    from ..env import PackingEnv
    from .incidents import RAW_KEYS, audit_frame

    key = row["period_key"]
    expected = [
        w
        for w, ok in enumerate(row["passed"])
        if not ok and not row["first_end_steps"][w]
    ]
    if folder is not None:
        files = {f.name for f in folder.glob("endpoint-*.npz")}
        if files != {f"endpoint-{w}.npz" for w in expected}:
            raise ValueError("incomplete nonterminal samples")
    if not expected:
        return []
    checks = []
    loads = arrays[key + "_support"]
    with PackingEnv(Task.gusset()) as env:
        for w in expected:
            env.reset()
            env.steps = row["control_steps"] - 1
            prefix = f"{key}_end_{w}_"
            if folder is not None:
                with np.load(folder / f"endpoint-{w}.npz", allow_pickle=False) as z:
                    if set(z.files) != set(RAW_KEYS):
                        raise ValueError("wrong nonterminal fields")
                    arrays.update({prefix + k: z[k] for k in RAW_KEYS})
            sample = {k: arrays[prefix + k] for k in RAW_KEYS}
            np.testing.assert_array_equal(sample["loads"][:, 15:25], loads[w, -1])
            checks.append({"world": w, **audit_frame(env, sample)})
    return checks


def numerical_summary(counts, peak):
    """Summarize the contacts captured over all attempted integration steps."""
    if (
        counts.ndim != 3
        or counts.shape[2] != 6
        or peak.shape != counts.shape[:2]
        or not np.issubdtype(counts.dtype, np.integer)
        or not np.isfinite(peak).all()
        or np.any(peak < 0)
        or np.any(counts < 0)
    ):
        raise ValueError("invalid contact or solver record")
    zero, loaded, iterations, ncon, nefc, total = np.moveaxis(counts, 2, 0)
    if (
        np.any(loaded > zero)
        or np.any(zero > total)
        or np.any(total < ncon)
        or np.any(total > 80 * ncon)
        or np.any((peak > 0) != (loaded > 0))
    ):
        raise ValueError("inconsistent contact counts")
    return {
        "zero_normal_rows": int(zero.sum()),
        "loaded_zero_normal_rows": int(loaded.sum()),
        "loaded_zero_by_world": loaded.sum(axis=1).tolist(),
        "zero_normal_peak_N": float(peak.max()),
        "peak_contacts": int(ncon.max()),
        "peak_constraints": int(nefc.max()),
        "contact_rows": int(total.sum()),
        "solver_iterations": int(iterations.sum()),
    }


def wrench_blocks(delta):
    """Group component errors in N and Nm, preserving a partial last second."""
    n = len(delta)
    values = delta.reshape(n, 2, 2, 3).transpose(0, 2, 1, 3).reshape(n, 2, 6)
    starts = np.arange(0, n, HZ)
    squares = np.add.reduceat((values**2).sum(axis=-1), starts, axis=0)
    peak = np.maximum.reduceat(abs(values).max(axis=-1), starts, axis=0)
    return np.stack((squares, peak), axis=-1)


def force_window(row, arrays, episodes, *, observed=None, refs=None):
    """Keep the raw wrist samples around each command stream's largest force gap.

    Seconds are aligned to the beginning of the episode. Select on force only,
    then audit forces *and* torques at their original rates. A world contributes
    through the last pre-reset frame. Samples after that are zero padding.
    """
    key, worlds, n = row["period_key"], row["worlds"], row["control_steps"]
    stop = np.array([v or n for v in row["first_end_steps"]])
    blocks = arrays[key + "_wrench"]
    result = []
    for parity, mode in enumerate(MODES[:worlds]):
        group = np.arange(parity, worlds, 2)
        peaks = blocks[group, :, 0, 1]
        w, sec = (int(x) for x in np.unravel_index(peaks.argmax(), peaks.shape))
        start_sec, end_sec = max(0, sec - 1), min(sec + 2, peaks.shape[1])
        begin, end = start_sec * HZ, min(n, end_sec * HZ)
        name = key + "_peak_" + mode
        valid = np.arange(begin, end)[None] < stop[group, None]
        if observed is not None:
            gpu = observed[group, begin:end, 42:].copy()
            gpu[~valid] = 0
            arrays[name] = gpu
            arrays[name + "_cpu"] = refs[mode][2][begin:end].copy()
        gpu, cpu = arrays[name], arrays[name + "_cpu"]
        if (
            gpu.dtype != np.float32
            or cpu.dtype != np.float64
            or gpu.shape != (*valid.shape, 12)
            or cpu.shape != (end - begin, 12)
            or not np.isfinite(gpu).all()
            or not np.isfinite(cpu).all()
            or gpu[~valid].any()
        ):
            raise ValueError("invalid raw wrist samples")
        np.testing.assert_array_equal(
            cpu.astype(np.float32), episodes[parity][3]["next_obs"][begin:end, 42:]
        )
        delta = gpu - cpu
        delta[~valid] = 0
        for j, i in enumerate(group):
            # Do not sum the padded tail into the last partial CPU interval.
            length = int(valid[j].sum())
            rebuilt = np.zeros_like(blocks[i, start_sec:end_sec])
            if length:
                part = wrench_blocks(delta[j, :length])
                rebuilt[: len(part)] = part
            np.testing.assert_allclose(
                rebuilt, blocks[i, start_sec:end_sec], atol=1e-12, rtol=1e-12
            )
        idx = (sec - start_sec) * HZ
        window = abs(delta[w, idx : idx + HZ].reshape(-1, 2, 6)[:, :, :3])
        j, h, axis = (int(x) for x in np.unravel_index(window.argmax(), window.shape))
        t, k = idx + j, 6 * h + axis
        if not valid[w, t] or window[j, h, axis] != peaks[w, sec]:
            raise ValueError("inconsistent raw force peak")
        same = abs(delta[valid[:, t], t, k])
        # 5 N is a descriptive bin, never an acceptance criterion.
        mask = abs(delta[w, :, k]) > 5.0
        lo, hi = t, t
        while lo > 0 and mask[lo - 1]:
            lo -= 1
        while hi + 1 < len(mask) and mask[hi + 1]:
            hi += 1
        clipped = lo == 0 and begin > 0 or hi == len(mask) - 1 and end < stop[group[w]]
        result.append(
            {
                "mode": mode,
                "world": int(group[w]),
                "step": begin + t + 1,
                "first_step": begin + 1,
                "last_step": end,
                "hand": ("left", "right")[h],
                "axis": "XYZ"[axis],
                "cpu_N": float(cpu[t, k]),
                "gpu_N": float(gpu[w, t, k]),
                "peak_N": float(peaks[w, sec]),
                "matched_worlds": len(same),
                "median_N": float(np.median(same)),
                "above_5N": int((same > 5.0).sum()),
                "consecutive_samples": hi - lo + 1 if mask[t] else 0,
                "clipped": bool(mask[t] and clipped),
            }
        )
    return result


def diagnostics(row, log, blocks, packed_cpu):
    """Compare only like-for-like drives, stopping at the first end signal."""
    worlds, n = row["worlds"], row["control_steps"]
    stop = np.array([x or n for x in row["first_end_steps"]])
    if (
        blocks.shape != (worlds, (n + HZ - 1) // HZ, 2, 2)
        or not np.isfinite(blocks).all()
        or np.any(blocks < 0)
        or not np.all((stop >= 1) & (stop <= n))
        or packed_cpu.shape != (2, n)
    ):
        raise ValueError("invalid wrist or reference data")
    # Six coordinates per world and step, three per wrist. Within each
    # one-second interval the sum must include at least the peak, and it
    # cannot exceed the squared peak times the actual number of coordinates.
    counts = 6 * np.clip(stop[:, None] - np.arange(0, n, HZ), 0, HZ)
    squares, peaks = blocks[..., 0], blocks[..., 1]
    if np.any(squares < peaks**2 * (1 - 1e-12)) or np.any(
        squares > peaks**2 * counts[..., None] * (1 + 1e-12)
    ):
        raise ValueError("inconsistent wrist error bounds")
    rms = np.sqrt(squares.sum(axis=1) / (6 * stop[:, None]))
    total = np.sqrt(squares.sum(axis=(0, 1)) / (6 * stop.sum()))
    mismatch = log[:, :, 3] != packed_cpu[np.arange(worlds) % 2]
    mismatch &= np.arange(n)[None] < stop[:, None]
    duration = []
    for flags in mismatch:
        edge = np.flatnonzero(np.diff(flags, prepend=False, append=False))
        duration.append(int(np.max(edge[1::2] - edge[::2], initial=0)))
    return {
        "wrist_force_rms_N": float(total[0]),
        "wrist_force_max_N": float(peaks[:, :, 0].max()),
        "wrist_torque_rms_Nm": float(total[1]),
        "wrist_torque_max_Nm": float(peaks[:, :, 1].max()),
        "wrist_force_rms_by_world_N": rms[:, 0].tolist(),
        "wrist_torque_rms_by_world_Nm": rms[:, 1].tolist(),
        "packed_mismatch_by_world": mismatch.sum(axis=1).tolist(),
        "longest_mismatch_steps_by_world": duration,
    }


def carton_summary(row, log, history, cpu_delivery):
    """Check 10 carton predicates before reset. Bits 0..5 mean lifted, carried,
    delivered, supported, seated and packed. Bits 6..7 are in-transit for each
    hand. A lost latch only bounds an interruption to a 40 ms interval.
    """
    worlds, n = row["worlds"], row["control_steps"]
    if (
        history.dtype != np.uint8
        or history.shape != (worlds, n, 10)
        or cpu_delivery.shape != (2, n, 10)
        or cpu_delivery.dtype != bool
    ):
        raise ValueError("invalid carton history")
    lifted, carried, delivered, supported, seated, packed = [
        (history & (1 << bit)) != 0 for bit in range(6)
    ]
    in_transit = history >= 64
    if (
        np.any(in_transit & ~carried)
        or np.any(carried & ~lifted)
        or np.any(seated & ~supported)
        or np.any(packed != (carried & delivered & seated))
        or np.any(packed.sum(axis=2) != log[:, :, 3])
    ):
        raise ValueError("carton gates disagree with packed count or history")
    stop = np.asarray([j or n for j in row["first_end_steps"]])
    valid = np.arange(n)[None] < stop[:, None]
    expected = cpu_delivery[np.arange(worlds) % 2]
    mismatch = (delivered != expected).any(axis=2) & valid
    interrupted = (
        in_transit[:, :-1] & ~in_transit[:, 1:] & ~delivered[:, 1:] & valid[:, 1:, None]
    )
    lost = [
        [
            {"box": int(i), "first_step": int(interrupted[w, :, i].argmax() + 2)}
            for i in np.flatnonzero(interrupted[w].any(axis=0))
        ]
        for w in range(worlds)
    ]
    last = np.arange(worlds), stop - 1
    missing = expected[last] & ~delivered[last]
    on_deck = seated[last] & carried[last] & ~delivered[last]
    result = {
        "delivery_mismatch_by_world": mismatch.sum(axis=1).tolist(),
        "interrupted_transit": lost,
        "missing_delivery": [np.flatnonzero(v).tolist() for v in missing],
        "seated_without_handoff": [np.flatnonzero(v).tolist() for v in on_deck],
    }
    if row.get("settings", {}).get("multi_axis"):
        # Saved predicates establish which gates changed, without guessing
        # forces that were not retained in the original timed measurement.
        prior = np.maximum(stop - 2, 0)
        ids = np.arange(worlds)
        before = history[ids, prior]
        after = history[ids, stop - 1]
        lost_support = (before & 32 != 0) & (after & 8 == 0)
        lost_seat = (before & 32 != 0) & (after & 16 == 0)
        result.update(
            last_support_loss=[np.flatnonzero(v).tolist() for v in lost_support],
            last_unseated=[np.flatnonzero(v).tolist() for v in lost_seat],
            last_carton_flags=after.tolist(),
        )
    return result


def losses(row, history, samples):
    """Validate the first observed opposed-grip interruption per carton.

    The scorer runs at 2 kHz. The probe only inspects a period when adjacent
    logged boundaries straddle a loss before delivery. It cannot diagnose
    a transient loss and recovery contained within a single period.
    """
    evidence, pose, count, contacts = samples
    worlds, n = row["worlds"], row["control_steps"]
    w, i = np.nonzero(evidence[:, :, 0])
    if (
        evidence.shape != (worlds, 10, 7)
        or pose.shape != (len(w), 289 + 124 + 3 * 166)
        or count.shape != (len(w),)
        or contacts.shape != (len(w), row["settings"]["nconmax"], 16)
        or np.any(count < 0)
        or np.any(count > contacts.shape[1])
        or not all(np.isfinite(r).all() for r in samples)
    ):
        raise ValueError("incorrect grip sample shape or data")
    before, after = history[:, :-1], history[:, 1:]
    lost = (before >= 64) & (after < 64) & (((before | after) & 4) == 0)
    stop = np.asarray([s or n for s in row["first_end_steps"]])
    lost &= np.arange(1, n)[None, :, None] < stop[:, None, None]
    first = np.zeros((worlds, 10), dtype=int)
    if n > 1:
        first = np.where(lost.any(axis=1), lost.argmax(axis=1) + 2, 0)
    seen = np.where(evidence[:, :, 0] <= stop[:, None], evidence[:, :, 0], 0)
    np.testing.assert_array_equal(first, seen)
    rows = []
    for j, (a, b) in enumerate(zip(w, i, strict=True)):
        end, t, h, u, v, dot, deck = evidence[a, b]
        step, tick, hand = map(int, (end, t, h))
        if (
            not (end == step and t == tick and h == hand)
            or not (2 <= step <= n and 0 <= tick < 80 and hand in (0, 1))
            or not int(history[a, step - 2, b]) & (64 << hand)
            or (u > 0.2 and v > 0.2 and dot < -0.72 * u * v)
            or contacts[j, count[j] :].any()
        ):
            raise ValueError("unconfirmed grip loss")
        if step <= stop[a]:
            rows.append(
                {
                    "world": int(a),
                    "carton": int(b),
                    "hand": hand,
                    "step": step,
                    "tick": tick,
                    "time_s": (80 * (step - 1) + tick + 1) * 0.0005,
                    "pad_N": [float(u), float(v)],
                    "dot_N2": float(dot),
                    "deck_N": float(deck),
                    "record": j,
                }
            )
    return rows


def comparison(folder, row, cpu, arrays):
    key = row["period_key"]
    worlds, n = row["worlds"], row["control_steps"]
    with np.load(folder / "trace.npz", allow_pickle=False) as z:
        for name in ("log", "reward"):
            arrays[key + "_" + name] = z[name]
        if row.get("carton_history", False) != ("carton_history" in z):
            raise ValueError("carton history metadata mismatch")
        if "carton_history" in z:
            arrays[key + "_cartons"] = z["carton_history"]
            arrays[key + "_contact_counts"] = z["contact_counts"]
            arrays[key + "_max_load"] = z["max_load"]
            for name in GRIP_KEYS:
                arrays[key + "_" + name] = z[name]
        if ("support" in z) != bool(row.get("support_steps", 0)):
            raise ValueError("wrong support recording mode")
        if "support" in z:
            arrays[key + "_support"] = z["support"]
        tape = set(z.files).intersection(SUPPORT_FIELDS)
        if tape != (set(SUPPORT_FIELDS) if row.get("support_capture") else set()):
            raise ValueError("withdrawal capture does not match metadata")
        for name in SUPPORT_FIELDS:
            if name in tape:
                arrays[key + "_" + name] = z[name]
        pos = z["xyz"]
        obs = z["proprio"]
    if pos.shape != (worlds, n, 11, 3) or obs.shape != (worlds, n, 54):
        raise ValueError("wrong shape for batched state sample")
    if not np.isfinite(pos).all() or not np.isfinite(obs).all():
        raise ValueError("invalid batched state sample")
    mse = np.zeros((worlds, n), dtype=np.float32)
    peak = np.zeros_like(mse)
    blocks = np.zeros((worlds, (n + HZ - 1) // HZ, 2, 2), dtype=np.float64)
    ref = {}
    for mode in MODES:
        path = cpu / mode / "trajectory.npz"
        if digest(path) != metadata(mode)["trajectory_sha256"]:
            raise ValueError("different 4.1 CPU reference")
        with np.load(path, allow_pickle=False) as z:
            ref[mode] = (
                np.concatenate((z["tray_xyz"][1:, None], z["box_xyz"][1:]), axis=1),
                z["ctrl"][1:],
                z["ft_local"][1:],
                z["packed"][1:],
                z["delivered"][1:],
            )
    for w in range(worlds):
        # A same-step auto-reset starts a fresh episode only on the *next*
        # action. A failed early terminal still counts in the error window.
        stop = row["first_end_steps"][w] or n
        xyz, motor, wrench, _, _ = ref[MODES[w % 2]]
        np.testing.assert_allclose(
            obs[w, :stop, 28:42], motor[:stop], atol=1e-6, rtol=0
        )
        sq = np.sum(((pos[w, :stop] - xyz[:stop]) * 1e3) ** 2, axis=-1)
        mse[w, :stop] = sq.mean(axis=1)
        peak[w, :stop] = np.sqrt(sq.max(axis=1))
        part = wrench_blocks(obs[w, :stop, 42:] - wrench[:stop])
        blocks[w, : len(part)] = part
    arrays[key + "_mse_mm2"] = mse
    arrays[key + "_max_mm"] = peak
    arrays[key + "_wrench"] = blocks
    packed = np.stack([ref[mode][3][:n] for mode in MODES])
    log = arrays[key + "_log"]
    result = errors(row, mse, peak) | diagnostics(row, log, blocks, packed)
    if row.get("settings", {}).get("multi_axis"):
        result["force_windows"] = force_window(
            row, arrays, [read_episode(m) for m in MODES], observed=obs, refs=ref
        )
    if row.get("carton_history"):
        cpu_delivery = np.stack([ref[mode][4][:n] for mode in MODES])
        arrays[key + "_cpu_delivered"] = cpu_delivery
        result.update(carton_summary(row, log, arrays[key + "_cartons"], cpu_delivery))
        grip = [arrays[key + "_" + k] for k in GRIP_KEYS]
        result["grip_losses"] = losses(row, arrays[key + "_cartons"], grip)
        result["grip_geometry"] = inspect(result["grip_losses"], *grip[1:])
        if row.get("support_steps"):
            result["withdrawal"] = support_summary(
                row, arrays[key + "_cartons"], arrays[key + "_support"]
            )
            result["endpoint_checks"] = endpoints(row, arrays, folder)
            if row.get("support_capture"):
                result["support_checks"] = support_checks(
                    row, arrays, result["withdrawal"]
                )
    return result


def errors(row, mse, peak):
    worlds, n = row["worlds"], row["control_steps"]
    stop = np.array([x or n for x in row["first_end_steps"]])
    mask = np.arange(n)[None] < stop[:, None]
    if (
        mse.shape != (worlds, n)
        or peak.shape != mse.shape
        or not np.isfinite(mse).all()
        or not np.isfinite(peak).all()
        or np.any(mse < 0)
        or np.any(peak < 0)
        or np.any(mse > 1.00001 * peak**2)
        or np.any(mse[~mask])
        or np.any(peak[~mask])
    ):
        raise ValueError("invalid batched position errors")
    w, j = np.unravel_index(peak.argmax(), peak.shape)
    return {
        "matched_frames": int(stop.sum()),
        "position_rms_mm": float(np.sqrt(mse[mask].mean(dtype=float))),
        "max_position_mm": float(peak.max()),
        "max_position_world": int(w),
        "max_position_time_s": 0.04 * int(j + 1),
        "rms_by_world_mm": np.sqrt(mse.sum(axis=1, dtype=float) / stop).tolist(),
        "peak_by_world_mm": peak.max(axis=1).tolist(),
        "peak_step_by_world": (peak.argmax(axis=1) + 1).tolist(),
    }


def verify(row, arrays, n):
    key, worlds = row["period_key"], row["worlds"]
    episodes = [read_episode(m) for m in MODES]
    streams = np.stack([r[2] for r in episodes], axis=1)
    packed = np.stack([r[3]["packed_after"] for r in episodes])
    cmd = np.ascontiguousarray(streams[:, np.arange(worlds) % 2])
    start = int(np.flatnonzero((streams[:, 0] != streams[:, 1]).any(axis=1))[0])
    log, reward = arrays[key + "_log"], arrays[key + "_reward"]
    if (
        worlds < 1
        or row["modes"] != list(MODES[:worlds])
        or row["evaluator"] != "tensor"
        or not n == len(cmd) == row["control_steps"]
        or row["substeps_per_world"] != n * 80
        or row["dt_ms"] != 0.5
        or row["control_hz"] != 25
        or row["transitions"] != n * worlds
        or log.shape != (worlds, n, 8)
        or row["scene_sha256"] != metadata(MODES[0])["model"]
        or row["versions"]["runtime"] != "4.1.0"
        or row["versions"]["mjwarp"] != "4.1.0"
        or row["first_difference"] != (start if worlds > 1 else None)
        or row["action_sha256"] != sha256(cmd.tobytes()).hexdigest()
    ):
        raise ValueError("incorrect batched controls or accounting")
    expected = batch_outcomes(log, reward, n)
    expected.update(errors(row, arrays[key + "_mse_mm2"], arrays[key + "_max_mm"]))
    expected.update(diagnostics(row, log, arrays[key + "_wrench"], packed))
    if row.get("settings", {}).get("multi_axis"):
        expected["force_windows"] = force_window(row, arrays, episodes)
    elif "force_windows" in row:
        raise ValueError("unexpected force windows")
    if row.get("carton_history"):
        counters = arrays[key + "_contact_counts"]
        if row.get("support_steps"):
            expected["withdrawal"] = support_summary(
                row, arrays[key + "_cartons"], arrays[key + "_support"]
            )
            expected["endpoint_checks"] = endpoints(row, arrays)
            if row.get("support_capture"):
                expected["support_checks"] = support_checks(
                    row, arrays, expected["withdrawal"]
                )
            elif "support_checks" in row or any(
                key + "_" + k in arrays for k in SUPPORT_FIELDS
            ):
                raise ValueError("unexpected withdrawal witnesses")
        elif "withdrawal" in row or key + "_support" in arrays:
            raise ValueError("unexpected support data")
        if counters.shape != (worlds, n, 6):
            raise ValueError("incorrect contact history length")
        expected.update(numerical_summary(counters, arrays[key + "_max_load"]))
        model = row["mapping"]
        if (
            not model["coefficient_cast_exact"]
            or model["gpu_iterations"] != 40
            or row["cuda_dt_s"] != float(np.float32(0.0005))
            or model["naconmax"] != worlds * row["settings"]["nconmax"]
            or model["njmax"] != row["settings"]["njmax"]
        ):
            raise ValueError("changed batched solver or timestep")
        if row["settings"]["complete_frames"]:
            completions = row["sat_completions_by_world"]
            hulls = row["hull_completions_by_world"]
            counters = ("recovered_by_world", "replaced_by_world")
            for name in counters:
                if (name in row) != bool(row["settings"].get("multi_axis")) or (
                    name in row and (len(row[name]) != worlds or min(row[name]) < 0)
                ):
                    raise ValueError("invalid narrow-phase retry count")
            if (
                len(completions) != worlds
                or len(hulls) != worlds
                or any(not 0 <= a <= b for a, b in zip(hulls, completions, strict=True))
                or any(hulls)
                and not row["settings"]["hull_frames"]
            ):
                raise ValueError("invalid contact-frame repair count")
        cpu_delivery = arrays[key + "_cpu_delivered"]
        expected.update(
            carton_summary(row, log, arrays[key + "_cartons"], cpu_delivery)
        )
        grip = [arrays[key + "_" + k] for k in GRIP_KEYS]
        expected["grip_losses"] = losses(row, arrays[key + "_cartons"], grip)
        rebuilt = inspect(expected["grip_losses"], *grip[1:])
        if len(rebuilt) != len(row["grip_geometry"]):
            raise ValueError("missing independent grip checks")
        for a, b in zip(rebuilt, row["grip_geometry"], strict=True):
            if a["record"] != b["record"]:
                raise ValueError("mispaired interruption and contact pose")
            np.testing.assert_allclose(a["pose_max_m"], b["pose_max_m"], atol=1e-10)
            for u, v in zip(a["pairs"], b["pairs"], strict=True):
                for k, val in u.items():
                    if k in ("geoms", "names", "kind"):
                        if val != v[k]:
                            raise ValueError("misclassified grip incident")
                    else:
                        np.testing.assert_allclose(val, v[k], atol=1e-10, rtol=1e-7)
        for i, episode in enumerate(episodes):
            overlaps = episode[0]["audit"]["longest_pad_and_floor_support_s"]
            np.testing.assert_array_equal(
                cpu_delivery[i, -1], np.asarray(overlaps) >= 0.008
            )
    elif key + "_cartons" in arrays or key + "_cpu_delivered" in arrays:
        raise ValueError("unexpected carton history")
    expected["transitions_per_second"] = worlds * n / row["wall_s"]
    for k, v in expected.items():
        if k.startswith("wrist_") or k in (
            "position_rms_mm",
            "rms_by_world_mm",
            "reward_sum",
            "transitions_per_second",
        ):
            np.testing.assert_allclose(row[k], v, atol=1e-10, rtol=1e-10)
        elif row[k] != v:
            raise ValueError(f"incorrect batch statistic {k}")

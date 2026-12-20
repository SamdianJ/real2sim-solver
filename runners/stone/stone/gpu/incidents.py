"""Check repeated, untimed windows on a CPU-only machine.

A fresh run can reproduce a class of failures. It cannot identify the cause
of a reset in an older run without its substep records. Never reconstruct
forces by evaluating a different engine at the recorded coordinates.
"""

from __future__ import annotations

import json
from hashlib import sha256

import mujoco as mj
import numpy as np

from ..config import Task
from ..env import PackingEnv
from ..motion import Drive, motor_targets
from ..paper_stages import STARTS, load_start
from ..v41 import read_episode
from .record import NB, NQ, NV, STRIDE, WIDTH, FrameAudit

FIELDS = (
    "terminated",
    "truncated",
    "success",
    "spilled",
    "integrity",
    "flags",
    "packed",
    "finite",
)
PEAKS = ("depth_m", "palm_N", "hands_N", "table_N", "tray_pad_N", "carton_pad_N")
WINDOW_KEYS = ("transitions", "metrics", "targets", "deck", "packed", "last_target")
RAW_KEYS = ("prior", "state", "stats", "contact", "invalid", "loads", "qvel", "cvel")
THRESHOLD = 0.45 * (Task.gusset().mass * 9.81)


def classify(depth, loads):
    """Maximum penetration and maxima of simultaneous forces per control step."""
    return np.column_stack(
        (
            depth.max(axis=1),
            loads[:, :, 2:5].max(axis=1),
            loads[:, :, 7:11].max(axis=(1, 2)),
            loads[:, :, 25:65].max(axis=(1, 2)),
        )
    ).astype(np.float32)


def events(log, previous, deck, goal):
    result = {}
    for w in np.flatnonzero(
        (log[:, 0] != 0)
        | (log[:, 1] != 0)
        | (log[:, 4] == 0)
        | (log[:, 5] != 0)
        | (log[:, 7] == 0)
    ):
        if not goal or tuple(log[w]) != (1, 0, 1, 0, 1, 0, 6, 1):
            result[int(w)] = ["end_or_invalid"]
    if goal:
        for w in np.flatnonzero(log[:, 2] == 0):
            result.setdefault(int(w), []).append("missed_goal")
    if previous is not None:
        for w in np.flatnonzero((previous & (deck <= THRESHOLD)).any(axis=1)):
            result.setdefault(int(w), []).append("lost_support")
    return result


def unpack(stats, rows):
    counts = stats[:, 4]
    if stats.shape != (81, 6) or np.any(counts < 0) or np.any(counts > 1024):
        raise ValueError("invalid per-frame contact counts")
    if rows.shape != (counts.sum(), WIDTH) or not np.isfinite(rows).all():
        raise ValueError("incomplete contact rows")
    contacts = np.zeros((81, counts.max(), WIDTH), dtype=rows.dtype)
    mask = np.arange(counts.max())[None, :] < counts[:, None]
    contacts[mask] = rows
    return contacts


def audit_frame(env, raw):
    """Replay all 80 substeps through the original host ContactAudit.

    This is local evidence, not a replay of earlier carry history. Kinematics
    are computed from each pre-step q solely to verify the tape's alignment.
    """
    meta, state, contact = raw["stats"], raw["state"], raw["contact"]
    m, a = env.model, env.audit
    if (
        state.shape != (81, STRIDE)
        or raw["prior"].shape != (NQ,)
        or raw["qvel"].shape != (NV,)
        or raw["cvel"].shape != (NB, 6)
        or raw["loads"].shape != (80, 65)
        or raw["invalid"].shape != (80,)
        or not all(np.isfinite(v).all() for v in raw.values())
    ):
        raise ValueError("invalid incident tape")
    rows = unpack(meta, contact)
    if (
        np.any(contact[:, :2] < 0)
        or np.any(contact[:, :2] >= m.ngeom)
        or np.any(contact[:, :2] != np.floor(contact[:, :2]))
    ):
        raise ValueError("unknown contact ID")
    frame = FrameAudit(env, (meta, state, rows))
    before = np.vstack((raw["prior"], state[:80, :NQ]))
    kin = mj.MjData(m)
    deviation = 0.0
    for j, q in enumerate(before):
        kin.qpos[:] = q
        mj.mj_normalizeQuat(m, kin.qpos)
        mj.mj_kinematics(m, kin)
        deviation = max(deviation, float(np.abs(kin.xpos - frame.pos[j]).max()))
    if deviation > 2e-6:
        raise ValueError("body coordinates inconsistent with incident poses")
    np.testing.assert_array_equal(before[-1], state[-1, :NQ])
    env.data.qvel[:] = raw["qvel"]
    env.data.cvel[:] = raw["cvel"]
    a.start_interval()
    # Track when the original audit first rejects the period.
    force, depth, rejected = [], [], []

    class Meter:
        def __call__(self):
            a.data = self.data
            try:
                a()
                force.append(a.force.copy())
                depth.append(max(0.0, float(-self.data.contact.dist.min(initial=0))))
                if not a.integrity:
                    rejected.append(len(force) - 1)
            finally:
                a.data = env.data

    frame.apply(Meter())
    a.finish_interval()
    force = np.array(force)
    np.testing.assert_allclose(force, raw["loads"], atol=1e-10, rtol=1e-12)
    np.testing.assert_allclose(
        a.min_support, force[:, 15:25].min(axis=0), atol=1e-10, rtol=1e-12
    )
    active = contact[contact[:, 3] >= 0]
    actual = classify(np.array(depth)[None], force[None])[0]
    failed = np.flatnonzero(raw["invalid"])
    if (
        not frame.flags
        and not (frame.status & 3)
        and rejected[:1] != failed[:1].tolist()
    ):
        raise ValueError("substep and host first violation disagree")
    # Evaluate a fresh CPU pose only for the single deepest contact.
    j = int(np.argmax(depth))
    c = rows[j, : meta[j, 4]]
    deepest = None
    if len(c):
        hit = c[int(np.argmin(c[:, 2]))]
        g, h = map(int, hit[:2])
        kin.qpos[:] = before[j]
        mj.mj_normalizeQuat(m, kin.qpos)
        mj.mj_fwdPosition(m, kin)
        gap = mj.mj_geomDistance(m, kin, g, h, 0.005, None)
        deepest = {
            "tick": j,
            "geoms": [m.geom(g).name, m.geom(h).name],
            "gpu_m": float(hit[2]),
            "cpu_m": float(gap),
            "normal_N": float(hit[4]),
        }
    return {
        "first_invalid": int(failed[0]) if len(failed) else None,
        "host_first_invalid": rejected[0] if rejected else None,
        "local_integrity": bool(a.integrity and not frame.flags and not frame.status),
        "position_error_m": deviation,
        "zero_normals": int(np.all(active[:, 7:10] == 0, axis=1).sum()),
        "max_contact_N": float(a.interval_peak),
        "peak_metrics": actual.tolist(),
        "deepest": deepest,
        "support_min_N": a.min_support.tolist(),
        "support_min_tick": force[:, 15:25].argmin(axis=0).tolist(),
        "below_or_at_threshold": (force[:, 15:25] <= THRESHOLD).sum(axis=0).tolist(),
    }


def verify_window(report, arrays):
    n, length = report["worlds"], report["steps"]
    stage = report["stage"]
    first = STARTS["success"][stage]
    commands = read_episode("success")[2][first : first + length]
    pre = load_start(stage)
    if (
        report["first_action"] != first
        or report["initial_sha256"] != sha256(pre.state.tobytes()).hexdigest()
        or report["action_sha256"] != sha256(commands.tobytes()).hexdigest()
        or tuple(report["fields"]) != FIELDS
        or tuple(report["peaks"]) != PEAKS
    ):
        raise ValueError("different window inputs")
    log, metrics, targets, deck, packed, last = (arrays[k] for k in WINDOW_KEYS)
    if (
        log.shape != (length, n, len(FIELDS))
        or log.dtype != np.int32
        or metrics.shape != (length, n, len(PEAKS))
        or metrics.dtype != np.float32
        or targets.shape != (length, n, 14)
        or targets.dtype != np.float32
        or deck.shape != (length, n, 10)
        or deck.dtype != np.float64
        or packed.shape != (length, n, 10)
        or packed.dtype != bool
        or last.shape != (n, 14)
        or last.dtype != np.float32
        or not all(np.isfinite(v).all() for v in arrays.values())
        or np.any(deck < 0)
        or np.any(metrics < 0)
    ):
        raise ValueError("invalid repeated-window arrays")
    if (
        not np.isin(log[:, :, :5], (0, 1)).all()
        or not np.isin(log[:, :, 7], (0, 1)).all()
        or np.any(log[:, :, 5] < 0)
        or np.any(log[:, :, 6] < 0)
        or np.any(log[:, :, 6] > 10)
    ):
        raise ValueError("invalid window outcomes")
    np.testing.assert_array_equal(packed.sum(axis=2), log[:, :, 6])
    drive = Drive(Task.gusset())
    pose = np.repeat(pre.arrays["drive.target"][None], n, axis=0)
    ending = (log[:, :, 0] | log[:, :, 1]).astype(bool)
    for k in range(length):
        pose = np.clip(
            pose + commands[k].reshape(2, 7).astype(float) * drive.increments,
            drive.low,
            drive.limit,
        )
        target = np.stack([motor_targets(v, drive.task) for v in pose])
        np.testing.assert_allclose(targets[k], target, atol=1e-6, rtol=0)
        pose[ending[k]] = pre.arrays["drive.target"]
    np.testing.assert_allclose(
        last, np.stack([motor_targets(v, drive.task) for v in pose]), atol=1e-6, rtol=0
    )
    return {
        "ends": int(ending.sum()),
        "integrity_failures": int((log[:, :, 4] == 0).sum()),
        "device_faults": int((log[:, :, 5] != 0).sum()),
        "nonfinite": int((log[:, :, 7] == 0).sum()),
        "first_end_steps": [
            int(np.flatnonzero(ending[:, w])[0] + 1) if ending[:, w].any() else 0
            for w in range(n)
        ],
        "peak_metrics": metrics.max(axis=(0, 1)).tolist(),
    }


def _audit(report, reader):
    if len(report["records"]) != report["repeats"]:
        raise ValueError("incomplete repeated window")
    horizon = len(read_episode("success")[2])
    last_is_goal = report["first_action"] + report["steps"] == horizon
    with PackingEnv(Task.gusset()) as env:
        result = {
            "worlds": report["worlds"],
            "steps": report["steps"],
            "stage": report["stage"],
            "preset": report["preset"],
            "repeats": [],
        }
        for i, records in enumerate(report["records"], 1):
            arrays = reader(str(i), WINDOW_KEYS)
            outcome = verify_window(report, arrays)
            log, deck, packed = (arrays[k] for k in ("transitions", "deck", "packed"))
            expected = []
            for k in range(report["steps"]):
                goal = report["first_action"] + k + 1 == horizon
                previous = packed[k - 1] if k and last_is_goal else None
                reasons = events(log[k], previous, deck[k], goal)
                if k == min(30, report["steps"] - 1) and i == 1:
                    reasons.setdefault(min(report["worlds"] - 1, 15), []).append(
                        "control"
                    )
                for w, why in sorted(reasons.items()):
                    expected.append(
                        {
                            "step": k + 1,
                            "world": w,
                            "reasons": why,
                            "file": f"{i}-{k + 1}-{w}",
                        }
                    )
            if expected != records:
                raise ValueError("incomplete incident selection")
            verified = []
            for entry in records:
                load_start(report["stage"]).restore(env)
                env.steps = report["first_action"] + entry["step"] - 1
                raw = reader(entry["file"], RAW_KEYS)
                local = audit_frame(env, raw)
                k, w = entry["step"] - 1, entry["world"]
                np.testing.assert_array_equal(
                    arrays["metrics"][k, w], np.array(local["peak_metrics"], np.float32)
                )
                np.testing.assert_array_equal(
                    arrays["deck"][k, w], np.array(local["support_min_N"])
                )
                if raw["invalid"].any() and log[k, w, 4]:
                    raise ValueError("ignored physical integrity rejection")
                if "lost_support" in entry["reasons"] and not any(
                    local["below_or_at_threshold"]
                ):
                    raise ValueError("unsupported support-loss claim")
                verified.append({**entry, **local})
            outcome["records"] = verified
            result["repeats"].append(outcome)
    return result


def audit_folder(root, bundle=None):
    report = json.loads((root / "result.json").read_bytes())
    prefix = "probe_" + root.name + "_"

    def reader(name, fields):
        with np.load(root / (name + ".npz"), allow_pickle=False) as f:
            if set(f.files) != set(fields):
                raise ValueError("incident fields differ")
            values = dict(f)
            if bundle is not None:
                for key, value in values.items():
                    dest = prefix + name + "_" + key
                    if dest in bundle:
                        raise ValueError("duplicate incident name")
                    bundle[dest] = value
            return values

    return {"group": root.name, "report": report, "audit": _audit(report, reader)}


def verify_probe(item, bundle):
    prefix = "probe_" + item["group"] + "_"

    def reader(name, fields):
        return {k: bundle[prefix + name + "_" + k] for k in fields}

    result = _audit(item["report"], reader)
    compare_audit(result, item["audit"])


def compare_audit(result, saved):
    def compare(x, y):
        if isinstance(x, dict):
            if x.keys() != y.keys():
                raise ValueError("incident metadata mismatch")
            for k in x:
                compare(x[k], y[k])
        elif isinstance(x, list):
            for a, b in zip(x, y, strict=True):
                compare(a, b)
        elif isinstance(x, float):
            np.testing.assert_allclose(x, y, atol=1e-12, rtol=1e-8)
        elif x != y:
            raise ValueError("incident outcome mismatch")

    compare(result, saved)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    from .stats import write

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    out = audit_folder(args.root)
    write(args.out, out)
    print(json.dumps(out, indent=2, allow_nan=False))

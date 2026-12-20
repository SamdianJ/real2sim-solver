"""Stress the first pick without changing the 2 kHz acceptance logic.

Reset each world to the same verified pick1 prefix. Identical action streams
are intentional. Repetitions probe numerical sensitivity of parallel contact
processing, not a population of real-world tasks. Never use these windows as
full-episode acceptance or speed measurements.
"""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..paper_gym import episode
from . import BATCH_PRESET, DEFAULT_PRESET
from .bridge import PRESETS, versions
from .env import Batch
from .stats import write


def run(preset, device, worlds, repeats):
    actions = episode("success")[2]
    with Batch(worlds, stage="pick1", settings=preset, device=device) as b:
        b.keep_samples = True
        start = b.worlds[0].steps
        commands = actions[start:1350]
        rows = []
        for trial in range(repeats):
            b.reset()
            count = np.zeros((worlds, 3), dtype=np.int64)
            peak = np.zeros(worlds)
            valid = np.ones(worlds, dtype=bool)
            for u in commands:
                x, reward, done, trunc, info = b.step(np.broadcast_to(u, (worlds, 14)))
                if done.any() or trunc.any():
                    raise RuntimeError("episode ended inside the handoff window")
                valid &= np.isfinite(x).all(axis=1) & np.isfinite(reward)
                valid &= np.array(
                    [
                        r["integrity"]
                        and not r["gpu_flags"]
                        and not r["recorder_flags"]
                        for r in info
                    ]
                )
                stats, _, samples = b.last_samples
                # Last slot is an observation forward, never an extra impulse.
                c = samples[:, :-1]
                active = (np.arange(c.shape[2]) < stats[:, :-1, 4, None]) & (
                    c[:, :, :, 3] >= 0
                )
                invalid = active & ~(c[:, :, :, 7:10] != 0).any(axis=3)
                loads = np.where(invalid, c[:, :, :, 4], 0.0)
                count[:, 0] += active.sum(axis=(1, 2))
                count[:, 1] += invalid.sum(axis=(1, 2))
                count[:, 2] += (loads > 0).sum(axis=(1, 2))
                np.maximum(peak, loads.max(axis=(1, 2)), out=peak)
            for w, e in enumerate(b.worlds):
                a = e.audit
                delivered = bool(a.delivered[0])
                loss = a.first_loss[0]
                rows.append(
                    {
                        "repeat": trial,
                        "world": w,
                        "valid": bool(valid[w] and not a.applied_force),
                        "carried": bool(a.carried[0]),
                        "delivered": delivered,
                        "first_loss_s": None if loss < 0 else float(loss - e.time0),
                        "delivery_s": float(a.delivery_times[0] - e.time0)
                        if delivered
                        else None,
                        "longest_overlap_s": float(a.longest_transfer[0]),
                        "contact_rows": int(count[w, 0]),
                        "zero_normals": int(count[w, 1]),
                        "loaded_zero_normals": int(count[w, 2]),
                        "peak_zero_normal_N": float(peak[w]),
                    }
                )
            print(
                preset,
                trial,
                sum(r["delivered"] for r in rows[-worlds:]),
                "/",
                worlds,
                flush=True,
            )
        return {
            "preset": preset,
            "stage": "pick1",
            "mode": "success",
            "worlds": worlds,
            "repeats": repeats,
            "first_action": start,
            "steps": len(commands),
            "initial_sha256": sha256(b.start.state.tobytes()).hexdigest(),
            "action_sha256": sha256(commands.tobytes()).hexdigest(),
            "trials": rows,
        }


def tensor_check(root, preset, device, worlds, repeats):
    """Record individual transport, handoff and seating flags in a larger batch.

    Check hand-specific transit latches at adjacent policy boundaries. This
    detects sustained losses, and cannot resolve a loss and recovery within
    the same policy interval. A full diagnostic run can use batch_speed's
    --history switch for the substep details of these interruptions.
    """
    from ..paper_stages import STARTS
    from .tensor import TensorEnv

    start, stop = STARTS["success"]["pick1"], 1350
    cmd = episode("success")[2][start:stop]
    trials = []
    with (
        TensorEnv(worlds, stage="pick1", settings=preset, device=device) as env,
        wp.ScopedDevice(device),
    ):
        controls = wp.array(np.repeat(cmd[:, None], worlds, axis=1))
        frames = env.engine.frames
        for r in range(repeats):
            env.reset()
            old = env.score.boxes.numpy().copy()
            if frames:
                frames.counts.zero_()
            incidents = []
            for j in range(len(cmd)):
                _, _, term, trunc, info = env.step(controls[j])
                if (
                    info["errors"].numpy().any()
                    or term.numpy().any()
                    or trunc.numpy().any()
                ):
                    raise ValueError(
                        f"premature reset or device fault at step {start + j + 1}"
                    )
                current = env.score.boxes.numpy().copy()
                lost = (
                    (old["in_transit"] == 1)
                    & (current["in_transit"] == 0)
                    & (old["delivered"][:, :, None] == 0)
                    & (current["delivered"][:, :, None] == 0)
                )
                for w, box, hand in np.argwhere(lost):
                    incidents.append(
                        {
                            "world": int(w),
                            "box": int(box),
                            "hand": int(hand),
                            "step": start + j,
                        }
                    )
                old = current
            row = {
                "repeat": r,
                "losses": incidents,
                **{
                    k: current[k][:, 0].tolist()
                    for k in ("carried", "delivered", "packed", "seated")
                },
                "sat": frames.counts.numpy().tolist() if frames else [],
            }
            trials.append(row)
            write(
                root,
                {
                    "preset": preset,
                    "stage": "pick1",
                    "worlds": worlds,
                    "versions": versions(),
                    "start": start,
                    "stop": stop,
                    "actions_sha256": sha256(cmd.tobytes()).hexdigest(),
                    "initial_sha256": env.initial_sha256[0],
                    "trials": trials,
                },
            )
            print(preset, r, "packed", sum(row["packed"]), "/", worlds, flush=True)
    return all(all(r["packed"]) for r in trials)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--worlds", default=4, type=int)
    p.add_argument("--repeats", default=5, type=int)
    p.add_argument("--device", default="cuda:0")
    p.add_argument(
        "--presets",
        nargs="+",
        choices=tuple(PRESETS),
    )
    p.add_argument(
        "--tensor", action="store_true", help="check one preset with device scoring"
    )
    a = p.parse_args()
    if min(a.worlds, a.repeats) < 1 or a.out.exists():
        p.error("specify a fresh file and positive counts")
    wp.config.log_level = wp.LOG_WARNING
    if a.tensor:
        if a.presets and len(a.presets) != 1:
            p.error("choose one preset for tensor scoring")
        name = a.presets[0] if a.presets else BATCH_PRESET
        return 0 if tensor_check(a.out, name, a.device, a.worlds, a.repeats) else 1
    rows = []
    for preset in a.presets or ["symbolic", "conditioned", DEFAULT_PRESET]:
        result = run(preset, a.device, a.worlds, a.repeats)
        if rows and any(
            rows[0][k] != result[k] for k in ("initial_sha256", "action_sha256")
        ):
            raise ValueError("unmatched handoff windows")
        rows.append(result)
        write(a.out, {"versions": versions(), "groups": rows})
    return 0 if all(r["valid"] for entry in rows for r in entry["trials"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())

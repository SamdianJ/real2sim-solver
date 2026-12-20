"""Matched segment throughput, with separate scored and device-only measurements.

These short windows are never used by rigid_optimizer to qualify a preset.
"""

from __future__ import annotations

import argparse
import gc
import time
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..paper_gym import episode
from ..paper_stages import STARTS
from . import DEFAULT_PRESET
from .bridge import PRESETS, versions
from .device import DevicePhysics
from .env import Batch
from .measure import Monitor
from .stats import timing, write


@wp.kernel(enable_backward=False)
def _status(
    observation: wp.array2d[float],
    rewards: wp.array[float],
    terminal: wp.array[bool],
    truncated: wp.array[bool],
    integrity: wp.array[bool],
    errors: wp.array[int],
    invalid: wp.array[int],
):
    w = wp.tid()
    # These fixed-length, nonterminal windows must never need a reset.
    bad = terminal[w] or truncated[w] or not integrity[w] or not wp.isfinite(rewards[w])
    for k in range(54):
        bad = bad or not wp.isfinite(observation[w, k])
    invalid[w] = invalid[w] | errors[w] | (int(bad) << 24)


def benchmark(folder, count, preset, stage, level, steps, device):
    stage = None if stage == "reset" else stage
    _, _, u, ref = episode("success")
    i0 = 0 if stage is None else STARTS["success"][stage]
    if steps < 1 or i0 + steps > len(u):
        raise ValueError("choose a window inside the success reference")
    # Identical action rows for scaling. Independent-control smoke tests live
    # in test_gpu.py. No saved poses are loaded inside a measured interval.
    acts = np.repeat(u[i0 : i0 + steps, None, :], count, axis=1)
    host = level not in ("tensor", "device")
    kwargs = {"evaluator": "window" if level == "gym" else level} if host else {}
    create = Batch if host else DevicePhysics
    if level == "tensor":
        from .tensor import TensorEnv

        create = TensorEnv
    now = time.perf_counter
    start = now()
    with (
        create(count, settings=preset, stage=stage, device=device, **kwargs) as b,
        ExitStack() as cleanup,
    ):
        dev = b.engine.device
        if not host:
            a_gpu = wp.array(acts, dtype=float, device=dev)
            inputs = [a_gpu[k] for k in range(steps)]
            if level == "tensor":
                flags = wp.zeros(count, dtype=int, device=dev)
                # Preload this module outside the timing window.
                wp.load_module(module=__name__, device=dev)
        else:
            inputs = acts
        b.reset()
        for act in inputs[: min(len(inputs), 5)]:
            b.step(act)
        b.reset()
        meter = Monitor(dev)
        dur = []
        valid = True
        meter.thread.start()
        cleanup.callback(meter.close)
        wp.synchronize_device(dev)
        t0 = last = now()
        for k, act in enumerate(inputs):
            if host:
                obs, r, term, trunc, infos = b.step(act)
                valid &= bool(
                    np.isfinite(r).all()
                    and np.isfinite(obs).all()
                    and all(
                        x["integrity"] and x["gpu_flags"] == x["recorder_flags"] == 0
                        for x in infos
                    )
                )
                ended = (term | trunc).any()
            elif level == "tensor":
                obs, r, term, trunc, info = b.step(act)
                wp.launch(
                    _status,
                    count,
                    [obs, r, term, trunc, info["integrity"], info["errors"], flags],
                    device=dev,
                )
                ended = False
            else:
                obs, flags = b.step(act)
                ended = False
            wp.synchronize_device(dev)
            end = now()
            dur.append(end - last)
            last = end
            if ended and k < steps - 1:
                valid = False
                break
        monitor = meter.finish(folder, t0, last)
        if not host:
            obs = obs.numpy()
            valid = bool(np.isfinite(obs).all() and not flags.numpy().any())
        ref_last = ref["next_obs"][i0 + len(dur) - 1]
        wall = sum(dur)
        result = {
            "level": level,
            "evaluator": "tensor" if level == "tensor" else kwargs.get("evaluator"),
            "stage": stage or "reset",
            "worlds": count,
            "settings": preset,
            "versions": versions(),
            "first_action": i0,
            "steps": len(dur),
            "substeps_per_world": 80 * len(dur),
            "valid_segment": valid and len(dur) == steps,
            "setup_s": t0 - start,
            "action_sha256": sha256(acts[: len(dur), 0].tobytes()).hexdigest(),
            "transitions_per_second": count * len(dur) / wall,
            "aggregate_rtf": count * len(dur) * 0.04 / wall,
            "max_final_target_error": float(abs(obs[:, 28:42] - ref_last[28:42]).max()),
            "max_final_joint_error": float(abs(obs[:, :14] - ref_last[:14]).max()),
            "flags": int(np.bitwise_or.reduce(flags.numpy()))
            if not host
            else int(np.bitwise_or.reduce([x["gpu_flags"] for x in infos])),
            **monitor,
            **timing(np.array(dur)),
        }
        np.savez_compressed(
            folder / "trace.npz",
            period_s=dur,
            obs=obs,
            qpos=b.engine.d.qpos.numpy(),
            qvel=b.engine.d.qvel.numpy(),
        )
        write(folder / "result.json", result)
    print(
        preset,
        level,
        stage,
        count,
        result["valid_segment"],
        round(result["transitions_per_second"], 2),
        "steps/s",
        round(result["p95_period_ms"], 2),
        "ms P95",
        "shared",
        result["shared_gpu"],
        flush=True,
    )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument("--counts", nargs="+", type=int, default=[1, 4, 16])
    cli.add_argument(
        "--presets",
        nargs="+",
        choices=tuple(PRESETS),
        default=["baseline", DEFAULT_PRESET],
    )
    cli.add_argument(
        "--levels",
        nargs="+",
        choices=("gym", "device", "tensor", "reference", "verify"),
        default=["device", "gym", "tensor"],
    )
    cli.add_argument(
        "--stages",
        nargs="+",
        choices=["reset", *STARTS["success"]],
        default=["draw", "insert"],
    )
    cli.add_argument("--steps", type=int, default=50)
    cli.add_argument("--repeats", type=int, default=2)
    args = cli.parse_args()
    if min(args.counts) < 1 or args.repeats < 1:
        cli.error("positive counts and repeats required")
    wp.config.log_level = wp.LOG_WARNING
    args.out.mkdir(exist_ok=False, parents=True)
    rows = []
    for rep in range(args.repeats):
        for count in args.counts:
            for stage in args.stages:
                for level in args.levels:
                    names = args.presets[::-1] if rep % 2 else args.presets
                    for preset in names:
                        folder = args.out / f"{rep}-{count}-{level}-{stage}-{preset}"
                        folder.mkdir()
                        row = benchmark(
                            folder, count, preset, stage, level, args.steps, args.device
                        )
                        rows.append({"repeat": rep, **row})
                        write(args.out / "runs.json", rows)
                        gc.collect()
    return 0 if all(r["valid_segment"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

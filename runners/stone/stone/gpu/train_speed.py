"""Measure a complete single-world TensorEnv paced rollout including reward.

All per-step checks are captured on the device. Synchronize after each
control boundary, read statistics once after the timed region. Do not use
these runs for hybrid-solver selection (different evaluator and logging).
"""

import argparse
import time
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..invariants import fingerprint
from ..paper_gym import episode
from . import DEFAULT_PRESET
from .bridge import PRESETS, versions
from .measure import Monitor
from .stats import classify, timing, write
from .tape import STRIDE, X
from .tensor import TensorEnv


@wp.kernel(enable_backward=False)
def _store(
    frame: int,
    obs: wp.array2d[float],
    reward: wp.array[float],
    terminated: wp.array[bool],
    truncated: wp.array[bool],
    success: wp.array[bool],
    packed: wp.array[int],
    integrity: wp.array[bool],
    spilled: wp.array[bool],
    errors: wp.array[int],
    log: wp.array2d[int],
    values: wp.array[float],
):
    valid = wp.isfinite(reward[0])
    for j in range(54):
        valid = valid and wp.isfinite(obs[0, j])
    log[frame, 0] = int(terminated[0])
    log[frame, 1] = int(truncated[0])
    log[frame, 2] = int(success[0])
    log[frame, 3] = packed[0]
    log[frame, 4] = int(integrity[0])
    log[frame, 5] = int(spilled[0])
    log[frame, 6] = errors[0]
    log[frame, 7] = int(valid)
    values[frame] = reward[0]


def trial(folder, preset, device, collect=False, *, realtime=False):
    if collect and realtime:
        raise ValueError("absolute-clock trials cannot enter throughput pairs")
    mode = "paced"
    doc, _, u, _ = episode(mode)
    n = len(u)
    folder.mkdir()
    wp.init()
    with TensorEnv(1, settings=preset, device=device) as env, wp.ScopedDevice(device):
        a = wp.array(np.ascontiguousarray(u[:, None, :]), dtype=float)
        actions = [a[i] for i in range(n)]
        log = wp.empty((n, 8), dtype=int)
        values = wp.empty(n, dtype=float)
        if collect:
            recorded = wp.empty((n, STRIDE), dtype=float)
            obs = wp.empty((n, 54), dtype=float)

        def advance(k):
            _, r, t, tr, info = env.step(actions[k])
            if collect:
                # Slot 80 comes from the observation forward. It and final
                # proprioception are preserved through a terminal auto-reset.
                wp.copy(
                    recorded,
                    env.engine.tape.state,
                    src_offset=80 * STRIDE,
                    dest_offset=k * STRIDE,
                    count=STRIDE,
                )
                wp.copy(obs, info["final_observation"], dest_offset=k * 54, count=54)
            wp.launch(
                _store,
                1,
                [
                    k,
                    info["final_observation"],
                    r,
                    t,
                    tr,
                    info["is_success"],
                    info["packed"],
                    info["integrity"],
                    info["spilled"],
                    info["errors"],
                    log,
                    values,
                ],
            )

        env.reset()
        for k in range(5):
            advance(k)
        env.reset()
        wp.synchronize_device(env.device)
        if realtime:
            from .cadence import analyze, periods, timed_steps
            from .evidence import STAGES
        meter = Monitor(env.device)
        meter.thread.start()
        stamps = []
        try:
            if realtime:
                begin, prev, bounds = timed_steps(
                    n, advance, lambda: wp.synchronize_device(env.device)
                )
                stamps = periods(bounds)
            else:
                begin = prev = time.perf_counter()
                for k in range(n):
                    advance(k)
                    wp.synchronize_device(env.device)
                    end = time.perf_counter()
                    stamps.append(end - prev)
                    prev = end
            monitor = meter.finish(folder, begin, prev)
        finally:
            meter.close()
        record = log.numpy()
        valid, passed = classify(record)
        commands = sha256(u.tobytes()).hexdigest()
        if commands != doc["commands_sha256"] or n != doc["steps"]:
            raise ValueError("incorrect action stream")
        extra = {}
        if realtime:
            extra["clock_ns"] = bounds
        if collect:
            cfg = env.score.cfg
            ids = np.r_[cfg.tray, cfg.boxes.numpy()].astype(int)
            extra["xyz"] = recorded.numpy()[:, X + 3 * ids[:, None] + np.arange(3)]
            extra["proprio"] = obs.numpy()
            if not all(np.isfinite(a).all() for a in extra.values()):
                raise ValueError("nonfinite rollout")
        np.savez_compressed(
            folder / "trace.npz",
            period_s=stamps,
            log=record,
            reward=values.numpy(),
            **extra,
        )
        row = {
            "scenario": mode,
            "preset": preset,
            "versions": versions(),
            "evaluator": "tensor",
            "paired": collect,
            "control_steps": n,
            "steps": 80 * n,
            "dt_ms": 0.5,
            "control_hz": 25,
            "valid": valid,
            "passed": passed,
            "packed": int(record[-1, 3]),
            "reward_sum": float(values.numpy().sum(dtype=float)),
            "scene_sha256": fingerprint(env.engine.task),
            "initial_sha256": env.initial_sha256[0],
            "action_sha256": commands,
            "period_within_40ms_pct": float(100 * np.mean(np.array(stamps) <= 0.04)),
            **monitor,
            **timing(np.array(stamps)),
        }
        if realtime:
            row["deadlines"] = analyze(bounds, STAGES)
            print("25 Hz on time", row["deadlines"]["on_time"], "/", n, flush=True)
        write(folder / "result.json", row)
        print(
            preset,
            folder.name,
            "valid",
            valid,
            "passed",
            passed,
            "RTF",
            round(row["rtf"], 4),
            "shared",
            row["shared_gpu"],
            flush=True,
        )
        return row


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument("--preset", choices=tuple(PRESETS), default=DEFAULT_PRESET)
    cli.add_argument("--repeats", type=int, default=2)
    cli.add_argument(
        "--realtime",
        action="store_true",
        help="Measure absolute 25 Hz control deadlines, including any backlog.",
    )
    cli.add_argument(
        "--pair",
        action="store_true",
        help="also run baseline in alternating order and record pre-reset poses and observations on both paths",
    )
    args = cli.parse_args()
    if args.repeats < 1:
        cli.error("positive repeat count required")
    if args.pair and args.preset == "baseline":
        cli.error("choose a distinct comparison preset")
    if args.pair and args.realtime:
        cli.error("run --realtime separately from paired throughput trials")
    args.out.mkdir(parents=True, exist_ok=False)
    wp.config.log_level = wp.LOG_WARNING
    rows = []
    for i in range(args.repeats):
        sequence = ["baseline", args.preset] if args.pair else [args.preset]
        for preset in sequence[::-1] if i % 2 else sequence:
            rows.append(
                trial(
                    args.out / str(len(rows) + 1),
                    preset,
                    args.device,
                    args.pair,
                    realtime=args.realtime,
                )
            )
    raise SystemExit(0 if all(x["passed"] for x in rows) else 1)

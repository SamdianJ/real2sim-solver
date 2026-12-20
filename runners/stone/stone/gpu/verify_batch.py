"""Cross-check heterogeneous CUDA rollouts, including same-step resets.

Use all public start stages at once. Most worlds sample different bounded
residual actions. Two use the original controls to cover a normal success
and an off-table termination. All observers score the very same physics
samples. There is no state restoration between commands in continuing worlds.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..paper_gym import episode
from ..paper_stages import NAMES
from . import DEFAULT_PRESET
from .bridge import versions
from .env import Batch
from .stats import write
from .tensor import _TensorDriver
from .verify_tensor import comparison


def verify(steps=105, seed=7123, preset=DEFAULT_PRESET, device="cuda:0"):
    if steps < 1:
        raise ValueError("positive length required")
    stages = [None, *NAMES]
    n = len(stages)
    rng = np.random.default_rng(seed)
    actions = {mode: episode(mode)[2] for mode in set(NAMES.values())}
    digest = sha256()
    events = []
    peaks = np.zeros(5)
    with (
        Batch(n, stage=stages, settings=preset, device=device) as host,
        wp.ScopedDevice(device),
    ):
        s = host.engine
        initial = host.reset()[0].copy()
        driver = _TensorDriver(host)
        np.testing.assert_array_equal(driver.reset().numpy(), initial)
        for j in range(steps):
            u = rng.uniform(-0.0125, 0.0125, size=(n, 14)).astype(np.float32)
            for i, e in enumerate(host.worlds):
                stage = stages[i]
                cmds = actions[NAMES.get(stage, "success")]
                if e.steps < len(cmds):
                    if stage in ("before_drop", "withdraw"):
                        u[i] = cmds[e.steps]
                    else:
                        u[i] += cmds[e.steps]
            u = np.clip(u, -1, 1)
            digest.update(u.tobytes())
            driver._advance(wp.array(u, device=device))
            if driver.errors.numpy().any():
                raise AssertionError((j, driver.errors.numpy()))
            target = s.target.reshape(-1, 7)
            target[:] = np.clip(
                target + u.reshape(-1, 7) * s.drive.increments,
                s.drive.low,
                s.drive.limit,
            )
            err = np.max(abs(driver.drive.pose.numpy() - target.reshape(n, 14)))
            if not np.isfinite(err) or err > 1e-12:
                raise AssertionError(("drive", j, err))
            x = driver.final.numpy().copy()
            _, r, t, tr, infos = host._consume(u, x)
            g = driver.score
            np.testing.assert_array_equal(g.terminated.numpy(), t)
            np.testing.assert_array_equal(g.truncated.numpy(), tr)
            np.testing.assert_array_equal(g.mask.numpy(), t | tr)
            diff = abs(g.reward.numpy() - r)
            if not np.isfinite(diff).all() or diff.max() > 2e-6:
                raise AssertionError(("reward", j, diff))
            tray, box, results = g.trays.numpy(), g.boxes.numpy(), g.results.numpy()
            for i, e in enumerate(host.worlds):
                try:
                    change = comparison(e, tray[i], box[i], results[i])
                except AssertionError as exc:
                    raise AssertionError((stages[i], j, exc)) from exc
                peaks = np.maximum(peaks, [diff[i], err, *change])
            wp.capture_launch(driver.automatic)
            mask = t | tr
            next_obs = s.obs.numpy()
            np.testing.assert_array_equal(x, driver.final.numpy())
            np.testing.assert_array_equal(next_obs[mask], initial[mask])
            np.testing.assert_array_equal(next_obs[~mask], x[~mask])
            for i in np.flatnonzero(mask):
                events.append(
                    {
                        "world": int(i),
                        "stage": stages[i],
                        "step": j + 1,
                        "outcome": infos[i]["outcome"],
                        "packed": infos[i]["packed"],
                    }
                )
                # The device already reset itself. Only restore the independent
                # host evaluator, never overwrite a CUDA world for this check.
                host.starts[i].restore(host.worlds[i])
                s.target[i] = s.reset_targets[i]
                host.end_contacts[i] = None
            host.finished[mask] = False
            np.testing.assert_array_equal(
                g.trays.numpy()["steps"], [e.steps for e in host.worlds]
            )
            if (j + 1) % 25 == 0:
                print(j + 1, len(events), "resets", flush=True)
        counts = Counter(x["outcome"] for x in events)
        sentinels = {("before_drop", "off_table"), ("withdraw", "success")}
        witnessed = {(x["stage"], x["outcome"]) for x in events}
        return {
            "preset": preset,
            "versions": versions(),
            "seed": seed,
            "steps": steps,
            "worlds": n,
            "stages": stages,
            "transitions": steps * n,
            "substeps": 80 * steps * n,
            "action_sha256": digest.hexdigest(),
            "initial_sha256": driver.initial_sha256,
            "perturbation": 0.0125,
            "max_reward_delta": peaks[0],
            "max_target_delta": peaks[1],
            "max_potential_delta": peaks[2],
            "max_history_delta": peaks[3],
            "max_geometry_delta_m": peaks[4],
            "events": events,
            "reset_counts": dict(counts),
            "matched_termination": True,
            "matched_reset": True,
            "passed": steps >= 98 and sentinels <= witnessed,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument("--preset", default=DEFAULT_PRESET)
    cli.add_argument("--seed", type=int, default=7123)
    cli.add_argument("--steps", type=int, default=105)
    args = cli.parse_args()
    if args.out.exists():
        cli.error("choose a new output file")
    wp.config.log_level = wp.LOG_WARNING
    record = verify(args.steps, args.seed, args.preset, args.device)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    write(args.out, record)
    print(record["transitions"], record["reset_counts"], record["passed"])
    raise SystemExit(0 if record["passed"] else 1)

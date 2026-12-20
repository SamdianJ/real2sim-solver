"""Single native CPU Gym reference timing. Excludes setup and array checks."""

import argparse
import platform
import time
from pathlib import Path

import gymnasium as gym
import mujoco as mj
import numpy as np

from ..paper_gym import episode
from .stats import timing, write


def benchmark(out, mode="paced"):
    doc, _, actions, ref = episode(mode)
    if mj.mj_versionString() != "4.1.0":
        raise RuntimeError("CPU comparison requires the 4.1.0 references")
    out.mkdir(parents=True, exist_ok=False)
    with gym.make(doc["env"]) as env:
        env.reset(seed=doc["seed"])
        for u in actions[:5]:
            env.step(u)
        start, _ = env.reset(seed=doc["seed"])
        np.testing.assert_array_equal(start["proprio"], ref["obs"][0])
        periods = []
        for i, u in enumerate(actions):
            t0 = time.perf_counter()
            x, r, te, tr, info = env.step(u)
            periods.append(time.perf_counter() - t0)
            exact = np.array_equal(x["proprio"], ref["next_obs"][i])
            marks = (
                np.float32(r),
                te,
                tr,
                info["packed"],
                info["integrity"],
                info["is_success"],
            )
            target = tuple(
                ref[k][i]
                for k in (
                    "reward",
                    "terminated",
                    "truncated",
                    "packed_after",
                    "valid",
                    "success",
                )
            )
            if not exact or marks != target:
                raise RuntimeError(f"CPU reference mismatch at {i}")
            if (i + 1) % 500 == 0:
                print(mode, i + 1, round(sum(periods), 2), flush=True)
    cpuinfo = Path("/proc/cpuinfo")
    cpu = platform.processor()
    if cpuinfo.exists():
        cpu = next(
            (
                s.split(":", 1)[-1].strip()
                for s in cpuinfo.read_text().splitlines()
                if s.startswith("model name")
            ),
            cpu,
        )
    row = {
        "mujoco": mj.mj_versionString(),
        "cpu": cpu,
        "scope": "one native Gym environment, timed env.step only",
        "scenario": mode,
        "commands_sha256": doc["commands_sha256"],
        "steps": len(periods),
        "info": info,
        "exact_sensor_and_reward_float32": True,
        "transitions_per_second": len(periods) / sum(periods),
        **timing(np.array(periods)),
    }
    np.savez_compressed(out / "trace.npz", period_s=periods)
    write(out / "result.json", row)
    print(row)
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mode", choices=("paced", "success"), default="paced")
    args = p.parse_args()
    benchmark(args.out, args.mode)

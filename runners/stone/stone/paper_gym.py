"""Replay public, normalized actions through the same Gymnasium API as a learner.

No MuJoCo state or control targets are read from disk. Compare every transition
with the exported sensor-only dataset, including nonterminal demonstration cuts.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
from pathlib import Path

import gymnasium as gym
import mujoco
import numpy as np

from .paper_check import MODES, OUT
from .rollout import write_json

DATA = OUT / "dataset"
AVAILABLE = ("paced", *MODES)


def episode(mode):
    if mujoco.mj_versionString() == "4.1.0":
        from .v41 import read_episode

        return read_episode(mode)
    return archive_episode(mode)


def archive_episode(mode):
    """The timing fit has its own manifest and uses the success array key."""
    if mode not in AVAILABLE:
        raise ValueError(f"choose from {AVAILABLE}")
    path = OUT / "paced" if mode == "paced" else DATA
    manifest = json.loads((path / "manifest.json").read_text())
    for name, value in manifest["files"].items():
        if sha256((path / name).read_bytes()).hexdigest() != value:
            raise ValueError(f"{name} checksum differs")
    if mode == "paced":
        ep = dict(
            manifest, begin=0, end_exclusive=manifest["steps"], gym_outcome="success"
        )
    else:
        ep = next(e for e in manifest["episodes"] if e["name"] == mode)
    with np.load(path / "actions.npz") as f:
        commands = f[manifest.get("action_key", mode)]
    with np.load(path / "transitions.npz") as f:
        ref = {k: f[k][ep["begin"] : ep["end_exclusive"]] for k in f.files}
    if sha256(commands.tobytes()).hexdigest() != ep[
        "commands_sha256"
    ] or not np.array_equal(commands, ref["action"]):
        raise ValueError("commands do not match dataset")
    return manifest, ep, commands, ref


def run(mode, *, out=None, source=episode):
    manifest, ep, commands, ref = source(mode)
    start = time.perf_counter()
    with gym.make(manifest["env"]) as env:
        obs, _ = env.reset(seed=ep["seed"])
        ret = 0.0
        for j, act in enumerate(commands):
            if not (
                env.observation_space.contains(obs)
                and env.action_space.contains(act)
                and np.array_equal(obs["proprio"], ref["obs"][j])
            ):
                raise ValueError(f"pre-action observation or action {mode} {j}")
            obs, rw, term, trunc, info = env.step(act)
            ret += rw
            if not (
                np.array_equal(obs["proprio"], ref["next_obs"][j])
                and np.float32(rw) == ref["reward"][j]
                and (term, trunc, info["packed"], info["integrity"], info["is_success"])
                == tuple(
                    ref[k][j]
                    for k in (
                        "terminated",
                        "truncated",
                        "packed_after",
                        "valid",
                        "success",
                    )
                )
            ):
                raise ValueError(f"step mismatch {mode} {j}")
        if info["outcome"] != ep["gym_outcome"] or (not term and not trunc) != bool(
            ref["demonstration_cut"][-1]
        ):
            raise ValueError("episode boundary")
    result = {
        "env": manifest["env"],
        "seed": ep["seed"],
        "mode": mode,
        "steps": len(commands),
        "gymnasium": gym.__version__,
        "mujoco": mujoco.__version__,
        "files": manifest["files"],
        "commands_sha256": ep["commands_sha256"],
        "elapsed_s": time.perf_counter() - start,
        "exact_sensor_and_reward_float32": True,
        "return_sum": ret,
        "terminated": term,
        "truncated": trunc,
        "demonstration_cut": not (term or trunc),
        "info": info,
    }
    if out is not None:
        write_json(out / f"gym_{mode}.json", result)
    print(
        mode,
        len(commands),
        info["outcome"],
        "cut" if result["demonstration_cut"] else "end",
        "exact",
        round(result["elapsed_s"], 2),
        "s",
        flush=True,
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "modes", nargs="*", default=MODES, help="paced, success, tip, bridge, drop"
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--out",
        type=Path,
        help="save reports to a new directory outside the archived data",
    )
    args = parser.parse_args()
    if not set(args.modes).issubset(AVAILABLE) or args.workers < 1:
        parser.error(f"choose from {AVAILABLE} and use at least one worker")
    if args.out:
        if args.out.resolve().is_relative_to(OUT.resolve()):
            parser.error("use a directory outside the reference data")
        args.out.mkdir(exist_ok=False, parents=True)
    check = partial(run, out=args.out)
    if args.workers == 1 or len(args.modes) == 1:
        for mode in args.modes:
            check(mode)
    else:
        with ProcessPoolExecutor(
            max_workers=args.workers, mp_context=mp.get_context("spawn")
        ) as pool:
            list(pool.map(check, args.modes))

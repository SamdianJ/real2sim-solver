"""Check the small training kit without loading any full simulation traces.

Run from the directory containing stone/. Use --vision to include camera
rendering and one episode of the frozen two-decision opening policy.
"""

from __future__ import annotations

import argparse
import json

import gymnasium as gym
import mujoco as mj
import numpy as np

from .config import ROOT
from .paper_gym import AVAILABLE, OUT, episode
from .paper_stages import NAMES
from .train_opening import choose


def demo(vision=False):
    for name in AVAILABLE:
        _, _, actions, ref = episode(name)
        if actions.shape[1:] != (14,) or not ref["valid"].all():
            raise ValueError(f"incorrect actions or invalid sample {name}")
        print(name, len(actions), "steps")
    for name, key in (
        ("StonePackingGusset-v0", "proprio"),
        ("StonePackingGussetAdaptive-v0", "proprio"),
        ("StonePackingGussetState-v0", None),
    ):
        with gym.make(name) as env:
            x, _ = env.reset(seed=0)
            if not env.observation_space.contains(x):
                raise ValueError(f"observation {name}")
            a = episode("paced")[2][0]
            y, _, term, trunc, info = env.step(a)
            if (
                not env.observation_space.contains(y)
                or term
                or trunc
                or not info["integrity"]
            ):
                raise ValueError(f"first step {name}")
            print(name, (x[key] if key else x).shape)
    with gym.make("StonePackingGussetStage-v0", stages=tuple(NAMES)) as env:
        for stage, mode in NAMES.items():
            _, _, u, batch = episode(mode)
            x, info = env.reset(seed=0, options={"stage": stage})
            j = info["prefix_steps"]
            if not np.array_equal(x["proprio"], batch["next_obs"][j - 1]):
                raise ValueError(f"stage observation {stage}")
            if j < len(u):
                y, r, _, _, _ = env.step(u[j])
                if (
                    not np.array_equal(y["proprio"], batch["next_obs"][j])
                    or np.float32(r) != batch["reward"][j]
                ):
                    raise ValueError(f"transition {stage}")
            else:
                _, _, te, tr, info = env.step(np.zeros(14, dtype=np.float32))
                if te or tr or not info["integrity"]:
                    raise ValueError(f"recovery {stage}")
    print("Verified stage starts", len(NAMES))
    if vision:
        with gym.make("StonePackingGusset-v0", images=True, size=128) as env:
            obs, _ = env.reset(seed=0)
            if set(obs) != {
                "proprio",
                "head",
                "left",
                "right",
            } or not env.observation_space.contains(obs):
                raise ValueError("cameras")
            print("RGB", obs["head"].shape)
        ck = json.loads((OUT / "opening" / "policy.json").read_text())
        with gym.make("StonePaperOpening-v0") as env:
            x, _ = env.reset(seed=7200)
            for _ in range(2):
                x, _, done, timeout, info = env.step(choose(x, ck))
                if done or timeout:
                    break
            if not done or timeout:
                raise ValueError("opening did not finish")
            print("Opening", info["outcome"])
    print("PASS", ROOT, "MuJoCo", mj.mj_versionString())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--vision", action="store_true", help="requires a MuJoCo rendering backend"
    )
    demo(cli.parse_args().vision)

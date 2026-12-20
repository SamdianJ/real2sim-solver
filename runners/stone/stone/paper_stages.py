"""Action-verified starts for 14D residual, recovery and curriculum training.

Only reset can select a saved simulator state. The bank contains complete
integration states and verification history, built by stepping archived
actions from the beginning. The step method has no reference controls, does
not touch the object state and returns the regular PackingEnv reward.
"""

from __future__ import annotations

import json
from hashlib import sha256

import gymnasium as gym
import mujoco

from .cameras import SensorEnv
from .config import Task
from .invariants import fingerprint
from .paper_check import OUT
from .prefix import Prefix

BANK = OUT / "starts"
STARTS = {
    "success": {
        "draw": 110,
        "transfer": 206,
        "unfold": 457,
        "square": 706,
        "stock": 990,
        "pick1": 1083,
        "slide": 1264,
        "pick2": 1525,
        "pick3": 2075,
        "pick4": 2413,
        "pick5": 2908,
        "spread": 3193,
        "pick6": 3360,
        "insert": 3575,
        "straighten": 3706,
        "withdraw": 3879,
    },
    "tip": {"skew": 1188, "before_tip": 1244, "recover_tip": 1311},
    "bridge": {"before_bridge": 2430, "recover_bridge": 2532},
    "drop": {"weak_grip": 3360, "before_drop": 3476},
}
NAMES = {name: m for m, a in STARTS.items() for name in a}


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def load_start(name):
    if name not in NAMES:
        raise ValueError(f"choose a stage in {list(NAMES)}")
    mode = NAMES[name]
    if mujoco.mj_versionString() == "4.1.0":
        from .v41 import RECORDS, metadata

        folder = RECORDS / mode / "starts"
        data = metadata(mode)
    else:
        folder = BANK / mode
        data = json.loads((folder / "manifest.json").read_text())
        src = json.loads((OUT / mode / "result.json").read_text())
        if src["trajectory_sha256"] != data["trajectory_sha256"] or data[
            "model"
        ] != fingerprint(Task.gusset()):
            raise ValueError("stale training reset")
    rec = data["starts"][name]
    p = folder / (name + ".npz")
    if rec["steps"] != STARTS[mode][name] or digest(p) != rec["sha256"]:
        raise ValueError("corrupt training reset")
    v = Prefix.load(p)
    if v.task != Task.gusset() or v.scalars["env.steps"] != rec["steps"]:
        raise ValueError("incompatible state")
    return v


class StageEnv(SensorEnv):
    """The same task and score. Optional local time limit is a truncation."""

    def __init__(self, stages=("unfold",), budget=None, images=False, **kwargs):
        self.stages = (stages,) if isinstance(stages, str) else tuple(stages)
        if not self.stages or any(k not in NAMES for k in self.stages):
            raise ValueError("unknown or empty stages")
        if budget is not None and (type(budget) is not int or budget < 1):
            raise ValueError("positive number of policy steps required")
        self.budget = budget
        self.resets = {}
        self.finished = True
        super().__init__(task=Task.gusset(), images=images, **kwargs)

    def reset(self, *, seed=None, options=None):
        # Seed the underlying Gym instance, not the trajectory or policy.
        gym.Env.reset(self.env, seed=seed)
        options = options or {}
        if options.keys() - {"stage"}:
            raise ValueError("only stage may be selected")
        if "stage" in options:
            name = options["stage"]
            if name not in self.stages:
                raise ValueError("not an allowed stage")
        else:
            name = self.stages[int(self.env.np_random.integers(len(self.stages)))]
        if name not in self.resets:
            self.resets[name] = load_start(name)
        _, info = self.resets[name].restore(self.env)
        self.finished = False
        self.elapsed = 0
        self.name = name
        return self.read(), dict(info, stage=name, prefix_steps=self.env.steps)

    def step(self, action):
        if self.finished:
            raise RuntimeError("call reset before stepping")
        obs, r, term, trunc, info = super().step(action)
        self.elapsed += 1
        if (
            self.budget is not None
            and self.elapsed >= self.budget
            and not (term or trunc)
        ):
            trunc = True
            info = dict(info, stage_budget=True)
        self.finished = term or trunc
        return obs, r, term, trunc, info

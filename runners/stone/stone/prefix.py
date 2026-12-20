"""Checkpoints of fully integrated, valid, nonterminal PackingEnv prefixes.

The state covers the solver warm start, controls, every accumulated witness
and shaping memory. Images, policies, the immutable scene and geometry lookup
tables are not duplicated. Use only for episode reset, never inside a step.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import mujoco as mj
import numpy as np

from .config import Task

STATE = mj.mjtState.mjSTATE_INTEGRATION
ENV_FIELDS = (
    "steps",
    "streak",
    "done",
    "success",
    "spilled",
    "seated",
    "outcome",
    "net_progress",
    "initial_qpos",
    "time0",
    "local",
    "aligned",
    "margins",
    "clearance",
    "inside",
    "supported",
    "calm",
    "packed",
    "npacked",
    "angles",
    "open",
    "flat",
    "hands_off",
    "tilt",
    "compact",
    "potential",
    "valid_last_step",
)
# Rebuilt at construction by the model-specific ContactAudit.
STATIC = {
    "model",
    "data",
    "t",
    "a",
    "link_index",
    "pad_geoms",
    "panel",
    "n",
    "_bins",
    "tray_body",
    "reserve_body",
    "reserve_ids",
    "reserve_hinges",
    "support_mask",
    "tray_weight",
    "box_ids",
    "wq",
    "face_q",
    "lower_q",
    "tray_y",
    "sync",
    "connections",
    "shoulders",
    "palms",
}


def vectors(env):
    yield "env", env, ENV_FIELDS
    yield "audit", env.audit, sorted(set(vars(env.audit)) - STATIC)
    yield "drive", env.drive, ("target",)


def keyspace(env):
    return {
        f"{scope}.{key}": (obj, key)
        for scope, obj, keys in vectors(env)
        for key in keys
    }


def integration(env):
    state = np.empty(mj.mj_stateSize(env.model, STATE))
    mj.mj_getState(env.model, env.data, state, STATE)
    return state


@dataclass
class Prefix:
    task: Task
    state: np.ndarray
    arrays: dict
    scalars: dict

    @classmethod
    def capture(cls, env):
        if (
            not hasattr(env, "time0")
            or env.done
            or not env.audit.integrity
            or env.audit.bad
            or env.data.warning.number.any()
            or env.audit.samples != env.steps * env.task.substeps
        ):
            raise ValueError(
                "prefix requires a live, integrated, valid episode at a control boundary"
            )
        arrays = {}
        scalars = {}
        for name, (obj, key) in keyspace(env).items():
            value = getattr(obj, key)
            if isinstance(value, np.ndarray):
                arrays[name] = value.copy()
            elif isinstance(value, np.generic):
                scalars[name] = value.item()
            elif isinstance(value, list):
                scalars[name] = list(value)
            elif value is None or isinstance(value, (str, float, int, bool)):
                scalars[name] = value
            else:
                raise TypeError(f"unsupported state field {name}")
        return cls(env.task, integration(env), arrays, scalars)

    def restore(self, env):
        if env.task != self.task or self.state.shape != (
            mj.mj_stateSize(env.model, STATE),
        ):
            raise ValueError("prefix belongs to a different physical model")
        mapping = keyspace(env)
        if (
            self.arrays.keys() | self.scalars.keys() != mapping.keys()
            or self.arrays.keys() & self.scalars.keys()
        ):
            raise ValueError("prefix fields do not match this environment")
        d = env.data
        mj.mj_resetData(env.model, d)
        mj.mj_setState(env.model, d, self.state, STATE)
        mj.mj_forward(env.model, d)
        if not np.array_equal(integration(env), self.state):
            raise ValueError("forward pass changed integration state")
        for name, (obj, key) in mapping.items():
            value = (
                self.arrays[name].copy() if name in self.arrays else self.scalars[name]
            )
            setattr(obj, key, list(value) if isinstance(value, list) else value)
        if (
            env.audit.samples != env.steps * env.task.substeps
            or env.done
            or not env.audit.integrity
            or abs(d.time - env.time0 - env.steps * env.task.control_dt) > 1e-6
            or d.qfrc_applied.any()
            or d.xfrc_applied.any()
            or d.warning.number.any()
        ):
            raise ValueError("invalid prefix witness")
        return env._obs(), env._info()

    def save(self, path):
        meta = {
            "version": mj.__version__,
            "task": self.task.to_dict(),
            "scalars": self.scalars,
        }
        np.savez_compressed(
            Path(path),
            meta=json.dumps(meta, sort_keys=True, allow_nan=False),
            state=self.state,
            **self.arrays,
        )

    @classmethod
    def load(cls, path):
        with np.load(Path(path), allow_pickle=False) as f:
            meta = json.loads(str(f["meta"]))
            if meta["version"] != mj.__version__:
                raise ValueError("rebuild prefixes with the current MuJoCo version")
            return cls(
                Task(**meta["task"]),
                f["state"],
                {k: f[k] for k in f.files if k not in ("state", "meta")},
                meta["scalars"],
            )

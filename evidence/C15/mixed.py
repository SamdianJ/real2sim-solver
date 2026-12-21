"""C15-R1 independent environments. Requires the same runtime as replay.py."""
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path

import gymnasium as gym
import mujoco
import numpy as np


def main():
    inputs = np.loadtxt(Path(__file__).with_name("actions.csv"), skiprows=1,
                        delimiter=",", dtype=np.float32)
    with ExitStack() as stack:
        envs = [stack.enter_context(gym.make("flexwipe41:TactileWipeFlex-v0",
                embodiment="dexumi", obs_mode="proprio", randomize=False, friction_scale=mu))
                for mu in (0.04, 1, 1)]
        low, base, check = envs
        for env in envs:
            env.reset(seed=0)
        data = low.unwrapped.data
        qpos = hashlib.sha256(data.qpos.tobytes())
        previous = None
        for step, action in enumerate(inputs, 1):
            obs, reward, end, trunc, info = low.step(action)
            qpos.update(data.qpos.tobytes())
            base.step(action)
            if end or trunc:
                break
            previous = float(info["metrics"]["peak_grip_N"])
        saved = {key: val.copy() for key, val in obs.items()}
        other = base.unwrapped.data
        state = other.qpos.copy()
        t = other.time
        blocked = invalid = False
        try:
            low.step(inputs[step])
        except gym.error.ResetNeeded:
            blocked = True
        low.reset(seed=0)
        try:
            low.step(np.full(12, np.nan))
        except ValueError:
            invalid = data.time == 0
        unchanged = np.array_equal(state, other.qpos) and t == other.time
        base.step(inputs[step])
        for action in inputs[:step + 1]:
            check.step(action)
        print(json.dumps(dict(
            mujoco=mujoco.mj_versionString(), step=step, first_stop=info["reason"],
            prior_peak_N=previous, terminal_peak_N=float(info["metrics"]["peak_grip_N"]),
            terminated=end, truncated=trunc, reward=reward, qpos_f64_sha256=qpos.hexdigest(),
            terminal_retained=all(np.array_equal(saved[key], obs[key]) for key in obs),
            stopped_step_rejected=blocked, invalid_rejected_at_reset=invalid,
            other_unchanged=unchanged, other_advanced_to_s=other.time,
            other_matches_control=np.array_equal(other.qpos, check.unwrapped.data.qpos),
        ), indent=2))


if __name__ == "__main__":
    main()

"""Optional C15-R1 controls. Requires the separate C15 TactileWipeFlex-v0 runtime."""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import gymnasium as gym
import mujoco
import numpy as np

BASE = Path(__file__).parent
CONDITIONS = {
    "replay": {}, "no-contact": {"hand_contact": False},
    "slippery": {"friction_scale": 0.04},
    "soft": {"foam": {"young": 90000}}, "firm": {"foam": {"young": 150000}},
    "refine": {"refine": 2}, "idle": {},
}


def run(name):
    args = CONDITIONS[name]
    inputs = np.loadtxt(BASE / "actions.csv", skiprows=1, dtype=np.float32, delimiter=",")
    assert inputs.shape == (899, 12)
    if name == "idle":
        inputs = np.repeat(inputs[:1], 955, axis=0)
        inputs[:, :6] = 0
    with gym.make("flexwipe41:TactileWipeFlex-v0", embodiment="dexumi",
                  randomize=False, obs_mode="proprio", **args) as env:
        e = env.unwrapped
        obs, _ = env.reset(seed=0)
        m, d = e.model, e.data
        guards = {}
        if name == "replay":
            for key, bad in [("length", np.zeros(11)), ("nan", np.full(12, np.nan)),
                             ("outside", np.full(12, 1.5))]:
                try:
                    env.step(bad)
                except ValueError:
                    guards[key] = bool(d.time == 0)
                else:
                    guards[key] = False
            d.time = 0.1
            try:
                env.step(inputs[0])
            except FloatingPointError:
                guards["clock"] = True
            else:
                guards["clock"] = False
            obs, _ = env.reset(seed=0)
        rows, rewards, snapshots = [], [], []
        qpos = hashlib.sha256()
        contained = env.observation_space.contains(obs)
        passive = True
        qpos.update(d.qpos.tobytes())
        for k, a in enumerate(inputs, 1):
            obs, reward, end, timeout, info = env.step(a)
            qpos.update(d.qpos.tobytes())
            contained &= env.observation_space.contains(obs)
            passive &= not (d.qfrc_applied.any() or d.xfrc_applied.any() or
                            d.qfrc_actuator[e.vidx:].any())
            rows.append(info["metrics"].copy())
            rewards.append(reward)
            if k in (151, 176, 215, 842, 894, 895, 896, 897, 898, 899) or end or timeout:
                snapshots.append({"k": k, **{key: float(rows[-1][key]) for key in (
                    "held", "tray_z_N", "height_m", "gap_m", "panel_N", "upper", "lower",
                    "travel_m", "loaded_s", "peak_grip_N", "unintended_N", "slip_m")}})
            if end or timeout:
                try:
                    env.step(a)
                except gym.error.ResetNeeded:
                    guards["reset_needed"] = True
                else:
                    guards["reset_needed"] = False
                break
        return dict(condition=name, changes=args, guards=guards, passive=passive,
                    observation_space_ok=bool(contained), ticks=e.sim_ticks,
                    warnings=int(d.warning.number.sum()), steps=k, events=e.judge.events,
                    reason=info["reason"] if end or timeout else "action_prefix_ended",
                    terminated=end, truncated=timeout, return_sum=sum(rewards),
                    last_reward=rewards[-1], qpos_f64_sha256=qpos.hexdigest(),
                    min_width_first_176_m=min(float(x["width_m"]) for x in rows[:176]),
                    min_J=min(float(x["min_jacobian"]) for x in rows),
                    maxima={key: max(float(x[key]) for x in rows) for key in (
                        "coverage", "penetration_m", "unintended_N", "panel_peak_N",
                        "peak_grip_N", "slip_m", "overflow")},
                    snapshots=snapshots)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    opts = parser.parse_args()
    assert mujoco.mj_versionString() == "4.1.0"
    results = {"mujoco": mujoco.mj_versionString(), "gymnasium": gym.__version__,
               "numpy": np.__version__, "runs": []}
    with ProcessPoolExecutor(max_workers=opts.workers) as pool:
        for row in pool.map(run, CONDITIONS):
            results["runs"].append(row)
            print(row["condition"], row["reason"], row["steps"], flush=True)
    with opts.output.open("x", encoding="utf8") as out:
        json.dump(results, out, indent=2, allow_nan=False)
        out.write("\n")

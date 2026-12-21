"""Optional action replay using the original mujoco41.aligned installation (see README)."""

import csv
import hashlib
import json
from pathlib import Path

import gymnasium as gym
import numpy as np
from mujoco41.aligned import audit

HERE = Path(__file__).resolve().parent


def reject(env, action, error):
    try:
        env.step(action)
    except error:
        return error.__name__
    raise AssertionError(f"expected {error.__name__}")


def mixed_resets(tapes):
    """Interleave two independent Gym environments. Never use the injected fault for training."""
    a, b = [gym.make("CableInsert-v1", embodiment="yam", obs_mode="proprio") for _ in range(2)]
    try:
        a.reset(seed=730100)
        b.reset(seed=730101)
        cmd = tapes["yam_730101_cem"][0]
        tests = {
            "shape": reject(b, cmd[:-1], ValueError),
            "nonfinite": reject(b, cmd * np.nan, ValueError),
            "bounds": reject(b, cmd + 3, ValueError),
        }
        assert b.unwrapped.sim_ticks == 0
        b.step(cmd)
        state = b.unwrapped.data.qpos.copy()
        for action in tapes["yam_730100_open"]:
            last, _, term, trunc, info = a.step(action)
        assert term and not trunc and info["reason"] == "penetration"
        tests["after_terminal"] = reject(a, cmd, gym.error.ResetNeeded)
        frozen = {key: val.copy() for key, val in last.items()}
        a.reset(seed=730102)
        assert all(np.array_equal(last[k], frozen[k]) for k in frozen)
        assert np.array_equal(state, b.unwrapped.data.qpos)
        assert b.unwrapped.sim_ticks == 40 and a.unwrapped.sim_ticks == 0
        # Make the simulation clock inconsistent in just the first world.
        a.unwrapped.data.time += 1
        tests["clock"] = reject(a, cmd, FloatingPointError)
        a.reset(seed=730100)
        assert np.array_equal(state, b.unwrapped.data.qpos)
        assert b.step(tapes["yam_730101_cem"][1])[-1]["frame"] == 2
        return dict(rejected=tests, terminal_preserved=True, neighbor_steps=2)
    finally:
        a.close()
        b.close()


def replay(row, tape, env):
    obs, _ = env.reset(seed=int(row["seed"]))
    assert env.observation_space.contains(obs)
    assert audit.action_sha(tape) == row["action_sha256"]
    assert len(tape) == int(row["steps"])
    assert all(env.params[k] == [float(row[k + "_" + axis]) for axis in "xyz"]
               for k in ("start_m", "shift_m"))
    assert env.params["friction_multiplier"] == float(row["friction_multiplier"])
    stats = audit.Stats(env)
    first = None
    for k, action in enumerate(tape, start=1):
        assert env.action_space.contains(action)
        obs, reward, term, trunc, info = env.step(action)
        assert env.observation_space.contains(obs)
        assert env.sim_ticks == k * 40 * env.refine
        assert info["source_frame"] == 260 + k
        assert reward == info["metrics"]["reward"]
        audit.assert_passive(env)
        stats.update(env, info)
        if info["is_success"] and first is None:
            first = k
        if k < len(tape) and (term or trunc):
            # Match evaluate.trial's extra 15 fixed-duration holds after success only.
            assert row["condition"].startswith("dt_") and info["is_success"]
            env.done = False
    assert info["reason"] == row["reason"]
    assert (str(first) if first else "") == row["first_success_step"]
    assert term != trunc and trunc == (row["reason"] == "timeout")
    physical = stats.result(env)
    for key, val in {**physical, **info["metrics"]}.items():
        if row.get(key):
            assert float(row[key]) == val, (row["action_key"], key, row[key], val)
    for event in ("enter", "seat_held", "hand_free", "withdrawn"):
        assert str(physical["events_source_frame"].get(event, "")) == row[event]
    return [row["action_key"], k, info["reason"]]


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    meta = json.loads((HERE / "inputs.json").read_text())
    assert audit.versions() == meta["versions"]
    actual = audit.fingerprint("insert")
    assert all(actual[k] == v for k, v in meta["runner_sha256"].items())
    assert audit.hashfile(Path(audit.__file__)) == meta["archive_sha256"]["runners/mujoco41/aligned/audit.py"]
    assert hashlib.sha256((HERE / "actions.npz").read_bytes()).hexdigest() == meta["local_actions_sha256"]
    with (HERE / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    out = []
    with np.load(HERE / "actions.npz") as tapes:
        assert set(tapes.files) == {r["action_key"] for r in rows}
        probes = mixed_resets(tapes)
        for refine, friction in [(1, 1.0), (1, 0.01), (2, 1.0)]:
            env = gym.make("CableInsert-v1", embodiment="yam", obs_mode="proprio",
                           refine=refine, friction_scale=friction).unwrapped
            try:
                env.reset(seed=730100)
                spec = dict(meta["model"], dt_s=1 / (1200 * refine))
                assert audit.assembly_info(env) == spec
                for r in rows:
                    if int(r["refine"]) == refine and (r["condition"] == "low_friction") == (friction == 0.01):
                        out.append(replay(r, tapes[r["action_key"]], env))
            finally:
                env.close()
    assert len(out) == len(rows) == 94
    print(json.dumps(dict(mixed=probes, steps=sum(t[1] for t in out), exact=out), indent=2))


if __name__ == "__main__":
    main()

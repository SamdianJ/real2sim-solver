"""Regenerate Stone 4.1 reference transitions and curriculum starts from actions.

The immutable 3.17 episode supplies only normalized commands and annotations.
Never read previous engine state, rewards or contacts into the simulator.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
from pathlib import Path

import mujoco as mj
import numpy as np

from .cameras import proprio_joints
from .config import ROOT, Task
from .invariants import fingerprint
from .paper_gym import AVAILABLE, OUT, archive_episode
from .paper_stages import STARTS
from .prefix import Prefix
from .rollout import Controls, run, write_json

VERSION = "4.1.0"
RECORDS = ROOT / "reports" / "gusset41"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def controls(mode, hold_steps):
    """Append a bounded hold to the drop only. Zero action holds the servo target."""
    _, ep, u, _ = archive_episode(mode)
    base = json.loads((OUT / mode / "result.json").read_text())
    if base["trajectory_sha256"] != ep.get("source_sha256", ep.get("source")):
        raise ValueError("inconsistent annotation source")
    path = OUT / mode / "labels.npz"
    if path.is_file():
        with np.load(path, allow_pickle=False) as f:
            phase, index = f["phase"], f["index"]
    else:
        with np.load(OUT / mode / "trajectory.npz", allow_pickle=False) as f:
            phase, index = f["phase"][1:], f["index"][1:]
    if hold_steps:
        if mode != "drop" or not 0 < hold_steps <= 16:
            raise ValueError("unexpected control extension")
        u = np.pad(u, ((0, hold_steps), (0, 0)))
        phase = np.concatenate([phase, np.repeat("dwell", hold_steps)])
        index = np.pad(index, (0, hold_steps), mode="edge")
    return Controls(u, phase, index, tuple(base["draw_command_m_s"])), base


def generate(mode, out, verify=False):
    if mj.__version__ != VERSION or mj.mj_versionString() != VERSION:
        raise RuntimeError("use the 4.1.0 interpreter and runtime")
    task = Task.gusset()
    dest = out / mode
    bank = dest / "starts"
    bank.mkdir(parents=True, exist_ok=False)
    stages = {j: name for name, j in STARTS.get(mode, {}).items()}
    starts, term, trunc = {}, [], []

    def capture(env, terminated, truncated):
        term.append(terminated)
        trunc.append(truncated)
        if env.steps in stages:
            name = stages[env.steps]
            path = bank / f"{name}.npz"
            Prefix.capture(env).save(path)
            starts[name] = {"steps": env.steps, "sha256": digest(path)}

    ctrl, base = controls(mode, 16 if mode == "drop" else 0)
    result = run(
        task,
        scenario=base["scenario"],
        seed=base["seed"],
        controls=ctrl,
        out=out / "_traces" / mode,
        on_transition=capture,
    )
    steps = result["steps"]
    if (
        set(starts) != set(stages.values())
        or result["outcome"] != base["outcome"]
        or not result["info"]["integrity"]
        or result["audit"]["external_force_detected"]
        or steps < base["steps"]
    ):
        raise ValueError(f"inspect the new trajectory for {mode}")
    with np.load(out / "_traces" / mode / "trajectory.npz", allow_pickle=False) as tr:
        m = mj.MjModel.from_xml_path(str(ROOT / "scenes/gusset/full.xml"))
        ids = [m.joint(k).id for k in proprio_joints(task)]
        x = np.column_stack(
            [
                tr["qpos"][:, m.jnt_qposadr[ids]],
                tr["qvel"][:, m.jnt_dofadr[ids]],
                tr["ctrl"],
                tr["ft_local"],
            ]
        ).astype(np.float32)
        np.savez_compressed(
            dest / "sensors.npz",
            proprio=x,
            reward=tr["reward"][1:].astype(np.float32),
            terminated=np.array(term, bool),
            truncated=np.array(trunc, bool),
            packed_after=tr["packed"][1:].astype(np.int16),
            valid=tr["integrity"][1:],
        )
    manifest = dict(
        env="StonePackingGusset-v0",
        mujoco=VERSION,
        name=mode,
        steps=steps,
        seed=base["seed"],
        scenario=base["scenario"],
        original_steps=base["steps"],
        added_holds=steps - base["steps"],
        model=fingerprint(task),
        commands_sha256=sha256(ctrl.action[:steps].tobytes()).hexdigest(),
        trajectory_sha256=result["trajectory_sha256"],
        source_sha256=base["trajectory_sha256"],
        starts=starts,
        files={"sensors.npz": digest(dest / "sensors.npz")},
        **{
            k: result[k]
            for k in (
                "info",
                "outcome",
                "mechanism_events",
                "initial_qpos_sha256",
                "sim_s",
                "audit",
            )
        },
    )
    write_json(dest / "manifest.json", manifest)
    if verify:
        from .balance import verify as verify_xml
        from .paper_gym import run as gym_replay

        # Reopen the files just written, including the sensor checksum.
        checks = gym_replay(mode, source=partial(read_episode, root=out))
        write_json(dest / "gym.json", checks)
        closure = verify_xml(out / "_traces" / mode)
        if not (closure["passed"] and closure["exact_states"]):
            raise ValueError(f"independent XML check failed for {mode}")
        write_json(dest / "balance.json", closure)
    print(mode, steps, manifest["outcome"], "prefixes", len(starts), flush=True)


def metadata(mode, root=RECORDS):
    if mode not in AVAILABLE:
        raise ValueError(mode)
    doc = json.loads((root / mode / "manifest.json").read_text())
    if (
        doc["name"] != mode
        or doc["mujoco"] != mj.mj_versionString()
        or doc["model"] != fingerprint(Task.gusset())
    ):
        raise ValueError("wrong engine or scene for this episode")
    return doc


def read_episode(mode, root=RECORDS):
    doc = metadata(mode, root)
    u, base = controls(mode, doc["added_holds"])
    n = doc["steps"]
    if (
        len(u.action) != n
        or doc["source_sha256"] != base["trajectory_sha256"]
        or sha256(u.action.tobytes()).hexdigest() != doc["commands_sha256"]
    ):
        raise ValueError("command stream differs")
    path = root / mode / "sensors.npz"
    if digest(path) != doc["files"][path.name]:
        raise ValueError("4.1 sensors differ")
    with np.load(path, allow_pickle=False) as f:
        ref = dict(f)
    x = ref.pop("proprio")
    end = np.arange(n) == n - 1
    ref.update(
        obs=x[:-1],
        next_obs=x[1:],
        action=u.action,
        episode_end=end,
        demonstration_cut=end & ~ref["terminated"] & ~ref["truncated"],
        success=end & doc["info"]["is_success"],
        episode_id=np.full(
            n,
            ("success", "tip", "bridge", "drop").index(
                "success" if mode == "paced" else mode
            ),
            np.int16,
        ),
        positive_demo=np.full(n, doc["info"]["is_success"], bool),
        time_s=np.arange(n) * Task.gusset().control_dt,
    )
    ep = dict(doc, begin=0, end_exclusive=n, gym_outcome=doc["info"]["outcome"])
    return doc, ep, u.action, ref


def check_starts():
    """Validate reset history and up to three live steps per 4.1 stage."""
    from .paper_stages import NAMES, StageEnv

    checks = []
    with StageEnv(stages=tuple(NAMES)) as env:
        for mode, names in STARTS.items():
            _, _, u, ref = read_episode(mode)
            for name, j in names.items():
                obs, info = env.reset(seed=543, options={"stage": name})
                if info["prefix_steps"] != j or not env.observation_space.contains(obs):
                    raise ValueError(f"invalid 4.1 stage reset {name}")
                np.testing.assert_array_equal(obs["proprio"], ref["next_obs"][j - 1])
                n = min(3, len(u) - j)
                for k in range(j, j + n):
                    x, r, te, tr, meta = env.step(u[k])
                    np.testing.assert_array_equal(x["proprio"], ref["next_obs"][k])
                    if (np.float32(r), te, tr, meta["integrity"]) != (
                        ref["reward"][k],
                        ref["terminated"][k],
                        ref["truncated"][k],
                        ref["valid"][k],
                    ):
                        raise ValueError(f"4.1 stage transition {name} step {k}")
                if n == 0:
                    _, _, te, tr, meta = env.step(np.zeros(14, np.float32))
                    if te or tr or not meta["integrity"]:
                        raise ValueError(f"4.1 recovery step {name}")
                checks.append(
                    {
                        "mode": mode,
                        "stage": name,
                        "step": j,
                        "exact_steps": n,
                        "recovery_step": n == 0,
                    }
                )
    return {"mujoco": mj.mj_versionString(), "starts": checks}


def check_records():
    """Inspect the live versioned bundle and integrate at its stage boundaries."""
    from .train_opening import choose, read_rows, report

    def read(path):
        return json.loads(path.read_text())

    xml = digest(ROOT / "scenes" / "gusset" / "full.xml")
    total = 0
    for mode in AVAILABLE:
        doc, _, u, rows = read_episode(mode)
        folder = RECORDS / mode
        gym = read(folder / "gym.json")
        balance = read(folder / "balance.json")
        positive = mode in ("success", "paced")
        cut = mode in ("tip", "bridge")
        if not (
            gym["mujoco"] == balance["mujoco"] == VERSION
            and gym["steps"] == balance["samples"] == doc["steps"] == len(u)
            and gym["info"] == doc["info"]
            and gym["info"]["is_success"] == positive
            and doc["added_holds"] == int(mode == "drop")
            and gym["commands_sha256"] == doc["commands_sha256"]
            and gym["files"] == doc["files"]
            and gym["exact_sensor_and_reward_float32"]
            and gym["demonstration_cut"] == cut
            and balance["trajectory_sha256"] == doc["trajectory_sha256"]
            and balance["xml_sha256"] == xml
            and balance["passed"]
            and balance["exact_states"]
            and doc["audit"]["samples"] == len(u) * Task.gusset().substeps
            and not doc["audit"]["external_force_detected"]
            and rows["valid"].all()
            and rows["terminated"].sum() == int(not cut)
            and bool(rows["terminated"][-1]) != cut
            and not rows["truncated"].any()
            and np.isfinite(rows["next_obs"]).all()
            and np.isfinite(rows["reward"]).all()
        ):
            raise ValueError(f"inconsistent 4.1 records for {mode}")
        total += len(u)
    starts = check_starts()
    if starts != read(RECORDS / "verified.json"):
        raise ValueError("4.1 stage replay changed")
    ckpt = read(OUT / "opening" / "policy.json")
    evaluated = read_rows(RECORDS / "opening" / "eval.jsonl")
    expected = {
        (seed, k) for seed in range(7200, 7264) for k in ("policy", "blind", "random")
    }
    if (
        len(evaluated) != len(expected)
        or {(r["seed"], r["policy"]) for r in evaluated} != expected
        or report(evaluated, ckpt) != read(RECORDS / "opening" / "metrics.json")
    ):
        raise ValueError("inconsistent 4.1 opening evaluation")
    for r in evaluated:
        if r["policy"] == "policy" and any(
            choose(x, ckpt) != action for x, action, *_ in r["trace"]
        ):
            raise ValueError("opening policy changed")
    return {
        "transitions": total,
        "starts": len(starts["starts"]),
        "opening_trials": len(evaluated),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path, help="new scratch directory")
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument(
        "--verify",
        action="store_true",
        help="also replay every Gym step and independently check momentum from XML",
    )
    cli.add_argument("modes", nargs="*", default=AVAILABLE)
    args = cli.parse_args()
    if (
        not set(args.modes).issubset(AVAILABLE)
        or len(args.modes) != len(set(args.modes))
        or args.workers < 1
        or args.out.resolve().is_relative_to(ROOT.resolve())
    ):
        cli.error("choose unique modes and a new directory outside the package")
    args.out.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(partial(generate, out=args.out, verify=args.verify), args.modes))


if __name__ == "__main__":
    main()

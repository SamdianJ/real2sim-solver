"""Replay tray transfer with extra contact diagnostics, outside any timing gate.

Capture the pre-contact generalized coordinates on a live frame fault. The
tape's positions describe the contact instant and its qpos follows integration,
so substep zero needs an extra copy of the previous state. Never feed a sampled
state back to the simulator. Report all resets, even if later commands succeed.
"""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

import mujoco as mj
import numpy as np
import warp as wp

from ..config import ROOT
from ..paper_stages import STARTS
from ..v41 import read_episode
from .bridge import versions
from .stats import write
from .tape import NB, I, R, T, X
from .tensor import TensorEnv


def record_fault(tape, prior, w, step, repeat, model, destination):
    stats = tape.stats[w].numpy()
    state = tape.state[w].numpy()
    contacts = tape.contacts[w].numpy()
    out = []
    for tick, sample in enumerate(stats):
        raw = contacts[tick, : sample[4]]
        singular = raw[~raw[:, 7:10].any(axis=1)]
        for g, h in sorted(set(map(tuple, singular[:, :2].astype(int)))):
            key = f"r{repeat}-w{w}-s{step}-t{tick}-g{g}-{h}"
            q = state[tick - 1, :T] if tick else prior[w].numpy()
            ids = (raw[:, 0] == g) & (raw[:, 1] == h)
            np.savez_compressed(
                destination / (key + ".npz"),
                qpos=q,
                body_pos=state[tick, X:R].reshape(NB, 3),
                body_quat=state[tick, R:I].reshape(NB, 4),
                contacts=raw[ids],
            )
            row = {
                "key": key,
                "world": w,
                "repeat": repeat,
                "action_index": step,
                "tick": tick,
                "boundary": tick == 80,
                "time_s": (step * 80 + min(80, tick + 1)) * 0.0005,
                "geoms": [int(g), int(h)],
                "names": [model.geom(int(i)).name for i in (g, h)],
                "depth_m": raw[ids, 2].tolist(),
                "normal_N": raw[ids, 4].tolist(),
            }
            print("singular", row, flush=True)
            out.append(row)
    return out


def probe(root, *, preset, worlds, repeats, stage, stop, device):
    model = mj.MjModel.from_xml_path(str(ROOT / "scenes/gusset/full.xml"))
    start = STARTS["success"][stage] if stage else 0
    if not 0 <= start < stop <= 990 or min(repeats, worlds) <= 0:
        raise ValueError("expected positive counts and a shared tray prefix")
    demo = read_episode("success")[2][start:stop]
    np.testing.assert_array_equal(demo, read_episode("paced")[2][start:stop])
    root.mkdir(parents=True, exist_ok=False)
    batches = []
    with (
        TensorEnv(worlds, stage=stage, settings=preset, device=device) as env,
        wp.ScopedDevice(device),
    ):
        physics = env.engine
        commands = wp.array(np.repeat(demo[:, None], worlds, axis=1))
        prior = wp.empty_like(physics.d.qpos)
        for r in range(repeats):
            env.reset()
            if physics.frames is not None:
                physics.frames.counts.zero_()
                physics.frames.hull_counts.zero_()
            rows, ends = [], []
            packed = np.zeros(worlds, np.int32)
            seen = set()
            bits = Counter()
            for j in range(len(demo)):
                wp.copy(prior, physics.d.qpos)
                _, _, terminated, truncated, info = env.step(commands[j])
                errors = info["errors"].numpy()
                done = terminated.numpy() | truncated.numpy()
                for w in map(int, np.flatnonzero(done | (errors != 0))):
                    flags = int(errors[w])
                    bits[str(flags)] += 1
                    if w in seen:
                        continue
                    seen.add(w)
                    ends.append([w, start + j + 1, flags])
                    if flags & (1 << 22):
                        rows += record_fault(
                            physics.tape, prior, w, start + j, r, model, root
                        )
                packed = info["packed"].numpy()
            repairs = physics.frames.counts.numpy().tolist() if physics.frames else []
            hulls = (
                physics.frames.hull_counts.numpy().tolist() if physics.frames else []
            )
            batches.append(
                {
                    "repeat": r,
                    "first_ends": ends,
                    "all_end_flags": dict(bits),
                    "singular": rows,
                    "frame_completions": repairs,
                    "hull_completions": hulls,
                    "final_packed": packed.tolist(),
                }
            )
            print(
                preset,
                r,
                "intact",
                worlds - len(seen),
                "/",
                worlds,
                "singular pairs",
                len(rows),
                "repairs",
                sum(repairs),
                flush=True,
            )
            write(
                root / "summary.json",
                {
                    "preset": preset,
                    "stage": stage,
                    "worlds": worlds,
                    "versions": versions(),
                    "start": start,
                    "stop": stop,
                    "actions_sha256": sha256(demo.tobytes()).hexdigest(),
                    "initial_sha256": env.initial_sha256[0],
                    "batches": batches,
                },
            )
    return not any(b["first_ends"] for b in batches)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preset", default="batch64")
    p.add_argument("--worlds", type=int, default=64)
    p.add_argument("--repeats", type=int, default=4)
    p.add_argument(
        "--stage", choices=("folded", "draw", "transfer"), default="transfer"
    )
    p.add_argument("--stop", type=int, default=370)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--out", type=Path, required=True)
    opts = vars(p.parse_args())
    if opts["stage"] == "folded":
        opts["stage"] = None
    wp.config.log_level = wp.LOG_WARNING
    raise SystemExit(0 if probe(opts.pop("out"), **opts) else 1)

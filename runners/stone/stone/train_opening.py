"""Finite-horizon fitted Q iteration for StonePaperOpening-v0.

Training episodes cover the 4x4 decision pairs on training resets only.
The policy consumes camera measurements and wrist readings, never the
outcome, episode seed, hinge angles, collision forces or material parameters.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
from pathlib import Path

import numpy as np

from .config import ROOT
from .fold_control import PaperTeacher
from .opening_rl import CHANNELS, DEPTH_MM, STOPS, OpeningEnv, observation
from .rollout import write_json

OUT = ROOT / "reports" / "gusset" / "opening"
TRAIN_START = 1200
TEST_START = 7200


def run_episode(job):
    seed, control, ckpt, *override = job
    label = control if isinstance(control, str) else "constant"
    e = OpeningEnv(task=override[0] if override else None)
    try:
        x, _ = e.reset(seed=int(seed))
        steps = []
        for step in range(2):
            if label == "policy":
                a = choose(x, ckpt)
            elif label == "random":
                a = int(np.random.default_rng(seed * 3 + step).integers(4))
            elif label == "blind":
                a = int(ckpt["blind"][step])
            else:
                a = int(control[step])
            nx, r, term, trunc, info = e.step(a)
            steps.append(
                [x.tolist(), a, float(r), nx.tolist(), bool(term), bool(trunc)]
            )
            x = nx
            if term or trunc:
                break
        assert term and not trunc
        return dict(
            seed=int(seed),
            policy=label,
            actions=[s[1] for s in steps],
            total=sum(s[2] for s in steps),
            trace=steps,
            **info,
        )
    finally:
        e.close()


def sample(jobs, path, workers):
    path.parent.mkdir(exist_ok=True, parents=True)
    os.environ.setdefault("LP_NUM_THREADS", "1")
    rows = []
    with mp.get_context("spawn").Pool(workers) as pool, path.open("w") as f:
        for row in pool.imap(run_episode, jobs, chunksize=1):
            f.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
            rows.append(row)
            if len(rows) % 32 == 0 or len(rows) == len(jobs):
                f.flush()
                print(
                    path.name,
                    len(rows),
                    len(jobs),
                    "success",
                    sum(r["is_success"] for r in rows),
                    "valid",
                    sum(r["integrity"] for r in rows),
                    flush=True,
                )
    return rows


def collect(out=OUT, workers=8, count=64):
    # All second choices are represented even when the first one ends an
    # episode. Those repeated terminal transitions do not bootstrap.
    pairs = [(i, j) for i in range(4) for j in range(4)]
    jobs = [
        (seed, pair, None)
        for seed in range(TRAIN_START, TRAIN_START + count)
        for pair in pairs
    ]
    return sample(jobs, out / "train.jsonl", workers)


def read_rows(path):
    return [json.loads(s) for s in path.read_text().splitlines() if s]


def features(obs, mode):
    obs = np.asarray(obs, dtype=float)
    # Use the wrist image and its mirror equally. Average over two sensors to
    # reduce sensitivity to a fraction of a pixel in the seated hand pose.
    blue = (obs[..., 2:12] + obs[..., 12:22]) / 2
    if mode == "area":
        return blue[..., [2, 3, 4, 6]]
    if mode == "edges":
        return blue[..., [0, 1, 4, 6, 7]]
    if mode == "both":
        return blue
    if mode == "touch":
        return np.concatenate((obs[..., 1:2], blue, obs[..., 22:]), axis=-1)
    raise ValueError(mode)


def model(x, y, kind, k):
    x = features(x, kind)
    scale = np.maximum(np.std(x, axis=0), 0.12)
    return {
        "kind": kind,
        "k": int(k),
        "scale": scale.tolist(),
        "x": x.tolist(),
        "q": np.asarray(y).tolist(),
    }


def predict(m, obs):
    delta = (features(obs, m["kind"]) - np.asarray(m["x"])) / np.asarray(m["scale"])
    d2 = np.sum(delta**2, axis=-1)
    ids = np.argsort(d2, kind="stable")[: m["k"]]
    return np.mean(np.asarray(m["q"])[ids], axis=0)


def choose(obs, ckpt):
    if np.shape(obs) != (len(CHANNELS),) or not np.all(np.isfinite(obs)):
        raise ValueError("invalid wrist observation")
    n = int(obs[0])
    if n not in (0, 1):
        raise ValueError("decision after termination")
    return int(np.argmax(predict(ckpt["q"][n], obs)))


def fit(rows):
    # One training reset is reused for all actions. Back up the *measured*
    # second-stage values at each visited successor. No simulator target or
    # demonstration action is used. This is batch RL on a two-step horizon.
    seeds = sorted({int(r["seed"]) for r in rows})
    if len(rows) != 16 * len(seeds) or len(seeds) < 4 or max(seeds) >= TEST_START:
        raise ValueError(
            "need complete, disjoint training resets with all action pairs"
        )
    q0 = []
    q1 = []
    x0 = []
    x1 = []
    returns = []
    for i, seed in enumerate(seeds):
        group = rows[16 * i : 16 * (i + 1)]
        for j, r in enumerate(group):
            if r["seed"] != seed or r["actions"] != [j // 4, j % 4][: len(r["trace"])]:
                raise ValueError("unexpected order or missing transitions")
            if not np.array_equal(r["trace"][0][0], group[0]["trace"][0][0]):
                raise ValueError("training resets are not paired")
        x0.append(group[0]["trace"][0][0])
        q = []
        for a in range(4):
            block = group[a * 4 : a * 4 + 4]
            first = block[0]["trace"][0]
            if not all(r["trace"][0] == first for r in block):
                raise ValueError("non-deterministic action prefix")
            if first[4]:
                q.append(first[2])
            else:
                x1.append(first[3])
                end = [r["trace"][1] for r in block]
                assert all(b[4] and not b[5] for b in end)
                q1.append([b[2] for b in end])
                q.append(first[2] + max(q1[-1]))
        q0.append(q)
        returns.append([r["total"] for r in group])
    if not x1:
        raise ValueError("no transition to the second decision")
    x0 = np.asarray(x0)
    q0 = np.asarray(q0)
    # Select the first-stage neighbourhood on *training seeds only*.
    cv = []
    for kind in ("area", "edges", "both"):
        for k in (1, 3, 5, 7):
            scores = []
            for j in range(len(x0)):
                keep = np.arange(len(x0)) != j
                m = model(x0[keep], q0[keep], kind, k)
                a = np.argmax(predict(m, x0[j]))
                scores.append(q0[j, a])
            cv.append((float(np.mean(scores)), kind, k))
    value, kind, k = max(cv)
    i = int(np.argmax(np.mean(returns, axis=0)))
    return {
        "algorithm": "Finite-horizon fitted Q iteration, deterministic paired actions, gamma 1",
        "channels": CHANNELS,
        "depth_mm": DEPTH_MM,
        "stop_segments": STOPS,
        "train_seeds": seeds,
        "first_action_cv_value": value,
        "q": [model(x0, q0, kind, k), model(x1, q1, "touch", 5)],
        "blind": [i // 4, i % 4],
    }


def train(out=OUT):
    ckpt = fit(read_rows(out / "train.jsonl"))
    write_json(out / "policy.json", ckpt)
    return ckpt


def report(rows, ckpt):
    def stats(label):
        group = [r for r in rows if r["policy"] == label]
        return {
            "episodes": len(group),
            "success": sum(r["is_success"] for r in group),
            "invalid": sum(not r["integrity"] for r in group),
            "clean_miss": sum(r["integrity"] and not r["is_success"] for r in group),
            "mean_return": float(np.mean([r["total"] for r in group])),
            "max_pad_N_median": float(np.median([r["max_pad_N"] for r in group])),
            "first_actions": np.bincount(
                [r["actions"][0] for r in group], minlength=4
            ).tolist(),
            "second_actions": np.bincount(
                [r["actions"][1] for r in group if len(r["actions"]) == 2], minlength=4
            ).tolist(),
        }

    seeds = sorted({r["seed"] for r in rows})
    if set(ckpt["train_seeds"]) & set(seeds):
        raise ValueError("overlapping evaluation seed")
    table = {label: stats(label) for label in ("policy", "blind", "random")}
    assert all(group["episodes"] == len(seeds) for group in table.values())
    return {
        "scope": "Only both hands spreading a folded tray after scripted approach",
        "training_episodes": len(ckpt["train_seeds"]) * 16,
        "training_seed_ids": ckpt["train_seeds"],
        "evaluation_seed_ids": seeds,
        "blind": ckpt["blind"],
        "metrics": table,
    }


def evaluate(out=OUT, workers=8, count=64):
    ckpt = json.loads((out / "policy.json").read_text())
    jobs = [
        (seed, label, ckpt if label != "random" else None)
        for seed in range(TEST_START, TEST_START + count)
        for label in ("policy", "blind", "random")
    ]
    rows = sample(jobs, out / "eval.jsonl", workers)
    r = report(rows, ckpt)
    write_json(out / "metrics.json", r)
    print(json.dumps(r["metrics"]), flush=True)
    return r


class OpeningTransfer(PaperTeacher):
    """Plug only the two learned decisions into the full privileged controller.

    Later segments of the arc are omitted when an earlier release was chosen.
    Re-engaging the long sides remains part of the teacher's separate square-up.
    """

    def __init__(self, *args, checkpoint, **kwargs):
        super().__init__(*args, **kwargs)
        self.ckpt = json.loads(Path(checkpoint).read_text())
        self.decisions = []
        self.strokes = 0
        self.follow = 14

    def select(self, stage, last):
        x = observation(self.env, stage, last)
        a = choose(x, self.ckpt)
        self.decisions.append(
            {
                "at_s": self.env.steps * self.t.control_dt,
                "obs": x.tolist(),
                "choice": a,
                "depth_mm": DEPTH_MM[a] if stage == 0 else None,
                "stop": STOPS[a] if stage == 1 else None,
            }
        )
        print("opening", stage, self.decisions[-1]["at_s"], a, flush=True)
        return a

    def move(self, phase, secs=0.2, L=None, R=None):
        arc = phase.startswith("spread ")
        if arc and self.strokes >= self.follow:
            return
        yield from super().move(phase, secs, L, R)
        if phase == "seat fingers":
            self.depth_mm = DEPTH_MM[self.select(0, 0.0)]
            self.engage = self.depth_mm * 0.001
        if arc:
            self.strokes += 1
            if self.strokes == 4:
                self.follow = STOPS[self.select(1, self.depth_mm)]


def transfer(out=OUT):
    from .config import Task
    from .rollout import run

    d = run(
        Task.gusset(), out=out / "full_transfer", opening_checkpoint=out / "policy.json"
    )
    print("full transfer", d["steps"], d["info"])
    return d


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "action", choices=("collect", "train", "evaluate", "transfer", "all")
    )
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--count", type=int, default=64)
    args = p.parse_args()
    if args.out.resolve().is_relative_to(ROOT.resolve()):
        p.error("write training outputs outside the stone package")
    if args.workers < 1 or args.count < 1:
        p.error("need at least one worker and one reset")
    if (
        args.action in ("collect", "all")
        and not 4 <= args.count <= TEST_START - TRAIN_START
    ):
        p.error("use at least four training resets and stay below the evaluation split")
    if args.action in ("collect", "all"):
        collect(args.out, args.workers, args.count)
    if args.action in ("train", "all"):
        train(args.out)
    if args.action in ("evaluate", "all"):
        evaluate(args.out, args.workers, args.count)

    if args.action == "transfer":
        transfer(args.out)


if __name__ == "__main__":
    main()

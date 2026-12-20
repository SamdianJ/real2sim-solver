"""Untimed repeated windows. Capture substeps before a same-step reset.

These are new runs from a verified stage, never a reconstruction of contacts
missing from an older trace. Leave the policy, horizon and scorer unchanged.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..paper_stages import STARTS, load_start
from ..v41 import read_episode
from .bridge import PRESETS, versions
from .incidents import FIELDS, PEAKS, classify, events
from .stats import write
from .tensor import TensorEnv


def _snapshot(env, prior, w, samples, loads):
    d, tape = env.engine.d, env.engine.tape
    meta = tape.stats[w].numpy()
    contact = tape.contacts[w].numpy()
    if np.any((meta[:, 4] < 0) | (meta[:, 4] > contact.shape[1])):
        raise ValueError("capture overflow")
    # Discard unused storage. The row count at each tick recovers the offsets.
    return {
        "prior": prior[w].numpy(),
        "state": tape.state[w].numpy(),
        "stats": meta,
        "contact": np.concatenate(
            [v[:n] for v, n in zip(contact, meta[:, 4], strict=True)]
        ),
        "invalid": (samples[w]["violation"] | samples[w]["numerical"]).copy(),
        "loads": loads[w].copy(),
        "qvel": d.qvel[w].numpy(),
        "cvel": d.cvel[w].numpy(),
    }


def trial(env, commands, folder, repeat, last_is_goal):
    n, length = env.count, len(commands)
    metrics = np.zeros((length, n, len(PEAKS)), np.float32)
    transitions = np.zeros((length, n, len(FIELDS)), np.int32)
    targets = np.zeros((length, n, 14), np.float32)
    deck = np.empty((length, n, 10), np.float64)
    packed = np.empty((length, n, 10), bool)
    records = []
    env.reset()
    for a in commands[:5]:
        env.step(a)
    env.reset()
    prior = wp.empty_like(env.engine.d.qpos)
    for k, a in enumerate(commands):
        wp.copy(prior, env.engine.d.qpos)
        # The two launches are TensorEnv.step, with the recorder between them.
        env._advance(a)
        score = env.score
        end, timeout = score.terminated.numpy(), score.truncated.numpy()
        final = env.final.numpy()
        finite = np.isfinite(score.reward.numpy()) & np.isfinite(final).all(axis=1)
        targets[k] = final[:, 28:42]
        transitions[k] = np.stack(
            [
                end,
                timeout,
                env.success.numpy(),
                env.spilled.numpy(),
                env.integrity.numpy(),
                env.errors.numpy(),
                env.packed.numpy(),
                finite,
            ],
            axis=1,
        )
        samples = score.samples.numpy()
        loads = score.loads.numpy()[:, :, :65]
        metrics[k] = classify(samples["depth"], loads)
        deck[k] = loads[:, :, 15:25].min(axis=1)
        packed[k] = score.boxes.numpy()["packed"].astype(bool)
        previous = packed[k - 1] if k and last_is_goal else None
        reasons = events(
            transitions[k], previous, deck[k], last_is_goal and k + 1 == length
        )
        # One predetermined control, including the 31st insert step and
        # world 15 when those coordinates exist. Do not condition on outcome.
        if k == min(30, length - 1) and repeat == 1:
            reasons.setdefault(min(n - 1, 15), []).append("control")
        for w, why in sorted(reasons.items()):
            base = f"{repeat}-{k + 1}-{w}"
            record = _snapshot(env, prior, w, samples, loads)
            np.savez_compressed(folder / (base + ".npz"), **record)
            entry = {"step": k + 1, "world": w, "reasons": why, "file": base}
            records.append(entry)
            print(entry, transitions[k, w], metrics[k, w], flush=True)
        wp.capture_launch(env.automatic)
        if not np.isfinite(env.engine.obs.numpy()).all():
            raise ValueError("nonfinite reset observation")
    np.savez_compressed(
        folder / f"{repeat}.npz",
        transitions=transitions,
        metrics=metrics,
        targets=targets,
        deck=deck,
        packed=packed,
        last_target=env.engine.obs.numpy()[:, 28:42],
    )
    print(
        "round",
        repeat,
        "records",
        len(records),
        "maxima",
        metrics.max(axis=(0, 1)),
        flush=True,
    )
    return records


def run(args):
    wp.config.log_level = wp.LOG_WARNING
    u = read_episode("success")[2]
    step = STARTS["success"][args.stage]
    if min(args.steps, args.repeats, args.worlds) < 1 or step + args.steps > len(u):
        raise ValueError("use positive counts within the archived success trajectory")
    acts = u[step : step + args.steps]
    pre = load_start(args.stage)
    with wp.ScopedDevice(args.device):
        report = {
            "worlds": args.worlds,
            "preset": args.preset,
            "steps": args.steps,
            "repeats": args.repeats,
            "stage": args.stage,
            "first_action": step,
            "initial_sha256": sha256(pre.state.tobytes()).hexdigest(),
            "action_sha256": sha256(acts.tobytes()).hexdigest(),
            "fields": FIELDS,
            "peaks": PEAKS,
            "versions": versions(),
            "records": [],
        }
        args.out.mkdir(exist_ok=False, parents=True)
        with TensorEnv(
            args.worlds, stage=args.stage, settings=args.preset, device=args.device
        ) as env:
            if set(env.initial_sha256) != {report["initial_sha256"]}:
                raise ValueError("different initial state")
            stream = wp.array(
                np.repeat(acts[:, None, :], args.worlds, axis=1), dtype=wp.float32
            )
            commands = [stream[i] for i in range(len(acts))]
            for repeat in range(1, args.repeats + 1):
                report["records"].append(
                    trial(env, commands, args.out, repeat, step + len(acts) == len(u))
                )
                write(args.out / "result.json", report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preset", default="convex64", choices=tuple(PRESETS))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--worlds", type=int, default=128)
    p.add_argument("--steps", type=int, default=60)
    p.add_argument("--repeats", type=int, default=4)
    p.add_argument("--stage", choices=tuple(STARTS["success"]), default="insert")
    run(p.parse_args())

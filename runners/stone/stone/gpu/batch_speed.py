"""Full CUDA rollouts with one or two 25 Hz command streams.

Even worlds receive paced and odd worlds success, starting from the same
physical reset. Their actions first diverge at command index 990. Record the
last pre-reset observation and body origins *after* every action. Never use
them to drive physics. Synchronize each batch and read back after timing.
One-world measurements run only paced and are kept in a separate group.
"""

from __future__ import annotations

import argparse
import gc
import time
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..invariants import fingerprint
from ..v41 import read_episode
from . import BATCH_PRESET, DEFAULT_PRESET
from .batch_data import numerical_summary
from .bridge import PRESETS, versions
from .measure import Monitor
from .score import Carton
from .stats import batch_outcomes, timing, write
from .tape import X
from .tensor import TensorEnv


@wp.kernel(enable_backward=False)
def _support_history(
    slot: int,
    loads: wp.array3d[wp.float64],
    history: wp.array4d[wp.float64],
):
    w, tick, box = wp.tid()
    history[w, slot, tick, box] = loads[w, tick, 15 + box]


@wp.kernel(enable_backward=False)
def _carton_history(
    step: int,
    boxes: wp.array2d[Carton],
    history: wp.array3d[wp.uint8],
):
    w, i = wp.tid()
    b = boxes[w, i]
    flags = b.lifted | (b.carried << 1) | (b.delivered << 2) | (b.supported << 3)
    flags |= (b.seated << 4) | (b.packed << 5)
    flags |= (b.in_transit[0] << 6) | (b.in_transit[1] << 7)
    history[w, step, i] = wp.uint8(flags)


class _WithHistory(TensorEnv):
    """Tap the existing scorer after dynamics, before same-step automatic reset."""

    probe = None
    support = None
    support_probe = None

    def _advance(self, actions):
        if self.probe:
            wp.copy(self.probe.prior, self.engine.d.qpos)
        super()._advance(actions)
        wp.launch(
            _carton_history,
            dim=(self.count, 10),
            inputs=[self.slot, self.score.boxes, self.history],
        )
        if self.probe:
            self.probe.capture(self)
        if self.support is not None and self.slot >= self.begin:
            wp.launch(
                _support_history,
                dim=(self.count, 80, 10),
                inputs=[self.slot - self.begin, self.score.loads, self.support],
            )
            self.support_probe.capture(self)


@wp.kernel(enable_backward=False)
def _record_contacts(
    step: int,
    stats: wp.array3d[int],
    contacts: wp.array4d[float],
    counts: wp.array3d[int],
    max_load: wp.array2d[float],
):
    """Read the actual 80 solved intervals. Exclude the observation forward."""
    w, j, lane = wp.tid()
    n = stats[w, j, 4]
    if lane == 0:
        wp.atomic_add(counts, w, step, 2, stats[w, j, 2])
        wp.atomic_max(counts, w, step, 3, n)
        wp.atomic_max(counts, w, step, 4, stats[w, j, 1])
        wp.atomic_add(counts, w, step, 5, n)
    for i in range(lane, wp.min(n, contacts.shape[2]), 256):
        if (
            contacts[w, j, i, 3] >= 0.0
            and contacts[w, j, i, 7] == 0.0
            and contacts[w, j, i, 8] == 0.0
            and contacts[w, j, i, 9] == 0.0
        ):
            wp.atomic_add(counts, w, step, 0, 1)
            load = contacts[w, j, i, 4]
            if load > 0.0:
                wp.atomic_add(counts, w, step, 1, 1)
                wp.atomic_max(max_load, w, step, load)


@wp.kernel(enable_backward=False)
def _record(
    k: int,
    frame: int,
    xyz_offset: int,
    bodies: wp.array[int],
    state: wp.array3d[float],
    obs: wp.array2d[float],
    reward: wp.array[float],
    terminated: wp.array[bool],
    truncated: wp.array[bool],
    success: wp.array[bool],
    packed: wp.array[int],
    integrity: wp.array[bool],
    spilled: wp.array[bool],
    errors: wp.array[int],
    log: wp.array3d[int],
    values: wp.array2d[float],
    xyz: wp.array4d[float],
    proprio: wp.array3d[float],
):
    w, i = wp.tid()
    if i < 33:
        b = i // 3
        v = i % 3
        xyz[w, k, b, v] = state[w, frame, xyz_offset + 3 * bodies[b] + v]
    proprio[w, k, i] = obs[w, i]
    if i == 0:
        valid = wp.isfinite(reward[w])
        for j in range(54):
            valid = valid and wp.isfinite(obs[w, j])
        log[w, k, 0] = int(terminated[w])
        log[w, k, 1] = int(truncated[w])
        log[w, k, 2] = int(success[w])
        log[w, k, 3] = packed[w]
        log[w, k, 4] = int(integrity[w])
        log[w, k, 5] = int(spilled[w])
        log[w, k, 6] = errors[w]
        log[w, k, 7] = int(valid)
        values[w, k] = reward[w]


def trial(folder, worlds, preset, device, limit=None, history=False, support=False):
    modes = ["paced", "success"]
    demos = [read_episode(mode) for mode in modes]
    streams = np.stack([r[2] for r in demos], axis=1)
    first = int(np.flatnonzero((streams[:, 0] != streams[:, 1]).any(axis=1))[0])
    if worlds < 1 or limit is not None and not 1 <= limit <= len(streams):
        raise ValueError("choose a positive world count and valid trajectory length")
    commands = np.ascontiguousarray(streams[:limit, np.arange(worlds) % 2])
    n = len(commands)
    if support and not history:
        raise ValueError("support records require per-carton history")
    folder.mkdir(parents=True, exist_ok=False)
    wp.init()
    interface = _WithHistory if history else TensorEnv
    with (
        interface(worlds, settings=preset, device=device) as env,
        wp.ScopedDevice(device),
    ):
        if len(set(env.initial_sha256)) != 1:
            raise ValueError("unmatched initial states")
        s = env.engine
        cfg = env.score.cfg
        bodies = wp.array(
            np.r_[cfg.tray, cfg.boxes.numpy()].astype(np.int32), dtype=int
        )
        if bodies.size != 11:
            raise ValueError("unexpected body layout")
        u = wp.array(commands, dtype=float)
        actions = [u[i] for i in range(n)]
        log = wp.empty((worlds, n, 8), dtype=int)
        reward = wp.empty((worlds, n), dtype=float)
        pos = wp.empty((worlds, n, 11, 3), dtype=float)
        obs = wp.empty((worlds, n, 54), dtype=float)
        if history:
            from .grip_probe import GripProbe

            env.probe = GripProbe(env)
            env.history = wp.empty((worlds, n, 10), dtype=wp.uint8)
            counts = wp.zeros((worlds, n, 6), dtype=int)
            max_load = wp.zeros((worlds, n), dtype=float)
            if support:
                from .support_probe import SupportProbe

                env.begin = max(0, n - 98)
                env.support = wp.empty(
                    (worlds, n - env.begin, 80, 10), dtype=wp.float64
                )
                env.support_probe = SupportProbe(env)

        def advance(k):
            if history:
                env.slot = k
            _, r, end, timeout, info = env.step(actions[k])
            if history:
                wp.launch(
                    _record_contacts,
                    dim=(worlds, s.steps, 256),
                    inputs=[k, s.tape.stats, s.tape.contacts, counts, max_load],
                )
            wp.launch(
                _record,
                dim=(worlds, 54),
                inputs=[
                    k,
                    s.steps,
                    X,
                    bodies,
                    s.tape.state,
                    info["final_observation"],
                    r,
                    end,
                    timeout,
                    info["is_success"],
                    info["packed"],
                    info["integrity"],
                    info["spilled"],
                    info["errors"],
                    log,
                    reward,
                    pos,
                    obs,
                ],
            )

        env.reset()
        for k in range(min(n, 5)):
            advance(k)
        env.reset()
        if history:
            env.probe.clear()
            if support:
                env.support_probe.clear()
            counts.zero_()
            max_load.zero_()
        if s.frames is not None:
            s.frames.counts.zero_()
            s.frames.hull_counts.zero_()
        if s.search_counts is not None:
            s.search_counts.clear()
        wp.synchronize_device(env.device)
        monitor = Monitor(env.device)
        monitor.thread.start()
        periods = []
        try:
            start = prev = time.perf_counter()
            for k in range(n):
                advance(k)
                wp.synchronize_device(env.device)
                end = time.perf_counter()
                periods.append(end - prev)
                prev = end
            health = monitor.finish(folder, start, prev)
        finally:
            monitor.close()
        arrays = {
            "period_s": np.asarray(periods),
            "log": log.numpy(),
            "reward": reward.numpy(),
            "xyz": pos.numpy(),
            "proprio": obs.numpy(),
        }
        if history:
            arrays["carton_history"] = env.history.numpy()
            arrays.update(env.probe.save())
            arrays["contact_counts"] = counts.numpy()
            arrays["max_load"] = max_load.numpy()
            if support:
                arrays["support"] = env.support.numpy()
            packed_by_box = ((arrays["carton_history"] & 32) != 0).sum(axis=2)
            np.testing.assert_array_equal(packed_by_box, arrays["log"][:, :, 3])
        summary = batch_outcomes(arrays["log"], arrays["reward"], len(streams))
        if support:
            arrays.update(env.support_probe.save(summary["first_end_steps"]))
        np.savez_compressed(folder / "trace.npz", **arrays)
        if not all(np.isfinite(x).all() for x in arrays.values()):
            raise ValueError("nonfinite batch, inspect trace.npz")
        if history:
            summary.update(
                numerical_summary(arrays["contact_counts"], arrays["max_load"])
            )
        if s.frames is not None:
            summary["sat_completions_by_world"] = s.frames.counts.numpy().tolist()
            summary["hull_completions_by_world"] = s.frames.hull_counts.numpy().tolist()
        if s.search_counts is not None:
            summary["recovered_by_world"] = s.search_counts.recovered.numpy().tolist()
            summary["replaced_by_world"] = s.search_counts.replaced.numpy().tolist()
        if history and n == len(streams):
            # Read back only after timing. These are the actual last 80
            # integrations, including a failed nonterminal endpoint.
            keep = np.flatnonzero(~np.asarray(summary["passed"]))
            keep = keep[np.asarray(summary["first_end_steps"])[keep] == 0]
            if len(keep):
                from .probe_window import _snapshot

                samples = env.score.samples.numpy()
                loads = env.score.loads.numpy()[:, :, :65]
                for w in keep:
                    np.savez_compressed(
                        folder / f"endpoint-{w}.npz",
                        **_snapshot(env, env.probe.prior, int(w), samples, loads),
                    )
        raw_dt = float(s.m.opt.timestep.numpy()[0])
        if (
            raw_dt != float(np.float32(s.task.dt))
            or not s.m.opt.run_collision_detection
        ):
            raise RuntimeError("changed timestep or disabled collision updates")
        row = {
            "modes": modes[:worlds],
            "worlds": worlds,
            "preset": preset,
            "versions": versions(),
            "settings": asdict(s.settings),
            "mapping": s.bridge.mapping,
            "cuda_dt_s": raw_dt,
            "evaluator": "tensor",
            "carton_history": history,
            "support_steps": min(n, 98) if support else 0,
            "support_capture": bool(support),
            "control_steps": n,
            "substeps_per_world": n * s.steps,
            "dt_ms": 1000 * s.task.dt,
            "control_hz": 1 / s.task.control_dt,
            "first_difference": first if worlds > 1 else None,
            "scene_sha256": fingerprint(s.task),
            "initial_sha256": env.initial_sha256[0],
            "action_sha256": sha256(commands.tobytes()).hexdigest(),
            "transitions": n * worlds,
            "transitions_per_second": n * worlds / (prev - start),
            **summary,
            **health,
            **timing(arrays["period_s"]),
        }
        write(folder / "result.json", row)
        print(
            folder.name,
            preset,
            worlds,
            "valid",
            row["valid_worlds"],
            "passed",
            row["passed_worlds"],
            "transitions/s",
            round(row["transitions_per_second"], 2),
            "shared",
            row["shared_gpu"],
            flush=True,
        )
        return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--worlds", type=int, default=64)
    p.add_argument("--limit", type=int, help="smoke only, no task qualification")
    p.add_argument(
        "--history",
        action="store_true",
        help="log per-carton carry, handoff and seating flags before each automatic reset",
    )
    p.add_argument(
        "--support",
        action="store_true",
        help="save all 80 substep tray loads per carton for the final 98 cycles",
    )
    p.add_argument(
        "--presets",
        nargs="+",
        choices=tuple(PRESETS),
        default=[DEFAULT_PRESET, BATCH_PRESET],
    )
    p.add_argument("--repeats", type=int, default=2)
    a = p.parse_args()
    if a.repeats < 1 or a.worlds < 1:
        p.error("need a positive repeat count and one or more worlds")
    if a.support and not a.history:
        p.error("--support requires --history")
    if len(a.presets) != len(set(a.presets)):
        p.error("presets must be distinct, use --repeats to repeat a run")
    a.out.mkdir(exist_ok=False, parents=True)
    wp.config.log_level = wp.LOG_WARNING
    rows = []
    for i in range(a.repeats):
        for preset in a.presets[::-1] if i % 2 else a.presets:
            rows.append(
                trial(
                    a.out / str(len(rows) + 1),
                    a.worlds,
                    preset,
                    a.device,
                    a.limit,
                    a.history,
                    a.support,
                )
            )
            gc.collect()
    key = "valid_worlds" if a.limit else "passed_worlds"
    return 0 if all(row[key] == a.worlds for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

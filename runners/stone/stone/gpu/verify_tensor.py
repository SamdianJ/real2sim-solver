"""Check device rewards and termination against the host on the same CUDA tape.

No physics step is repeated. Inspect the device result before its same-step
reset and retain both reward streams. These trials are instrumented and are
not used for performance claims.
"""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..invariants import fingerprint
from ..motion import motor_targets
from ..paper_gym import AVAILABLE, episode
from ..rollout import failure_witness
from . import DEFAULT_PRESET
from .bridge import PRESETS, versions
from .env import Batch
from .measure import snapshot, status
from .stats import write
from .tensor import _TensorDriver


def comparison(env, tray, boxes, out):
    """Check current witnesses and the latches that can affect later rewards."""
    a = env.audit
    fields = {
        "steps": env.steps,
        "success": env.success,
        "packed": env.npacked,
        "integrity": a.integrity,
        "spilled": env.spilled,
        "setup": a.setup,
        "flat": env.flat,
        "opened": env.open,
        "hands_off": env.hands_off,
        "streak": env.streak,
    }
    for key, want in fields.items():
        if out[key] != want:
            raise AssertionError((env.steps, key, out[key], want))
    for key in ("drawn", "tray_moved", "open_together"):
        if tray[key] != getattr(a, key):
            raise AssertionError((env.steps, key, tray[key], getattr(a, key)))
    errors = [abs(out["potential"] - env.potential), abs(out["depth"] - a.depth)]
    for key in (
        "draw_m",
        "draw_work",
        "draw_time",
        "tray_lift_s",
        "tray_peak_lift_s",
        "tray_continuous_s",
        "pair_load_s",
        "free_open_s",
        "longest_free_open_s",
    ):
        errors.append(abs(tray[key] - getattr(a, key)))
    for key in ("carried", "lifted", "delivered", "supported", "packed", "seated"):
        want = getattr(a if key in ("carried", "lifted", "delivered") else env, key)
        if not np.array_equal(boxes[key], want):
            raise AssertionError((env.steps, key, boxes[key], want))
    for key in ("by_hand", "deck_time", "in_transit"):
        errors.append(np.max(abs(boxes[key] - getattr(a, key).T)))
    errors.extend(
        (
            abs(boxes["min_margin"] - env.margins.min(axis=1)).max(),
            abs(boxes["clearance"] - env.clearance).max(),
            abs(boxes["center"] - env.local).max(),
        )
    )
    if not np.isfinite(errors).all() or max(errors) > 1e-8:
        raise AssertionError((env.steps, "history or geometry", errors))
    return np.array([errors[0], max(errors[1:-3]), max(errors[-3:])])


def verify(root, mode, settings=DEFAULT_PRESET, device="cuda:0", evaluator="window"):
    doc, _, commands, ref = episode(mode)
    folder = root / mode
    folder.mkdir()
    rewards, flags, differences, drive_errors = [], [], [], []
    with (
        Batch(1, settings=settings, device=device, evaluator=evaluator) as host,
        wp.ScopedDevice(device),
    ):
        driver = _TensorDriver(host)
        initial = host.reset()[0].copy()
        np.testing.assert_array_equal(driver.reset().numpy(), initial)
        acts = wp.array(np.ascontiguousarray(commands[:, None, :]), dtype=float)
        score = driver.score
        e = host.worlds[0]
        s = host.engine
        frames = [snapshot(host)]
        for i, u in enumerate(commands):
            driver._advance(acts[i])
            if driver.errors.numpy().any():
                raise AssertionError((mode, i, driver.errors.numpy()))
            target = s.target.reshape(-1, 7)
            target[:] = np.clip(
                target + np.clip(u.reshape(2, 7), -1, 1) * s.drive.increments,
                s.drive.low,
                s.drive.limit,
            )
            x = driver.final.numpy()
            drive_errors.append(
                (
                    np.max(abs(driver.drive.pose.numpy()[0] - target.ravel())),
                    np.max(
                        abs(
                            x[0, 28:42]
                            - motor_targets(target, e.task).astype(np.float32)
                        )
                    ),
                )
            )
            _, r, term, trunc, info = host._consume(u[None], x)
            row = score.results.numpy()[0]
            differences.append(
                comparison(e, score.trays.numpy()[0], score.boxes.numpy()[0], row)
            )
            rewards.append((float(r[0]), float(score.reward.numpy()[0])))
            flags.append(
                (
                    bool(term[0]),
                    bool(trunc[0]),
                    bool(score.terminated.numpy()[0]),
                    bool(score.truncated.numpy()[0]),
                )
            )
            if (
                flags[-1][:2] != flags[-1][2:]
                or abs(rewards[-1][0] - rewards[-1][1]) > 2e-6
            ):
                raise AssertionError((mode, i, flags[-1], rewards[-1]))
            frames.append(snapshot(host))
            wp.capture_launch(driver.automatic)
            if term[0] or trunc[0]:
                np.testing.assert_array_equal(s.obs.numpy(), initial)
                np.testing.assert_array_equal(driver.final.numpy(), x)
                break
            if (i + 1) % 500 == 0:
                print(mode, i + 1, info[0]["packed"], flush=True)
        tr = {k: np.array([x[k] for x in frames]) for k in frames[0]}
        events = failure_witness(tr)
        same_end = flags[-1][:2] == (
            bool(ref["terminated"][-1]),
            bool(ref["truncated"][-1]),
        )
        expected = status(mode, doc, info[0], tr, events)
        n = len(rewards)
        cmd = sha256(commands[:n].tobytes()).hexdigest()
        rewards = np.asarray(rewards)
        flags = np.asarray(flags)
        diff = np.asarray(differences)
        act = np.asarray(drive_errors)
        if not np.isfinite(rewards).all() or act.max() > 1e-6:
            raise AssertionError("invalid reward or actuator stream")
        path = folder / "samples.npz"
        np.savez_compressed(path, rewards=rewards, flags=flags, deltas=diff, drive=act)
        result = {
            "scenario": mode,
            "preset": settings,
            "versions": versions(),
            "evaluator": evaluator,
            "control_steps": n,
            "substeps": n * 80,
            "instrumented": True,
            "action_sha256": cmd,
            "initial_sha256": sha256(host.start.state.tobytes()).hexdigest(),
            "scene_sha256": fingerprint(e.task),
            "samples_sha256": sha256(path.read_bytes()).hexdigest(),
            "max_reward_delta": float(np.max(abs(rewards[:, 0] - rewards[:, 1]))),
            "max_potential_delta": float(diff[:, 0].max()),
            "max_history_delta": float(diff[:, 1].max()),
            "max_geometry_delta_m": float(diff[:, 2].max()),
            "max_target_delta": float(act[:, 0].max()),
            "max_motor_delta": float(act[:, 1].max()),
            "host_return": float(rewards[:, 0].sum()),
            "cuda_return": float(rewards[:, 1].sum()),
            "terminated": flags[-1, 0],
            "truncated": flags[-1, 1],
            "matched_termination": bool(np.array_equal(flags[:, :2], flags[:, 2:])),
            "events": events,
            "info": info[0],
            "passed": bool(
                n == doc["steps"]
                and same_end
                and expected
                and info[0]["integrity"]
                and cmd == doc["commands_sha256"]
            ),
        }
        write(folder / "result.json", result)
        print(
            mode,
            n,
            "passed",
            result["passed"],
            "max reward error",
            result["max_reward_delta"],
            flush=True,
        )
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--modes",
        nargs="+",
        choices=AVAILABLE,
        default=["paced", "success", "tip", "bridge", "drop"],
    )
    p.add_argument("--preset", choices=tuple(PRESETS), default=DEFAULT_PRESET)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument(
        "--evaluator", choices=("window", "verify", "reference"), default="window"
    )
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    wp.config.log_level = wp.LOG_WARNING
    ok = True
    for name in args.modes:
        ok &= verify(args.out, name, args.preset, args.device, args.evaluator)["passed"]
    raise SystemExit(0 if ok else 1)

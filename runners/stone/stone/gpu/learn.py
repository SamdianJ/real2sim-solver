"""Tiny synchronous actor-critic example for the device-resident Stone environment.

No demonstrator, simulator state, event labels or reference actions enter the
policy. This is an integration check, not a trained packing policy. A single
Warp stream orders rollout, return estimation and parameter updates.
"""

import argparse
from pathlib import Path

import mujoco_warp as mw
import numpy as np
import warp as wp

from ..paper_stages import NAMES
from . import BATCH_PRESET
from .bridge import PRESETS, require_cuda, versions
from .stats import write
from .tensor import TensorEnv
from .verify_learning import audit


# The last column of each row is the bias. The last row is the value head.
@wp.func
def _predict(obs: wp.array2d[float], w: int, weights: wp.array2d[float], head: int):
    value = weights[head, 54]
    for i in range(54):
        value += weights[head, i] * wp.tanh(obs[w, i])
    return value


@wp.kernel(enable_backward=False)
def _sample(
    seed: int,
    step: int,
    std: float,
    obs: wp.array2d[float],
    weights: wp.array2d[float],
    noise: wp.array3d[float],
    action: wp.array3d[float],
):
    w, j = wp.tid()
    rng = wp.rand_init(seed, (step * obs.shape[0] + w) * 14 + j)
    eps = wp.randn(rng)
    noise[step, w, j] = eps
    action[step, w, j] = wp.tanh(_predict(obs, w, weights, j) + std * eps)


@wp.kernel(enable_backward=False)
def _feedback(
    step: int,
    reward: wp.array[float],
    terminated: wp.array[bool],
    truncated: wp.array[bool],
    faults: wp.array[int],
    log: wp.array3d[float],
    history: wp.array2d[int],
    bad: wp.array[int],
):
    w = wp.tid()
    log[step, w, 0] = reward[w]
    log[step, w, 1] = float(terminated[w])
    log[step, w, 2] = float(truncated[w])
    history[step, w] = faults[w] | (int(not wp.isfinite(reward[w])) << 24)
    if history[step, w]:
        wp.atomic_or(bad, 0, 1)


@wp.kernel(enable_backward=False)
def _gae(
    gamma: float,
    trace: float,
    obs: wp.array3d[float],
    final: wp.array3d[float],
    weights: wp.array2d[float],
    log: wp.array3d[float],
    bad: wp.array[int],
):
    w = wp.tid()
    future = float(0.0)  # noqa: UP018 -- Warp loop variable
    for i in range(obs.shape[0] - 1, -1, -1):
        current = _predict(obs[i], w, weights, 14)
        # True terminal states have no bootstrap. A timeout bootstraps
        # from its final observation, never the autoreset observation.
        continuation = float(0.0)  # noqa: UP018 -- Warp branch variable
        if log[i, w, 1] == 0.0:
            continuation = _predict(final[i], w, weights, 14)
        if log[i, w, 1] != 0.0 or log[i, w, 2] != 0.0:
            future = 0.0
        delta = log[i, w, 0] + gamma * continuation - current
        future = delta + gamma * trace * future
        log[i, w, 3] = future
        if not wp.isfinite(future):
            wp.atomic_or(bad, 0, 2)


@wp.kernel(enable_backward=False)
def _update(
    std: float,
    lr: float,
    obs: wp.array3d[float],
    noise: wp.array3d[float],
    log: wp.array3d[float],
    prior: wp.array2d[float],
    next_weights: wp.array2d[float],
    bad: wp.array[int],
):
    head, k = wp.tid()
    gradient = float(0.0)  # noqa: UP018 -- Warp loop variable
    for step in range(obs.shape[0]):
        for w in range(obs.shape[1]):
            term = log[step, w, 3]
            # For a fixed tanh-transformed action, the transform has no
            # parameter derivative. The Gaussian mean score is eps/std.
            if head < 14:
                term *= noise[step, w, head] / std
            if k < 54:
                term *= wp.tanh(obs[step, w, k])
            gradient += term
    updated = prior[head, k] + lr * gradient / float(obs.shape[0] * obs.shape[1])
    if not wp.isfinite(updated):
        wp.atomic_or(bad, 0, 4)
    next_weights[head, k] = updated


def _rejection(epoch, start, history, log):
    """Decode the first invalid transition without polling the GPU at 25 Hz."""
    where = np.argwhere(history)
    msg = f"invalid rollout before update {epoch + 1}"
    if len(where):
        i, w = where[0]
        flags = int(history[i, w])
        native = flags & ((1 << 13) - 1)
        causes = [str(mw.OverflowType(native).name or hex(native))] if native else []
        if flags & (1 << 13):
            causes.append("unresolved mesh depth")
        if flags & 0xC000:
            causes.append(hex(flags & 0xC000))
        for bit, cause in enumerate(
            (
                "action",
                "pivot",
                "substeps",
                "observation",
                "path",
                "convergence",
                "contact frame",
                "scoring",
                "reward",
            ),
            16,
        ):
            if flags & (1 << bit):
                causes.append(cause)
        return (
            f"{msg}, step {start + i}, world {w}, errors={hex(flags)} "
            f"({', '.join(causes)}), {len(where)} rejected transitions"
        )
    i, w = np.argwhere(~np.isfinite(log[:, :, 3]))[0]
    return f"{msg}, step {start + i}, world {w}, nonfinite advantage"


def learn(env, *, updates=4, horizon=16, seed=204, std=0.05, lr=0.0005, recorder=None):
    """Perform on-policy updates and keep the small test trace for offline checking."""
    if min(updates, horizon, env.count) < 1 or not (0 < std <= 1 and 0 < lr <= 1):
        raise ValueError("choose positive sizes, standard deviation and learning rate")
    n = env.count
    gamma, trace = 0.99, 0.95
    with wp.ScopedDevice(env.device):
        weights = wp.zeros((updates + 1, 15, 55), dtype=float)
        obs = wp.empty((updates * horizon, n, 54), dtype=float)
        final = wp.empty_like(obs)
        actions = wp.empty((updates * horizon, n, 14), dtype=float)
        noise = wp.empty_like(actions)
        log = wp.empty((updates * horizon, n, 4), dtype=float)
        history = wp.empty((updates * horizon, n), dtype=int)
        bad = wp.zeros(1, dtype=int)
        x = env.reset()
        for epoch in range(updates):
            start, end = epoch * horizon, (epoch + 1) * horizon
            for j in range(start, end):
                wp.copy(obs[j], x)
                wp.launch(
                    _sample,
                    (n, 14),
                    [seed, j, std, obs[j], weights[epoch], noise, actions],
                )
                x, r, term, trunc, info = (
                    env.step(actions[j])
                    if recorder is None
                    else recorder.step(j, actions[j])
                )
                wp.copy(final[j], info["final_observation"])
                wp.launch(
                    _feedback, n, [j, r, term, trunc, info["errors"], log, history, bad]
                )
            wp.launch(
                _gae,
                n,
                [
                    gamma,
                    trace,
                    obs[start:end],
                    final[start:end],
                    weights[epoch],
                    log[start:end],
                    bad,
                ],
            )
            # Abort on any fault. No erroneous rollout reaches the optimizer.
            if bad.numpy()[0]:
                message = _rejection(
                    epoch, start, history[start:end].numpy(), log[start:end].numpy()
                )
                if recorder is not None:
                    recorder.rejected(message)
                raise FloatingPointError(message)
            wp.launch(
                _update,
                (15, 55),
                [
                    std,
                    lr,
                    obs[start:end],
                    noise[start:end],
                    log[start:end],
                    weights[epoch],
                    weights[epoch + 1],
                    bad,
                ],
            )
            if bad.numpy()[0]:
                raise FloatingPointError(f"invalid parameters after update {epoch + 1}")
        arrays = {
            name: a.numpy().copy()
            for name, a in [
                ("weights", weights),
                ("obs", obs),
                ("final", final),
                ("actions", actions),
                ("noise", noise),
                ("log", log),
            ]
        }
    config = {
        "worlds": n,
        "updates": updates,
        "horizon": horizon,
        "seed": seed,
        "std": std,
        "learning_rate": lr,
        "gamma": gamma,
        "lambda": trace,
    }
    return config, arrays


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument("--worlds", type=int, default=32)
    cli.add_argument("--updates", type=int, default=4)
    cli.add_argument("--horizon", type=int, default=16)
    cli.add_argument("--seed", type=int, default=204)
    cli.add_argument(
        "--capture-faults",
        action="store_true",
        help="Synchronize every step to save rejected substeps before reset.",
    )
    cli.add_argument("--preset", choices=tuple(PRESETS), default=BATCH_PRESET)
    cli.add_argument(
        "--stages",
        nargs="+",
        choices=["reset", *NAMES],
        default=["reset", "unfold", "pick1", "before_drop"],
    )
    args = cli.parse_args()
    if min(args.worlds, args.horizon, args.updates) < 1 or args.out.exists():
        cli.error("expected positive sizes and a fresh output directory")
    wp.config.log_level = wp.LOG_WARNING
    require_cuda(args.device)
    stages = [args.stages[k % len(args.stages)] for k in range(args.worlds)]
    with TensorEnv(
        args.worlds,
        settings=args.preset,
        stage=[None if k == "reset" else k for k in stages],
        device=args.device,
    ) as env:
        recorder = None
        if args.capture_faults:
            from .rejected import CaptureFaults

            recorder = CaptureFaults(
                env,
                args.out,
                seed=args.seed,
                preset=args.preset,
                stages=stages,
                horizon=args.horizon,
                updates=args.updates,
            )
        cfg, arrays = learn(
            env,
            updates=args.updates,
            horizon=args.horizon,
            seed=args.seed,
            recorder=recorder,
        )
        cfg.update(
            versions=versions(),
            preset=args.preset,
            stages=stages,
            initial_sha256=list(env.initial_sha256),
        )
    result = audit(cfg, arrays)
    args.out.mkdir(parents=True)
    np.savez_compressed(args.out / "trace.npz", **arrays)
    write(args.out / "result.json", {**cfg, **result})
    print(result)


if __name__ == "__main__":
    main()

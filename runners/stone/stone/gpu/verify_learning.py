"""NumPy-only replay of the optional Warp actor-critic smoke test."""

from hashlib import sha256

import numpy as np


def audit(cfg, arrays):
    epochs, steps, n = (cfg[k] for k in ("updates", "horizon", "worlds"))
    t = epochs * steps
    weights, x, final, action, noise, log = (
        arrays[k] for k in ("weights", "obs", "final", "actions", "noise", "log")
    )
    std, lr, gamma, trace = (
        cfg[k] for k in ("std", "learning_rate", "gamma", "lambda")
    )
    if (
        min(n, steps, epochs) < 1
        or not (0 < std <= 1 and 0 < lr <= 1 and 0 <= gamma <= 1 and 0 <= trace <= 1)
        or weights.shape != (epochs + 1, 15, 55)
        or weights[0].any()
        or x.shape != (t, n, 54)
        or final.shape != x.shape
        or action.shape != (t, n, 14)
        or noise.shape != action.shape
        or log.shape != (t, n, 4)
        or not all(
            a.dtype == np.float32 and np.isfinite(a).all()
            for a in [weights, x, final, action, noise, log]
        )
        or not np.isin(log[:, :, 1:3], [0, 1]).all()
    ):
        raise ValueError("invalid actor-critic training record")
    done = log[:, :, 1:3].any(axis=2)
    # Check the order before computing returns. This also catches accidental
    # retention of the reused observation buffer across policy steps.
    np.testing.assert_array_equal(x[1:], np.where(done[:-1, :, None], x[0], final[:-1]))

    def features(v):
        return np.concatenate((np.tanh(v.astype(float)), np.ones((t, n, 1))), axis=-1)

    phi, post = features(x), features(final)
    delta = []
    for j in range(epochs):
        u = slice(j * steps, (j + 1) * steps)
        w = weights[j].astype(float)
        raw = phi[u] @ w[:14].T + noise[u].astype(float) * std
        np.testing.assert_allclose(action[u], np.tanh(raw), atol=2e-6, rtol=2e-5)
        td = (
            log[u, :, 0]
            + gamma * (1 - log[u, :, 1]) * (post[u] @ w[14])
            - phi[u] @ w[14]
        )
        for i in reversed(range(steps - 1)):
            td[i] += gamma * trace * (~done[u][i]) * td[i + 1]
        np.testing.assert_allclose(log[u, :, 3], td, atol=2e-5, rtol=5e-5)
        score = np.concatenate(
            (noise[u].astype(float) / std, np.ones((steps, n, 1))), axis=2
        )
        change = lr * np.einsum("tw,twh,twk->hk", td, score, phi[u]) / (steps * n)
        np.testing.assert_allclose(weights[j + 1], w + change, atol=2e-6, rtol=5e-5)
        delta.append(
            float(np.linalg.norm((weights[j + 1] - weights[j])[:14].astype(float)))
        )
    return {
        "transitions": t * n,
        "terminations": int(log[:, :, 1].sum()),
        "truncations": int(log[:, :, 2].sum()),
        "mean_reward": float(log[:, :, 0].mean(dtype=float)),
        "actor_step_l2": delta,
        "actor_sha256": sha256(weights[-1, :14].tobytes()).hexdigest(),
        "critic_step_l2": float(np.linalg.norm(weights[-1, 14].astype(float))),
    }

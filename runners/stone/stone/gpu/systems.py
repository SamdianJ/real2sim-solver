"""Offline checks of actual C10 Newton systems sampled in a CUDA rollout.

Requires neither Warp nor Newton. Tests all stopping decisions in one
interval per starting state. Reconstruct the physical 268 x 268 systems
for the first few computed directions at the last integration and the
observation forward. Only the upper triangle belongs to the solver.
"""

from hashlib import sha256

import numpy as np

from ..paper_stages import NAMES, STARTS, load_start
from ..v41 import digest, read_episode
from .rebuild import COLUMNS, reconstruct

DIM = 268
LIMIT = 40
TICKS = (79, 80)
SLOTS = 3
STAGES = (
    "draw",
    "unfold",
    "pick2",
    "insert",
    "straighten",
    "before_tip",
    "before_bridge",
    "before_drop",
)
DECISIONS = (
    "scale",
    "tolerance",
    "alpha",
    "improvement",
    "grad_dot",
    "decrement",
    "skip",
    "factored",
    "done",
    "independent_norm_sq",
    "independent_decrement",
)
KEYS = (
    "niter",
    "gates",
    "systems",
    "upper",
    "rhs",
    "direction",
    "acceleration",
    "nefc",
    "rows",
    "jac",
    "mass",
)


def inputs():
    actions = {}
    hashes, commands = [], []
    for stage in STAGES:
        mode = NAMES[stage]
        if mode not in actions:
            actions[mode] = read_episode(mode)[2]
        hashes.append(sha256(load_start(stage).state.tobytes()).hexdigest())
        commands.append(actions[mode][STARTS[mode][stage]])
    return hashes, np.array(commands, dtype=np.float32)


def stopping(niter, gates):
    """Check that the decrement never justifies skipping its own computation."""
    worlds = len(niter)
    if (
        niter.shape != (worlds, 81)
        or niter.dtype != np.int32
        or np.any((niter < 1) | (niter > LIMIT))
        or gates.shape != (worlds, 81, LIMIT, len(DECISIONS))
        or not np.isfinite(gates).all()
        or gates.dtype != np.float32
    ):
        raise ValueError("invalid Newton history")
    layer = np.arange(LIMIT)
    active = layer < niter[..., None]
    last = layer == niter[..., None] - 1
    if gates[~active].any():
        raise ValueError("stale iteration after termination")
    scale, tol, alpha, improvement, dot, dec, skip, factored, done, check, direct = (
        gates[active].T
    )
    if not (
        np.all(scale > 0)
        and np.all(tol == np.float32(1e-6))
        and np.all(dot >= 0)
        and np.all(check >= 0)
        and np.isin([skip, factored, done], [0, 1]).all()
    ):
        raise ValueError("incorrect stopping inputs")
    # The recorded sum of squares uses native float32 reduction order.
    # Independently recompute the gradient from Ma, smooth and constraint
    # forces on the device with a double-precision norm accumulation.
    np.testing.assert_allclose(dot, check, rtol=2e-5, atol=1e-30)
    np.testing.assert_allclose(
        dec[factored == 1], direct[factored == 1], rtol=2e-5, atol=1e-25
    )
    if np.any(direct[factored == 0]):
        raise ValueError("decrement without factorization")
    reduce = scale * improvement
    no_step = alpha == 0
    improved = (reduce > 0) & (reduce < tol)
    small = scale * np.sqrt(dot) < tol
    early = no_step | improved | small
    # A skipped direction has no independent decrement. In particular,
    # the 4.1 initializer's zero decrement cannot be used as a witness.
    expected = early | ((~early) & (scale * np.float32(0.5) * dec < tol))
    if not (np.array_equal(skip, early) and np.array_equal(factored, ~early)):
        raise ValueError("unjustified factorization skip")
    if not (np.array_equal(done, expected) and np.array_equal(done, last[active])):
        raise ValueError("inconsistent Newton termination")
    return {
        "iterations": int(active.sum()),
        "integrations": worlds * 80,
        "observation_forwards": worlds,
        "skipped": int(early.sum()),
        "alpha_stops": int(no_step.sum()),
        "improvement_stops": int((~no_step & improved).sum()),
        "gradient_stops": int((~no_step & ~improved & small).sum()),
        "decrement_stops": int((~early & expected).sum()),
        "max_iterations": int(niter.max()),
    }


def linear(upper, rhs, direction):
    """Compare H p = -g to an independent NumPy float64 direct solve."""
    count = len(upper)
    if (
        count == 0
        or upper.shape != (count, DIM * (DIM + 1) // 2)
        or rhs.shape != (count, DIM, 4)
        or direction.shape != (count, DIM)
        or not all(
            a.dtype == np.float32 and np.isfinite(a).all()
            for a in (upper, rhs, direction)
        )
    ):
        raise ValueError("invalid live linear system")
    ma, smooth, constraint, gradient = np.moveaxis(rhs, -1, 0)
    np.testing.assert_allclose(
        gradient, ma - smooth - constraint, atol=1e-25, rtol=1e-6
    )
    i, j = np.triu_indices(DIM)
    h = np.empty((DIM, DIM), dtype=float)
    errors = []
    for values, g, p in zip(
        upper, gradient.astype(float), direction.astype(float), strict=True
    ):
        h[i, j] = values
        h[j, i] = values
        np.linalg.cholesky(h)  # require positive-definite curvature
        exact = np.linalg.solve(h, -g)
        residual = h @ p + g
        norm = np.linalg.norm
        # Report both ordinary relative residual and a normwise backward
        # error so high condition numbers cannot be hidden by normalization.
        denominator = norm(h, np.inf) * norm(p, np.inf) + norm(g, np.inf)
        errors.append(
            (
                norm(residual) / max(norm(g), 1e-30),
                norm(residual, np.inf) / max(denominator, 1e-30),
                norm(p - exact) / max(norm(exact), 1e-30),
            )
        )
    errors = np.array(errors)
    if not np.isfinite(errors).all() or np.any(errors[:, 1] >= 1e-5):
        raise ValueError("failed live Newton backward error")
    return {
        "checked": count,
        "max_relative_residual": float(errors[:, 0].max()),
        "max_backward_error": float(errors[:, 1].max()),
        "max_relative_direction_error": float(errors[:, 2].max()),
    }


def audit(sample):
    if set(sample) != set(KEYS) or len(sample["niter"]) != len(STAGES):
        raise ValueError("incomplete live-system data")
    gates = sample["gates"]
    result = stopping(sample["niter"], gates)
    expected = [
        (w, tick, k)
        for w in range(len(STAGES))
        for tick in TICKS
        for k in range(SLOTS)
        if k == 0 or gates[w, tick, k - 1, 7] == 1
    ]
    if sample["systems"].dtype != np.int32 or not np.array_equal(
        sample["systems"], expected
    ):
        raise ValueError("missing direction or wrong world index")
    if len(sample["upper"]) != len(expected):
        raise ValueError("incomplete live-system matrices")
    result.update(linear(sample["upper"], sample["rhs"], sample["direction"]))
    result.update(reconstruct(sample, TICKS, DIM))
    return result


def load_report(path, arrays):
    import json

    doc = json.loads(path.read_bytes())
    file = path.with_suffix(".npz")
    if digest(file) != doc["samples_sha256"]:
        raise ValueError("invalid system sample byte hash")
    prefix = f"systems_{doc['preset']}_"
    with np.load(file, allow_pickle=False) as z:
        if set(z.files) != set(KEYS) or any(prefix + k in arrays for k in KEYS):
            raise ValueError("duplicated or incomplete system evidence")
        for k in KEYS:
            arrays[prefix + k] = z[k]
    return doc


def verify_report(doc, arrays):
    checksums, commands = inputs()
    if (
        doc["versions"]["runtime"] != "4.1.0"
        or doc["versions"]["mjwarp"] != "4.1.0"
        or doc["stages"] != list(STAGES)
        or doc["starts"] != checksums
        or doc["commands"] != sha256(commands.tobytes()).hexdigest()
        or doc["fields"] != list(DECISIONS)
        or doc["row_fields"] != list(COLUMNS)
        or doc["ticks"] != list(TICKS)
        or doc["boundary_structure"]["plan_verified"] is not True
    ):
        raise ValueError("changed live-system probe")
    prefix = f"systems_{doc['preset']}_"
    actual = audit({k: arrays[prefix + k] for k in KEYS})
    for name, value in actual.items():
        if isinstance(value, float):
            np.testing.assert_allclose(
                value, doc["metrics"][name], atol=1e-12, rtol=1e-6
            )
        elif doc["metrics"][name] != value:
            raise ValueError(f"invalid Newton metric {name}")

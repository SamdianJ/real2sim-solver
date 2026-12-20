"""Independent float64 reconstruction of sampled C10 Newton equations.

This module consumes the physical row data, not the sparse GPU assembly
plan. C10 has scalar loss rows and three-dimensional elliptic contacts.
For a sliding contact the potential in the middle region is
D0 / (2 (1 + mu**2)) * (r_n - ||F r_t||)**2, where F contains the
two material friction coefficients and mu includes the impedance ratio.
"""

import numpy as np

# mjtConstraintState and mjtConstraint, pinned to MuJoCo 4.1.
FREE, QUADRATIC, NEGATIVE, POSITIVE, CONE = range(5)
EQUALITY, DOF, TENDON, JOINT_LIMIT, TENDON_LIMIT, NORMAL, PYRAMID, ELLIPSE = range(8)
COLUMNS = (
    "type",
    "state",
    "D",
    "Jaref",
    "force",
    "aref",
    "frictionloss",
    "coefficient1",
    "coefficient2",
    "inverse_sqrt_impratio",
    "normal_row",
)


def curvature(rows, jac):
    """Form force and C J without borrowing the solver's block decomposition."""
    kind, state, weight, residual, _, _, loss, a, b, scale, first = rows.T
    if not (
        np.isin(kind, [EQUALITY, DOF, JOINT_LIMIT, TENDON_LIMIT, NORMAL, ELLIPSE]).all()
        and np.isin(state, [FREE, QUADRATIC, NEGATIVE, POSITIVE, CONE]).all()
        and np.all(weight > 0)
        and np.all(state[kind == EQUALITY] == QUADRATIC)
        and np.all((state == CONE) <= (kind == ELLIPSE))
        and np.all(np.isin(state, [NEGATIVE, POSITIVE]) <= (kind == DOF))
        and np.all(loss[kind == DOF] > 0)
        and np.all((kind != DOF) | (state != FREE))
    ):
        raise ValueError("unexpected constraint state or type")
    diagonal = (state == QUADRATIC) * weight
    force = -diagonal * residual
    force[state == NEGATIVE] = loss[state == NEGATIVE]
    force[state == POSITIVE] = -loss[state == POSITIVE]
    projected = diagonal[:, None] * jac
    contact = np.flatnonzero(kind == ELLIPSE)
    if len(contact) % 3:
        raise ValueError("split elliptic contact")
    groups = contact.reshape(-1, 3)
    head = contact[::3]
    if not (
        np.all(groups == head[:, None] + np.arange(3))
        and np.all(first[groups] == head[:, None])
        and np.all(state[groups] == state[head, None])
        and np.all(a[contact] > 0)
        and np.all(b[contact] > 0)
        and np.all(scale[contact] > 0)
        and np.all(rows[groups, 7:10] == rows[head, None, 7:10])
    ):
        raise ValueError("invalid elliptic row grouping")
    sliding = groups[state[head] == CONE]
    if not len(sliding):
        return force, projected, 0
    head = sliding[:, 0]
    friction = np.column_stack((a[head], b[head]))
    mu = a[head] * scale[head]
    u = friction * residual[sliding[:, 1:]]
    norm = np.linalg.norm(u, axis=1)
    if np.any(norm <= 0):
        raise ValueError("zero tangent in cone middle region")
    normal = residual[head]
    stiffness = weight[head] / (1.0 + mu**2)
    # Derivatives of distance r_n - ||F r_t|| in unscaled row coordinates.
    tangent = friction * u / norm[:, None]
    grad = np.column_stack((np.ones(len(head)), -tangent))
    delta = normal - norm
    force[sliding] = -(stiffness * delta)[:, None] * grad
    h = grad[:, :, None] * grad[:, None, :]
    diag = np.eye(2) * friction[:, :, None] ** 2
    curve = diag - tangent[:, :, None] * tangent[:, None, :]
    h[:, 1:, 1:] -= (delta / norm)[:, None, None] * curve
    projected[sliding] = (stiffness[:, None, None] * h) @ jac[sliding]
    return force, projected, len(head)


def _ratio(result, expected, bound):
    """Normwise roundoff relative to the largest absolute work sum."""
    error = np.max(np.abs(result - expected))
    return float(error / max(np.max(bound), 1e-30))


def reconstruct(sample, ticks, dim):
    order = sample["systems"]
    upper, rhs = sample["upper"], sample["rhs"]
    mass, jac = sample["mass"], sample["jac"]
    nefc, rows, accel = sample["nefc"], sample["rows"], sample["acceleration"]
    worlds = len(sample["niter"])
    batch = worlds * len(ticks)
    if (
        nefc.shape != (batch,)
        or nefc.dtype != np.int32
        or not np.all((0 < nefc) & (nefc <= 1280))
        or mass.shape != (batch, dim * (dim + 1) // 2)
        or jac.shape != (batch, nefc.max(), dim)
        or rows.shape != (len(order), nefc.max(), len(COLUMNS))
        or accel.shape != (len(order), dim)
        or not all(
            v.dtype == np.float32 and np.isfinite(v).all()
            for v in (mass, jac, rows, accel)
        )
    ):
        raise ValueError("invalid assembly sample")
    peaks = {}
    cone_count = row_count = 0
    i, j = np.triu_indices(dim)
    m = np.empty((dim, dim), dtype=np.float64)
    for k, (world, tick, _) in enumerate(order):
        index = int(world) * len(ticks) + ticks.index(tick)
        n = nefc[index]
        if rows[k, n:].any() or jac[index, n:].any():
            raise ValueError("unexpected rows after nefc")
        J = jac[index, :n].astype(float)
        data = rows[k, :n].astype(float)
        m[i, j] = m[j, i] = mass[index]
        np.linalg.cholesky(m)
        qacc = accel[k].astype(float)
        ma, _, constraint, _ = rhs[k].astype(float).T
        force, cj, count = curvature(data, J)
        cone_count += count
        row_count += int(n)
        h = m + J.T @ cj
        reconstructed = J.T @ data[:, 4]
        # Include all rows, including scalar friction, inactive rows and
        # cross-tree contact blocks. Bound cancellation in the reductions.
        entries = {
            "hessian": _ratio(upper[k], h[i, j], abs(m) + abs(J).T @ abs(cj)),
            "projection": _ratio(constraint, reconstructed, abs(J).T @ abs(data[:, 4])),
            "row_force": _ratio(data[:, 4], force, abs(force)),
            "inertia": _ratio(ma, m @ qacc, abs(m) @ abs(qacc)),
            "row_accel": _ratio(
                data[:, 3], J @ qacc - data[:, 5], abs(J) @ abs(qacc) + abs(data[:, 5])
            ),
        }
        for field, value in entries.items():
            if not np.isfinite(value) or value > 256 * np.finfo(np.float32).eps:
                raise ValueError(
                    f"Newton assembly {field} disagrees at {world}/{tick}/{k}: {value}"
                )
            name = f"max_{field}_scaled_error"
            peaks[name] = max(peaks.get(name, 0.0), value)
    return {"constraint_rows": row_count, "sliding_blocks": cone_count, **peaks}

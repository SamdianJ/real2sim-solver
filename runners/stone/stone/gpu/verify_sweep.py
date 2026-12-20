"""Near-touching mesh stress test. Poses only, before contact clipping.

Perturb the three archived insertions using a fixed seed and retain *every*
native depth and *every* contradiction. Recreate the generator and check the
returned positions, normals and witness displacements on CPU. These are
synthetic samples, not additional RL trajectories or measurements of paper.
"""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from ..config import Task
from ..env import PackingEnv
from ..v41 import digest
from .geometry import headless
from .stats import write
from .verify_depth import ROOT, samples
from .verify_frames import cpu_pair, separating_axis, vertices

BATCH = 2048
SEED = 686
FIELDS = ("depth", "indices", "old", "new", "old_flags", "new_flags")


def perturb(m, d, ids, repeats):
    rng = np.random.default_rng(SEED)
    for case, q, _, _ in samples():
        g, h = (int(np.flatnonzero(ids == k).item()) for k in case["pair"])
        gap, normal, _ = cpu_pair(m, d, q, g, h)
        x = d.geom_xpos[[g, h]].copy()
        quat = Rotation.from_matrix(d.geom_xmat[[g, h]].reshape(2, 3, 3)).as_quat(
            scalar_first=True
        )
        for k in range(repeats):
            target = rng.uniform(-6e-6, 1e-6, BATCH)
            p = np.broadcast_to(x, (BATCH, 2, 3)).astype(np.float32)
            r = np.broadcast_to(quat, (BATCH, 2, 4)).astype(np.float32)
            p[:, 1] = x[1] + (target[:, None] - gap) * normal
            if k % 5:
                std = 10.0 ** (k % 5 - 9)
                p[:, 1] += rng.normal(0, std, (BATCH, 3))
                delta = r[:, 1] + rng.normal(0, std * 10, (BATCH, 4))
                r[:, 1] = delta / np.linalg.norm(delta, axis=1)[:, None]
            yield g, h, p, r


def capture(device, repeats, full_sat):
    import mujoco_warp as mw
    import warp as wp

    from .bridge import require_cuda
    from .mesh_probe import probe

    wp.config.log_level = wp.LOG_WARNING
    if device != "cpu":
        require_cuda(device)
    record = {k: [] for k in FIELDS}
    with wp.ScopedDevice(device), PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        model = mw.put_model(m)
        for i, (g, h, p, r) in enumerate(perturb(m, d, ids, repeats)):
            x = np.zeros((BATCH, m.ngeom, 3), np.float32)
            rotation = np.zeros((BATCH, m.ngeom, 4), np.float32)
            x[:, [g, h]] = p
            rotation[:, [g, h]] = r
            pairs = np.tile(np.int32([g, h]), (BATCH, 1))
            old, f = probe(m, model, pairs, x, rotation, False, full_sat)
            new, t = probe(m, model, pairs, x, rotation, True, full_sat)
            np.testing.assert_array_equal(old[:, :3], new[:, :3])
            select = np.flatnonzero(old[:, 1])
            if not all(np.isfinite(a).all() for a in (old, new)) or (
                (f[:, 0] & ~8192).any()
                or (t[:, 0] & ~8192).any()
                or (f[old[:, 1] == 0] != 0).any()
                or (t[old[:, 1] == 0] != 0).any()
            ):
                raise ValueError("invalid device sample")
            record["depth"].append(old[:, 0])
            record["indices"].append(i * BATCH + select)
            for key, a in zip(FIELDS[2:], [old, new, f, t], strict=True):
                record[key].append(a[select])
    return {k: np.concatenate(v) for k, v in record.items()}


def run(
    folder,
    device="cpu",
    repeats=32,
    *,
    full_sat=False,
    baseline=None,
    compare_screen=False,
):
    from .bridge import versions

    if repeats < 1 or ((baseline is not None or compare_screen) and not full_sat):
        raise ValueError("positive repeat count and full SAT for comparisons required")
    if baseline is not None and compare_screen:
        raise ValueError("choose either an archived or a fresh screen")
    folder.mkdir(parents=True, exist_ok=False)
    if compare_screen:
        baseline = folder / "screen.npz"
        np.savez_compressed(baseline, **capture(device, repeats, False))
    arrays = capture(device, repeats, full_sat)
    if baseline is not None:
        arrays["baseline"] = np.frombuffer(baseline.read_bytes(), dtype=np.uint8)
    np.savez_compressed(folder / "trace.npz", **arrays)
    meta = {
        "schema": "C10/MeshSweep-2" if full_sat else "C10/MeshSweep-1",
        "device": device,
        "versions": versions(),
        "repeats": repeats,
        "seed": SEED,
        "input_sha256": digest(ROOT / "cases.npz"),
        "trace_sha256": digest(folder / "trace.npz"),
    }
    if baseline is not None:
        meta["baseline_sha256"] = digest(baseline)
    meta["result"] = check(meta, arrays)
    write(folder / "result.json", meta)
    print(meta["result"], flush=True)


def _untouched(m, d, g, h, positions, quats, depths, selected):
    """Check *all* deep results which bypassed the retry.

    For these pairs no device matrices were saved. Rebuild the transforms
    from the actual float32 inputs, using a double precision quaternion
    normalization and a separating-axis search independent of the device.
    """
    rows = np.flatnonzero(depths < -128e-6)
    kept = np.setdiff1d(rows, selected, assume_unique=True)
    worst = 0.0
    for j in kept:
        d.geom_xpos[[g, h]] = positions[j]
        d.geom_xmat[[g, h]] = (
            Rotation.from_quat(quats[j], scalar_first=True).as_matrix().reshape(2, 9)
        )
        gap, _ = separating_axis(m, d, g, h)
        error = abs(gap - float(depths[j]))
        if gap >= 0 or error > 4 * m.opt.ccd_tolerance:
            raise ValueError("unexamined deep contact disagrees with input geometry")
        worst = max(worst, error)
    return len(kept), worst


def _misses(meta, arrays):
    """Preserve the failed quick-screen trace and compare on the exact same inputs.

    The old run cannot qualify on its own. Every row it did select must be
    identical under exhaustive screening. Every extra row is audited below.
    """
    if "baseline_sha256" not in meta:
        if "baseline" in arrays:
            raise ValueError("unidentified reference sweep")
        return None
    raw = arrays["baseline"]
    if (
        meta["schema"] != "C10/MeshSweep-2"
        or raw.dtype != np.uint8
        or raw.ndim != 1
        or sha256(raw).hexdigest() != meta["baseline_sha256"]
    ):
        raise ValueError("incorrect reference sweep")
    with np.load(BytesIO(raw.tobytes()), allow_pickle=False) as baseline:
        if set(baseline.files) != set(FIELDS):
            raise ValueError("unexpected reference sweep fields")
        np.testing.assert_array_equal(baseline["depth"], arrays["depth"])
        prior = baseline["indices"]
        if prior.dtype.kind != "i" or prior.ndim != 1 or (np.diff(prior) <= 0).any():
            raise ValueError("unordered reference sweep")
        use = np.isin(arrays["indices"], prior)
        np.testing.assert_array_equal(arrays["indices"][use], prior)
        for k in FIELDS[2:]:
            np.testing.assert_array_equal(arrays[k][use], baseline[k])
        return ~use


def check(meta, arrays):
    count = meta["repeats"] * BATCH * len(list(samples()))
    depth, indices, old, new, flags, after = (arrays[k] for k in FIELDS)
    n = len(indices)
    if (
        meta["schema"] not in ("C10/MeshSweep-1", "C10/MeshSweep-2")
        or meta["seed"] != SEED
        or meta["input_sha256"] != digest(ROOT / "cases.npz")
        or meta["versions"]["mjwarp"] != "4.1.0"
        or count < 1
        or depth.shape != (count,)
        or depth.dtype != np.float32
        or not 0 < n <= count
        or indices.shape != (n,)
        or indices.dtype.kind != "i"
        or indices[0] < 0
        or indices[-1] >= count
        or np.any(np.diff(indices) <= 0)
        or not np.isfinite(depth).all()
        or (depth[indices] >= -128e-6).any()
    ):
        raise ValueError("invalid mesh perturbation trace")
    missed = _misses(meta, arrays)
    metrics = {}
    if missed is not None:
        metrics["screen"] = {
            "selected": int((~missed).sum()),
            "missed": int(missed.sum()),
            "missed_indices": indices[missed].tolist(),
            "native_gap_m": depth[indices[missed]].tolist(),
            "corrected_gap_m": new[missed, 3].tolist(),
            "input_gap_m": [],
            "rejected": int((after[missed, 0] != 0).sum()),
        }
    for key, data, bits in (("checked", old, flags), ("precise", new, after)):
        if (
            data.shape != (n, 36)
            or bits.shape != (n, 3)
            or data.dtype != np.float32
            or bits.dtype != np.int32
            or not np.isfinite(data).all()
            or not np.isin(bits[:, 0], [0, 8192]).all()
            or bits[:, 1].any()
            or not np.array_equal(bits[:, 2], bits[:, 0] == 0)
        ):
            raise ValueError("incorrect retry counters")
        np.testing.assert_array_equal(depth[indices], data[:, 0])
        np.testing.assert_array_equal(data[:, 1], 1)
        np.testing.assert_array_equal(old[:, 2], data[:, 2])
        np.testing.assert_array_equal(old[:, 6:9], data[:, 6:9])
        np.testing.assert_array_equal(old[:, 15:], data[:, 15:])
        bad = bits[:, 0] != 0
        if (data[bad, 4] != -1).any() or (data[bad, 3] != data[bad, 0]).any():
            raise ValueError("rejected witness should retain depth and block clipping")
        hit = data[~bad].astype(float)
        threshold = 1e-6 if key == "checked" else 0.0
        gap, dist = hit[:, 2], hit[:, 3]
        limit = np.full(len(hit), 1e-6) if threshold else np.minimum(1e-6, -0.1 * gap)
        normal = hit[:, 6:9]
        diff = hit[:, 9:12] - hit[:, 12:15]
        length = np.linalg.norm(diff, axis=1)
        dot = np.sum(diff * normal, axis=1) / np.maximum(length, 1e-30)
        delta = np.linalg.norm(diff + gap[:, None] * normal, axis=1)
        if (
            (gap >= -threshold).any()
            or (dist >= -threshold).any()
            or (hit[:, 4] < 0).any()
            or not (hit[:, 5] == 1).all()
            or (abs(dist - gap) > limit + 1e-12).any()
            or (delta > limit + 1e-12).any()
            or (dot <= 0.99).any()
            or (gap - hit[:, 0] <= 4e-6).any()
        ):
            raise ValueError("unconfirmed EPA replacement")
        metrics[key] = {
            "rejected": int(bad.sum()),
            "replaced": len(hit),
            "replaced_submicron": int((gap >= -1e-6).sum()),
            "rejected_separated": int((bad & (data[:, 2] >= 0)).sum()),
            "max_depth_error_m": float(abs(dist - gap).max(initial=0)),
            "max_witness_error_m": float(delta.max(initial=0)),
            "min_dot": float(dot.min(initial=1.0)),
        }
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        highest = 0.0
        untouched = 0
        untouched_error = 0.0
        for i, (g, h, p, r) in enumerate(perturb(m, d, ids, meta["repeats"])):
            start, end = np.searchsorted(indices, [i * BATCH, (i + 1) * BATCH])
            ix = indices[start:end] - i * BATCH
            kept, error = _untouched(
                m, d, g, h, p, r, depth[i * BATCH : (i + 1) * BATCH], ix
            )
            untouched += kept
            untouched_error = max(untouched_error, error)
            rows = new[start:end].astype(float)
            if not len(ix):
                continue
            np.testing.assert_array_equal(p[ix, 1] - p[ix, 0], rows[:, 15:18])
            expected = Rotation.from_quat(
                r[ix].reshape(-1, 4), scalar_first=True
            ).as_matrix()
            np.testing.assert_allclose(
                expected, rows[:, 18:].reshape(-1, 3, 3), atol=4e-7
            )
            # Independent double-precision projections over all chords
            # on identical device transforms, including rejected pairs.
            for j, row in enumerate(rows):
                if missed is not None and missed[start + j]:
                    d.geom_xpos[[g, h]] = p[ix[j]]
                    d.geom_xmat[[g, h]] = expected[2 * j : 2 * j + 2].reshape(2, 9)
                    original_gap, _ = separating_axis(m, d, g, h)
                    if abs(original_gap - row[0]) <= 4 * m.opt.ccd_tolerance:
                        raise ValueError("unsubstantiated screen miss")
                    metrics["screen"]["input_gap_m"].append(float(original_gap))
                d.geom_xpos[g] = 0
                d.geom_xpos[h] = row[15:18]
                d.geom_xmat[[g, h]] = row[18:].reshape(2, 9)
                observed, axis = separating_axis(m, d, g, h)
                highest = max(highest, abs(observed - row[2]))
                if abs(observed - row[2]) > 5e-9 or np.dot(axis, row[6:9]) < 0.99:
                    raise ValueError("independent axis or depth mismatch")
                if after[start + j, 0]:
                    continue
                for geom, point in ((g, row[9:12]), (h, row[12:15])):
                    v, directions = vertices(m, d, geom)
                    plane = directions @ point - (v @ directions.T).max(axis=0)
                    if abs(plane.max()) > 2e-6:
                        raise ValueError("witness is not on mesh")
    return {
        "queries": count,
        "deep": int((depth < -128e-6).sum()),
        "contradictions": n,
        "untouched_deep": untouched,
        "max_untouched_error_m": untouched_error,
        "submicron": int(((new[:, 2] < 0) & (new[:, 2] >= -1e-6)).sum()),
        "max_sat_delta_m": highest,
        "resolved_rejections": int(((flags[:, 0] != 0) & (after[:, 0] == 0)).sum()),
        "new_rejections": int(((flags[:, 0] == 0) & (after[:, 0] != 0)).sum()),
        **metrics,
    }


def verify(meta, payload):
    """Audit the original compressed trial byte for byte before rechecking."""
    if (
        payload.dtype != np.uint8
        or payload.ndim != 1
        or sha256(payload).hexdigest() != meta["trace_sha256"]
    ):
        raise ValueError("different perturbation trace")
    with np.load(BytesIO(payload.tobytes()), allow_pickle=False) as z:
        actual = check(meta, z)

    def compare(expected, measured):
        if expected.keys() != measured.keys():
            raise ValueError("perturbation metrics missing")
        for name, value in measured.items():
            if isinstance(value, dict):
                compare(expected[name], value)
            else:
                np.testing.assert_allclose(
                    expected[name], value, atol=1e-12, rtol=1e-10
                )

    compare(meta["result"], actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--repeats", type=int, default=32)
    parser.add_argument("--full-sat", action="store_true")
    parser.add_argument(
        "--compare-screen",
        action="store_true",
        help="also record the historical two-axis screen as a negative control",
    )
    parser.add_argument(
        "--baseline", type=Path, help="two-axis trace.npz on identical inputs"
    )
    args = parser.parse_args()
    run(
        args.out,
        args.device,
        args.repeats,
        full_sat=args.full_sat,
        baseline=args.baseline,
        compare_screen=args.compare_screen,
    )

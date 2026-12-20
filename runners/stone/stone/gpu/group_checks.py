"""CPU-only checks of GPU work order, Cholesky and contact telemetry."""

from hashlib import sha256

import numpy as np

from ..config import Task
from ..env import PackingEnv
from ..paper_stages import NAMES, STARTS, load_start
from ..v41 import digest

GROUP_STAGES = ("pick2", "insert", "mixed")
SOLVE_STAGES = ("draw", "unfold", "pick1", "insert", "withdraw")


def row_key(preset, row):
    return f"grouping_{preset}_{row['worlds']}_{row['stage']}_"


def include_samples(record, file, arrays):
    if "grouping_samples_sha256" not in record:
        return
    file = file.with_suffix(".npz")
    if digest(file) != record["grouping_samples_sha256"]:
        raise ValueError("wrong grouping samples")
    with np.load(file, allow_pickle=False) as z:
        keys = {
            row_key(record["preset"], r) + name
            for r in record["pair_grouping"]
            for name in ("pairs", "contacts")
        }
        if keys != set(z.files) or keys.intersection(arrays):
            raise ValueError("incomplete or repeated grouping samples")
        arrays.update({k: z[k] for k in keys})


def _check_solve(report):
    directions = report["directions"]
    if not {"ScheduledSolve", "OneWorker"}.issubset(directions):
        raise ValueError("missing scheduled solver check")
    for row in directions.values():
        err = np.array([*row["relative_residual"], row["max_error"]])
        if (
            len(row["groups"]) != 10
            or err.shape != (10,)
            or not np.all((err >= 0) & (err < 1e-5))
        ):
            raise ValueError("failed independent linear system check")
    if report["worlds"] != 2 or set(report["scenes"]) != set(SOLVE_STAGES):
        raise ValueError("missing solve stage")
    for stage, rows in report["scenes"].items():
        start = STARTS["success"][stage]
        if [v["control_step"] for v in rows] != list(range(start + 1, start + 7)):
            raise ValueError("incomplete solver comparison")
        for v in rows:
            if (
                v["plan_verified"] is not True
                or v["inertia_exact"] is not True
                or v["contacts_exact"] <= 0
                or not 0 <= v["inertia_relative_residual"] < 1e-5
                or v["inertia_relative_delta"] != 0
                or not 0 <= v["max_abs_Jt_force_delta"] < 1e-4
            ):
                raise ValueError("invalid solve or contact comparison")
            edges = np.asarray(v["structural_edges"])
            writes = np.asarray(v["upper_blocks"])
            if (
                edges.shape != (2,)
                or writes.shape != (2,)
                or not np.all((edges >= 0) & (edges <= writes) & (writes <= 253))
            ):
                raise ValueError("invalid Schur fill count")


def _check_rows(record, samples, preset, ngeom):
    n = record["worlds"]
    prefix = row_key(preset, record)
    for field, count, width, dtype in (
        ("pairs", "candidates", 5, np.int32),
        ("contacts", "contacts", 34, np.float64),
    ):
        k = prefix + field
        if k not in samples:
            raise ValueError("missing grouping samples")
        rows = samples[k]
        checksum = sha256(rows.tobytes()).hexdigest()
        if (
            rows.shape != (record[count], width)
            or rows.dtype != dtype
            or not np.isfinite(rows).all()
            or record[field + "_sha256"] != checksum
            or record["native_" + field + "_sha256"] != checksum
        ):
            raise ValueError("grouping changed the native multiset")
        ids = rows[:, :3].astype(np.int64)
        if (
            not np.array_equal(ids, rows[:, :3])
            or not np.array_equal(np.unique(ids[:, 0]), np.arange(n))
            or not np.all((ids[:, 1:] >= 0) & (ids[:, 1:] < ngeom))
            or (ids[:, 1] == ids[:, 2]).any()
            or not np.array_equal(rows[np.lexsort(rows.T[::-1])], rows)
        ):
            raise ValueError("unexpected world, geometry or contact order")
        # Each contact must map to one candidate in its own world. Do not
        # assume a fixed number of contacts per convex clipping polygon.
        a, b = np.sort(ids[:, 1:], axis=1).T
        keys = (ids[:, 0] * ngeom + a) * ngeom + b
        if field == "pairs":
            candidates = np.unique(keys)
        elif not np.isin(keys, candidates).all():
            raise ValueError("contact missing its candidate pair")


def verify_grouping(report, samples=None):
    preset = report["preset"]
    rows = report.get("pair_grouping", [])
    if (
        preset
        not in (
            "cohort64",
            "grouped",
            "precise_grouped",
            "sat_grouped",
            "sat_axis_grouped",
            "sat_bidir_grouped",
        )
        and not rows
    ):
        return
    expected = {(n, k) for n in (33, 64) for k in GROUP_STAGES}
    if (
        len(rows) != len(expected)
        or {(r["worlds"], r["stage"]) for r in rows} != expected
    ):
        raise ValueError("missing grouping case")
    _check_solve(report)
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        ngeom = int(
            np.count_nonzero(env.model.geom_contype | env.model.geom_conaffinity)
        )
        # The folded start includes the initial settling interval.
        poses = [env.data.qpos.copy()]
        for stage in NAMES:
            load_start(stage).restore(env)
            poses.append(env.data.qpos.copy())
    starts = np.asarray(poses, np.float32)
    for row in rows:
        n, stage = row["worlds"], row["stage"]
        selection = (
            np.arange(n) % len(starts)
            if stage == "mixed"
            else np.full(n, list(NAMES).index(stage) + 1)
        )
        q = starts[selection]
        if (
            row["tile"] != 32
            or row["candidates"] < n
            or row["contacts"] < n
            or row["qpos_sha256"] != sha256(q.tobytes()).hexdigest()
        ):
            raise ValueError("incorrect grouping initial state or size")
        if samples is not None:
            _check_rows(row, samples, preset, ngeom)

"""Re-evaluate rejected contact searches at the pose captured before reset.

A fresh launch must first reproduce the same fault. Test the new search
and signed translations in the full scene. Distinguish a single EPA witness
from the clipped contact rows. No post-fault rollout is inferred.
"""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation

from ..config import Task
from ..env import PackingEnv
from .geometry import headless
from .incidents import compare_audit, unpack
from .record import NQ
from .stats import write
from .verify_depth import controls, measure
from .verify_frames import (
    FrozenScene,
    check_additions,
    check_replacements,
    cpu_pair,
    separating_axis,
    support_errors,
    vertices,
)
from .verify_rejected import include, key, read_snapshot


def _reversed(raw, contacts):
    """Find the fault using the entire tape, without a hardcoded tick or ID."""
    found = []
    count = 0
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d = env.model, env.data
        for tick, frame in enumerate(contacts):
            q = raw["state"][tick - 1, :NQ] if tick else raw["prior"]
            d.qpos[:] = q
            mj.mj_normalizeQuat(m, d.qpos)
            mj.mj_fwdPosition(m, d)
            rows = frame[: raw["stats"][tick, 4]]
            g, h = rows[:, :2].astype(int).T
            candidates = (
                (m.geom_type[g] == mj.mjtGeom.mjGEOM_BOX)
                & (m.geom_type[h] == mj.mjtGeom.mjGEOM_MESH)
                & (((d.geom_xpos[h] - d.geom_xpos[g]) * rows[:, 7:10]).sum(axis=1) < 0)
            )
            for i, j in np.unique(rows[candidates, :2].astype(int), axis=0):
                if m.mesh_vertnum[m.geom_dataid[j]] > 24:
                    continue
                count += 1
                gap, axis = separating_axis(m, d, i, j)
                pair = rows[(g == i) & (h == j)]
                dot = pair[:, 7:10] @ axis
                if gap < -m.opt.ccd_tolerance and dot.max() < -0.99:
                    found.append((tick, pair[pair[:, 2].argmin()], float(dot.max())))
    if len(found) != 1:
        raise ValueError("expected one independently confirmed reversed contact")
    tick, hit, dot = found[0]
    return (
        tick,
        hit,
        {
            "rejected_dot": dot,
            "pairs_checked": count,
            "rejected_frame": hit[7:16].tolist(),
        },
    )


def _depth_fault(q, current):
    """Find the unique contradictory mesh pair, even if it is not deepest."""
    candidates = []
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d = env.model, env.data
        tol = m.opt.ccd_tolerance
        deep = current[current[:, 2] < -128 * tol]
        for g, h in np.unique(deep[:, :2].astype(int), axis=0):
            if not m.geom_type[g] == m.geom_type[h] == mj.mjtGeom.mjGEOM_MESH:
                continue
            pair = deep[(deep[:, 0] == g) & (deep[:, 1] == h)]
            hit = pair[pair[:, 2].argmin()]
            gap, _, distance = cpu_pair(m, d, q, g, h)
            if abs(gap - distance) <= 2e-6 and abs(gap - hit[2]) > 4 * tol:
                candidates.append((hit, "depth" if gap > hit[2] else "shallow"))
    if len(candidates) != 1:
        raise ValueError("ambiguous mesh discrepancy in captured frame")
    return candidates[0]


def sample(meta, arrays, index=0):
    if not 0 <= index < len(meta["records"]):
        raise ValueError("no captured fault at selected index")
    event = meta["records"][index]
    raw = read_snapshot(arrays[key(meta["group"], event)], event)
    first = np.flatnonzero(raw["stats"][:, 0])
    rows = unpack(raw["stats"], raw["contact"])
    if event["flags"] == 1 << 22 and not len(first):
        tick, hit, diagnostic = _reversed(raw, rows)
        kind, flag = "orientation", 8
    elif len(first) and raw["stats"][first[0], 0] == 8192 and event["flags"] & 8192:
        tick = int(first[0])
        current = rows[tick, : raw["stats"][tick, 4]]
        q = raw["state"][tick - 1, :NQ] if tick else raw["prior"]
        hit, kind = _depth_fault(q, current)
        flag, diagnostic = 8192, {}
    else:
        raise ValueError("expected an isolated mesh depth or frame error")
    q = raw["state"][tick - 1, :NQ] if tick else raw["prior"]
    source = {
        "group": meta["group"],
        "preset": meta["preset"],
        "sha256": event["sha256"],
        "step": event["step"],
        "world": event["world"],
        "tick": tick,
        "pair": hit[:2].astype(int).tolist(),
        "depth_m": float(hit[2]),
        "normal_N": float(hit[4]),
        "kind": kind,
        "flag": flag,
        "rollout_flags": event["flags"],
        **diagnostic,
    }
    if len(meta["records"]) > 1:
        source["index"] = index
    return source, q


def poses(m, d, ids, source, q):
    g, h = (int(np.flatnonzero(ids == k).item()) for k in source["pair"])
    gap, axis, distance = cpu_pair(m, d, q, g, h)
    if max(gap, distance) >= 0 or abs(gap - distance) > 2e-6:
        raise ValueError("unconfirmed captured overlap")
    delta = gap - source["depth_m"]
    if source["kind"] == "depth":
        if delta <= 4 * m.opt.ccd_tolerance:
            raise ValueError("no depth error at captured frame")
        targets = controls("sat")
    elif source["kind"] == "shallow":
        if -delta <= 4 * m.opt.ccd_tolerance:
            raise ValueError("no underestimate at captured frame")
        targets = tuple(t for t in controls("checked") if abs(t) <= 128)
    else:
        if abs(delta) > 2e-6 or source["rejected_dot"] >= -0.99:
            raise ValueError("unconfirmed reversed orientation")
        targets = tuple(t for t in controls("checked") if abs(t) <= 128)
    yield g, h, None, q
    j = m.body_jntadr[m.body_rootid[m.geom_bodyid[h]]]
    if j < 0 or m.jnt_type[j] != mj.mjtJoint.mjJNT_FREE:
        raise ValueError("expected free tree")
    k = m.jnt_qposadr[j]
    for um in targets:
        pose = q.astype(float)
        pose[k : k + 3] += axis * (um * 1e-6 - gap)
        yield g, h, um, pose.astype(np.float32)


def _witness(m, d, g, h, record):
    """Verify a pre-clipping EPA retry in its actual device coordinates."""
    pos = np.array(record["positions"], np.float32)
    rot = np.array(record["quats"], np.float32)
    data = np.array(record["epa"], float)
    if (
        pos.shape != (2, 3)
        or rot.shape != (2, 4)
        or data.shape != (36,)
        or not all(np.isfinite(a).all() for a in (pos, rot, data))
        or record["counters"] != [0, 0, 1]
    ):
        raise ValueError("invalid pre-clipping record")
    # CPU kinematics bound the actual float input. Recheck the device
    # transforms before using them in the independent convex projections.
    np.testing.assert_allclose(pos, d.geom_xpos[[g, h]], rtol=0, atol=2e-7)
    np.testing.assert_allclose(np.linalg.norm(rot, axis=1), 1, atol=3e-7)
    expected = Rotation.from_quat(rot, scalar_first=True).as_matrix().reshape(2, 9)
    np.testing.assert_allclose(expected, d.geom_xmat[[g, h]], rtol=0, atol=4e-7)
    np.testing.assert_allclose(expected.ravel(), data[18:], rtol=0, atol=4e-7)
    np.testing.assert_array_equal(pos[1] - pos[0], data[15:18])
    d.geom_xpos[g] = 0
    d.geom_xpos[h] = data[15:18]
    d.geom_xmat[[g, h]] = data[18:].reshape(2, 9)
    gap, axis = separating_axis(m, d, g, h)
    tol = m.opt.ccd_tolerance
    limit = min(tol, -0.1 * data[2])
    direction = data[6:9]
    delta = data[9:12] - data[12:15]
    if (
        data[0] >= -128 * tol
        or data[1] != 1
        or max(data[2], data[3], gap) >= 0
        or abs(data[2] - data[0]) <= 4 * tol
        or data[4] < 0
        or data[5] != 1
        or abs(data[2] - gap) > 5e-9
        or np.dot(axis, direction) <= 0.99
        or abs(np.linalg.norm(direction) - 1) > 1e-6
        or abs(data[3] - data[2]) > limit + 1e-12
        or np.linalg.norm(delta + data[2] * direction) > limit + 1e-12
        or np.dot(direction, delta) <= 0.99 * np.linalg.norm(delta)
    ):
        raise ValueError("unconfirmed pre-clipping witness")
    for geom, point in ((g, data[9:12]), (h, data[12:15])):
        v, directions = vertices(m, d, geom)
        if abs((directions @ point - (v @ directions.T).max(axis=0)).max()) > 2e-6:
            raise ValueError("witness outside mesh")
    return float(gap)


def _clipped_mesh(m, d, g, h, pose, old, new):
    """Reproduce the multipoint clip separately from the raw EPA error.

    A native manifold may itself miss the ideal convex surface. Preserve
    that diagnostic even if all four clipped CPU contacts match on GPU.
    Do not change the geometry test, the rollout, or its rejection flag.
    """
    from scipy.optimize import linear_sum_assignment

    gap, axis, dist = cpu_pair(m, d, pose, g, h)
    cpu = np.asarray(
        [np.r_[c.pos, c.dist, c.frame] for c in d.contact if tuple(c.geom) == (g, h)]
    )
    if not (
        len(cpu) == len(new)
        and 1 < len(new) <= 4
        and np.isfinite(old).all()
        and np.isfinite(new).all()
    ):
        raise ValueError("clipped mesh contact count or coordinates differ")
    delta = np.linalg.norm(new[:, None, :3] - cpu[None, :, :3], axis=2)
    i, j = linear_sum_assignment(delta)
    pos_error = float(delta[i, j].max())
    gap_error = float(abs(cpu[j, 3] - new[i, 3]).max())
    normal_error = float(np.linalg.norm(cpu[j, 4:7] - new[i, 4:7], axis=1).max())
    plane, surface = support_errors(m, d, g, h, new, axis)
    _, ref = support_errors(m, d, g, h, cpu, axis)
    dot = float((new[:, 4:7] @ axis).min())
    matrices = new[:, 4:].reshape(-1, 3, 3)
    np.testing.assert_allclose(
        matrices @ matrices.swapaxes(1, 2),
        np.broadcast_to(np.eye(3), matrices.shape),
        atol=2e-6,
        rtol=0,
    )
    np.testing.assert_allclose(np.linalg.det(matrices), 1, atol=2e-6, rtol=0)
    if (
        max(dist, gap, new[:, 3].max(), cpu[:, 3].max()) >= 0
        or max(pos_error, gap_error, abs(dist - gap), abs(gap - new[:, 3].min()), plane)
        > 2e-6
        or normal_error > 1e-4
        or dot <= 0.99
        or surface is None
        or ref is None
        or abs(surface - ref) > 2e-6
    ):
        raise ValueError("CPU and device clipping disagree")
    return {
        "target_um": None,
        "sat_gap_m": gap,
        "cpu_gap_m": dist,
        "native": old.tolist(),
        "result": new.tolist(),
        "midplane_error_m": plane,
        "surface_error_m": surface,
        "min_dot": dot,
        "cpu_clip": cpu[j].tolist(),
        "clip_position_error_m": pos_error,
        "clip_depth_error_m": gap_error,
        "clip_normal_error": normal_error,
        "cpu_surface_error_m": ref,
        "surface_pass": surface <= 2e-6,
        "cpu_surface_pass": ref <= 2e-6,
    }


def _review(m, d, g, h, pose, um, old, new, src, retry, rejected=None):
    if src["kind"] == "shallow" and um is None and len(new) > 1:
        expected = _clipped_mesh(m, d, g, h, pose, old, new)
    else:
        expected = measure(m, d, g, h, pose, um, old, new)
    if src["kind"] in ("depth", "shallow"):
        # Out-of-range pre-clip witnesses can still yield correct native
        # clipped contacts. Any *changed* manifold needs its own proof.
        if src["kind"] == "depth":
            np.testing.assert_array_equal(old, new)
        elif not np.array_equal(old, new) and (
            not len(old)
            or abs(expected["sat_gap_m"] - old[:, 3].min()) <= 4 * m.opt.ccd_tolerance
        ):
            raise ValueError("unjustified change to the clipped manifold")
        if um is None and retry is None:
            raise ValueError("missing raw EPA confirmation")
        if retry is not None:
            gap = _witness(m, d, g, h, retry)
            if um is None and retry["epa"][0] != src["depth_m"]:
                raise ValueError("mismatched depth before clipping")
            expected.update(preclip=retry, device_gap_m=gap)
    elif um is None:
        gap, axis, _ = cpu_pair(m, d, pose, g, h)
        # Native multicontact may replace an incorrect, nearly tangent
        # witness with a different spurious depth. Compare the rejected
        # search directly to the snapshot. Show the native rows separately.
        if rejected is None or not len(old):
            raise ValueError("missing original rejected frame")
        bad = np.asarray(rejected, float)
        if bad.shape != (1, 13) or not np.isfinite(bad).all():
            raise ValueError("incomplete rejected frame")
        dot = float((bad[:, 4:7] @ axis).max())
        native_dot = float((old[:, 4:7] @ axis).max())
        if (
            bad[:, 3].min() != src["depth_m"]
            or not np.array_equal(bad[0, 4:], src["rejected_frame"])
            or dot >= -0.99
            or abs(dot - src["rejected_dot"]) > 1e-6
            or abs(bad[:, 3].min() - gap) > 2e-6
            or (old[:, 3] >= 0).any()
            or (abs(old[:, 3].min() - gap) <= 2e-6 and native_dot >= -0.99)
        ):
            raise ValueError("wrong rejected contact orientation")
        expected.update(rejected=bad.tolist(), rejected_dot=dot, native_dot=native_dot)
    return expected


def check(report, rejected, arrays):
    (meta,) = [x for x in rejected if x["group"] == report["source"]["group"]]
    source, q = sample(meta, arrays, report["source"].get("index", 0))
    if (
        source != report["source"]
        or report["versions"]["mjwarp"] != "4.1.0"
        or report["reproduced_flag"] != source["flag"]
        or report["preset"]
        not in {
            "sat",
            "sat64",
            "sat_grouped",
            "sat_axis",
            "sat_axis64",
            "sat_axis_grouped",
            "sat_bidir",
            "sat_bidir64",
            "sat_bidir_grouped",
        }
        or source["kind"] == "shallow"
        and not report["preset"].startswith("sat_bidir")
        or source["kind"] == "orientation"
        and not report["preset"].startswith(("sat_axis", "sat_bidir"))
    ):
        raise ValueError("different rejected transition")
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        for (g, h, um, pose), row in zip(
            poses(m, d, ids, source, q), report["measurements"], strict=True
        ):
            old, new = (
                np.array(row[k], float).reshape(-1, 13) for k in ("native", "result")
            )
            if um is None and report["names"] != [m.geom(g).name, m.geom(h).name]:
                raise ValueError("unexpected pair")
            expected = _review(
                m,
                d,
                g,
                h,
                pose,
                um,
                old,
                new,
                source,
                row.get("preclip"),
                row.get("rejected"),
            )
            compare_audit(expected, row)
    if report["retries"] != sum("preclip" in row for row in report["measurements"]):
        raise ValueError("wrong EPA retry count")


def _probe(scene, m, g, h, bidirectional=False):
    from .mesh_probe import probe

    p = scene.data.geom_xpos.numpy().copy()
    q = scene.data.geom_xquat.numpy().copy()
    raw, flags = probe(
        m, scene.model, np.int32([[g, h]]), p, q, True, True, bidirectional
    )
    if not flags.any():
        if raw[0, 1]:
            raise ValueError("retry not accounted for")
        return None
    return {
        "positions": p[0, [g, h]].tolist(),
        "quats": q[0, [g, h]].tolist(),
        "epa": raw[0].tolist(),
        "counters": flags[0].tolist(),
    }


def run(folder, preset, device, *, group=None, index=0):
    import warp as wp

    from .bridge import require_cuda, versions
    from .verify_kernels import check_frames, contacts

    arrays = {}
    if group is None:
        meta = include(folder, arrays)
    else:
        from .evidence import archive

        data = json.loads((folder / "summary.json").read_text())
        (meta,) = [x for x in data["rejected_learning"] if x["group"] == group]
        with archive(folder, data) as z:
            for event in meta["records"]:
                name = key(group, event)
                arrays[name] = z[name]
    source, q = sample(meta, arrays, index)
    wp.config.log_level = wp.LOG_WARNING
    require_cuda(device)
    measurements = []
    with wp.ScopedDevice(device), PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        history = FrozenScene(m, d, source["preset"])
        if source["kind"] != "orientation":
            native, flag = history(q, expect_rejection=source["flag"])
        else:
            native, flag = history(q, expect_frame_rejection=source["flag"])
        scene = FrozenScene(m, d, preset)
        for g, h, um, pose in poses(m, d, ids, source, q):
            original, actual = scene(pose)
            ref = original
            rejected = None
            if um is None:
                np.testing.assert_array_equal(original, native)
                if source["kind"] == "orientation":
                    # Only use this array for comparison. The frame fault
                    # still invalidates the whole learner update.
                    ref = contacts(history.data)
                    rejected = ref[(ref[:, 1] == g) & (ref[:, 2] == h), 3:16]
            kept, extra = check_additions(ref, actual, m, pose[None])
            first, last, changes = check_replacements(ref, kept, m, pose[None])
            check_frames(first, last, True)
            old, new = (
                a[(a[:, 1] == g) & (a[:, 2] == h), 3:16] for a in (original, actual)
            )
            replaced = int(scene.search_counts.replaced.numpy()[0])
            recovered = int(scene.search_counts.recovered.numpy()[0])
            retry = None
            if source["kind"] != "orientation":
                retry = _probe(scene, m, g, h, preset.startswith("sat_bidir"))
                if source["kind"] == "depth":
                    np.testing.assert_array_equal(original, actual)
                elif (
                    any(
                        r["kind"] != "depth"
                        or r["geoms"] != [m.geom(g).name, m.geom(h).name]
                        for r in changes
                    )
                    or extra
                ):
                    raise ValueError("change outside the confirmed mesh pair")
            elif um is None and not any(
                r["kind"] == "orientation"
                and r["geoms"] == [m.geom(g).name, m.geom(h).name]
                for r in changes
            ):
                raise ValueError("orientation re-search did not change the manifold")
            if replaced != len(changes) + int(
                retry is not None and not changes
            ) or recovered != len(extra):
                raise ValueError(
                    f"unexplained changed manifold at {um=} {replaced=} {recovered=}"
                )
            measurements.append(
                _review(m, d, g, h, pose, um, old, new, source, retry, rejected)
            )
    report = {
        "preset": preset,
        "versions": versions(),
        "source": source,
        "reproduced_flag": flag,
        "names": [m.geom(g).name, m.geom(h).name],
        "measurements": measurements,
        "retries": sum("preclip" in row for row in measurements),
    }
    check(report, [meta], arrays)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    from . import BATCH_PRESET
    from .evidence import BUNDLE

    p.add_argument("--root", type=Path, default=BUNDLE)
    p.add_argument("--group", help="replay a group inside a verified evidence bundle")
    p.add_argument(
        "--index",
        type=int,
        default=0,
        help="zero-based captured fault in a rejected rollout",
    )
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--preset", default=BATCH_PRESET)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("choose a new path")
    result = run(
        args.root, args.preset, args.device, group=args.group, index=args.index
    )
    write(args.out, result)
    print(
        args.preset,
        result["names"],
        len(result["measurements"]),
        result["measurements"][0],
    )

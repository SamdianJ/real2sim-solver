"""Recompute frozen contact cases in isolation, never during environment stepping.

For each reported ambiguity compare an independent double-precision convex
separating-axis calculation, CPU MuJoCo, native MJWarp and the optional
conditioned CCD path. Translate the free object around the touching surface
as negative and positive controls. No contact or force is injected.
"""

import argparse
import json
from contextlib import nullcontext
from hashlib import sha256
from itertools import product
from pathlib import Path

import mujoco as mj
import numpy as np

from ..config import Task
from ..env import PackingEnv
from ..paper_gym import episode
from ..paper_stages import STARTS
from ..v41 import RECORDS, digest
from . import BATCH_PRESET, DEFAULT_PRESET
from .geometry import headless
from .stats import write

CASES = RECORDS / "ccd"


def vertices(m, d, g):
    rot = d.geom_xmat[g].reshape(3, 3).T
    if m.geom_type[g] == mj.mjtGeom.mjGEOM_BOX:
        x = np.array(list(product((-1, 1), repeat=3))) * m.geom_size[g]
        normals = np.eye(3)
    elif m.geom_type[g] == mj.mjtGeom.mjGEOM_MESH:
        mesh = m.geom_dataid[g]
        i, j = m.mesh_vertadr[mesh], m.mesh_polyadr[mesh]
        x = m.mesh_vert[i : i + m.mesh_vertnum[mesh]].astype(float)
        normals = m.mesh_polynormal[j : j + m.mesh_polynum[mesh]].astype(float)
    else:
        raise ValueError("expected convex box or hull")
    return x @ rot + d.geom_xpos[g], normals @ rot


def separating_axis(m, d, g, h):
    """Signed projection gap and normal facing from g to h.

    For intersecting convex polytopes this gives the minimum translation
    depth. A positive projected gap proves separation, though for disjoint
    objects it need not equal the Euclidean closest distance. Include all
    chords of the tiny second hull, a superset of its edge directions.
    For a box with a larger mesh, independently reconstruct a double
    precision hull from all source vertices, without the device graph.
    """
    u, a = vertices(m, d, g)
    v, b = vertices(m, d, h)
    if max(len(u), len(v)) > 24:
        from scipy.spatial import ConvexHull

        if m.geom_type[h] == mj.mjtGeom.mjGEOM_BOX:
            gap, normal = separating_axis(m, d, h, g)
            return gap, -normal
        if m.geom_type[g] != mj.mjtGeom.mjGEOM_BOX:
            raise ValueError("expected a box against a large hull")
        hull = ConvexHull(v)
        b = hull.equations[:, :3]
        faces = hull.simplices
        pairs = np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
        i, j = np.unique(np.sort(pairs, axis=1), axis=0).T
        cross = np.cross(a[:, None, :], v[j] - v[i]).reshape(-1, 3)
        v = v[hull.vertices]
    else:
        edges = a
        if m.geom_type[g] == mj.mjtGeom.mjGEOM_MESH:
            i, j = np.triu_indices(len(u), 1)
            edges = u[j] - u[i]
        i, j = np.triu_indices(len(v), 1)
        cross = np.cross(edges[:, None, :], v[j] - v[i]).reshape(-1, 3)
    axes = np.vstack([a, b, cross])
    length = np.linalg.norm(axes, axis=1)
    axes = axes[length > 1e-12] / length[length > 1e-12, None]
    axes = np.vstack([axes, -axes])
    delta = (v @ axes.T).min(axis=0) - (u @ axes.T).max(axis=0)
    best = int(delta.argmax())
    return float(delta[best]), axes[best]


def frozen(root):
    meta = json.loads((root / "cases.json").read_text())
    if meta["schema"] != "C10/CCD-1" or digest(root / "cases.npz") != meta["sha256"]:
        raise ValueError("contact samples do not match manifest")
    actions = episode("success")[2]
    with np.load(root / "cases.npz", allow_pickle=False) as z:
        for case in meta["cases"]:
            key = case["key"]
            stage = case["stage"]
            start = STARTS["success"][stage] if stage is not None else 0
            cmd = actions[start : case["step"] + 1]
            # The transfer diagnostic also records the read-only forward at
            # the end of a policy step. It does not integrate an extra tick.
            transfer = "source_group" in case
            if (
                start != case["start"]
                or sha256(cmd.tobytes()).hexdigest() != case["actions_sha256"]
                or not 0 <= case["tick"] < (81 if transfer else 80)
                or abs(
                    case["clock_s"]
                    - 0.0005 * (case["step"] * 80 + min(80, case["tick"] + 1))
                )
                > 1e-9
            ):
                raise ValueError("prefix or event time mismatch")
            samples = [
                z[key + "_" + name] for name in ("prior", "contacts", "following")
            ]
            pairs = [set(map(tuple, rows[:, :2].astype(int))) for rows in samples]
            if case["reason"] == "loss":
                affected = (pairs[0] & pairs[2]) - pairs[1]
            else:
                affected = {
                    tuple(r[:2].astype(int))
                    for r in samples[1]
                    if not r[7:10].any() and (transfer or r[4] > 0)
                }
            if len(affected) != 1:
                raise ValueError("fixture must isolate one geometry pair")
            g, h = affected.pop()
            loads = [
                float(r[(r[:, 0] == g) & (r[:, 1] == h), 4].sum()) for r in samples
            ]
            if case["reason"] == "zero":
                # Outside the grip only singular contacts were archived.
                # No information about neighbors is preferable to a fake zero.
                loads[0] = loads[2] = None
            yield case, (g, h), loads, z[key + "_qpos"], z[key + "_body_pos"]


def cpu_pair(m, d, q, g, h):
    d.qpos[:] = q
    mj.mj_normalizeQuat(m, d.qpos)
    mj.mj_fwdPosition(m, d)
    gap, normal = separating_axis(m, d, g, h)
    p = np.empty(6)
    distance = mj.mj_geomDistance(m, d, g, h, 0.005, p)
    return gap, normal, distance


def neighbors(m, q, h, normal, gap):
    tree = m.body_rootid[m.geom_bodyid[h]]
    j = m.body_jntadr[tree]
    if j < 0 or m.jnt_type[j] != mj.mjtJoint.mjJNT_FREE:
        raise ValueError("expected the second shape on a movable free tree")
    i = m.jnt_qposadr[j]
    for micron in (-128, -64, -16, -4, -1, 1, 4, 16, 64, 128):
        sample = q.copy()
        sample[i : i + 3] += normal * (1e-6 * micron - gap)
        yield micron, sample


def support_errors(m, d, g, h, rows, normal):
    """Check the midpoint and both reconstructed witnesses against real surfaces.

    Use the signed plane distance for the deepest row, then all outward
    supporting planes for *each* row. A midpoint can lie on the right plane
    but far outside the face. A zero normal cannot define two witnesses.
    The result measures a geometric residual, not a force discrepancy.
    """
    if not len(rows):
        return None, None
    u, a = vertices(m, d, g)
    v, b = vertices(m, d, h)
    center = ((u @ normal).max() + (v @ normal).min()) * 0.5
    plane = float(abs(rows[rows[:, 3].argmin(), :3] @ normal - center))
    if (rows[:, 4:7] == 0).all(axis=1).any():
        return plane, None

    def error(points, directions, targets):
        directions = np.vstack([directions, -directions])
        directions /= np.linalg.norm(directions, axis=1, keepdims=True)
        side = targets @ directions.T - (points @ directions.T).max(axis=0)
        return float(abs(side.max(axis=1)).max())

    offset = 0.5 * rows[:, 3:4] * rows[:, 4:7]
    return plane, max(
        error(u, a, rows[:, :3] - offset), error(v, b, rows[:, :3] + offset)
    )


def check_additions(ref, test, m, qpos):
    """Account for *every* new manifold in a robust-vs-native comparison.

    Only previously absent pairs with independently confirmed penetration
    can be added. The caller still compares every original contact field.
    """
    if np.array_equal(test[:, :3], ref[:, :3]):
        return test, []
    native = set(map(tuple, ref[:, :3].astype(int)))
    new = set(map(tuple, test[:, :3].astype(int))) - native
    keep = np.ones(len(test), bool)
    d = mj.MjData(m)
    added = []
    for w, g, h in sorted(new):
        select = np.all(test[:, :3] == [w, g, h], axis=1)
        rows = test[select]
        keep[select] = False
        gap, normal, distance = cpu_pair(m, d, qpos[w], g, h)
        record = {
            "world": int(w),
            "geoms": [m.geom(g).name, m.geom(h).name],
            "sat_gap_m": gap,
            "cpu_gap_m": distance,
            "depths_m": rows[:, 6].tolist(),
            "min_dot": float((rows[:, 7:10] @ normal).min()),
        }
        if (
            m.geom_type[h] != mj.mjtGeom.mjGEOM_MESH
            or gap >= 0
            or distance >= 0
            or (rows[:, 6] >= 0).any()
            or record["min_dot"] < 0.99
            or abs(rows[:, 6].min() - gap) > 2e-6
        ):
            raise ValueError(f"unconfirmed contact {record}")
        added.append(record)
    return test[keep], added


def check_replacements(ref, test, m, qpos):
    """Isolate only independently proven orientation or depth errors.

    Both independent host tests must agree on an intersection. A replacement
    must put both witnesses on the surfaces, preserve all material fields,
    and match that depth and direction. The remainder is still checked
    exactly by the caller. Correct native penetrations cannot qualify.
    """
    if np.array_equal(ref[:, :7], test[:, :7]):
        return ref, test, []
    native = set(map(tuple, ref[:, :3].astype(int)))
    if native != set(map(tuple, test[:, :3].astype(int))):
        raise ValueError("missing or unexplained geometry pair")
    a, b = np.ones(len(ref), bool), np.ones(len(test), bool)
    d = mj.MjData(m)
    replacements = []
    for w, g, h in sorted(native):
        i = np.all(ref[:, :3] == [w, g, h], axis=1)
        j = np.all(test[:, :3] == [w, g, h], axis=1)
        old, new = ref[i], test[j]
        if np.array_equal(old[:, :7], new[:, :7]):
            continue
        gap, normal, distance = cpu_pair(m, d, qpos[w], g, h)
        plane, surface = support_errors(m, d, g, h, new[:, 3:16], normal)
        box, mesh = mj.mjtGeom.mjGEOM_BOX, mj.mjtGeom.mjGEOM_MESH
        inverted = bool(
            m.geom_type[g] == box
            and m.geom_type[h] == mesh
            and (old[:, 7:10] @ normal).max() < -0.99
            and abs(old[:, 6].min() - gap) <= 2e-6
        )
        wrong_depth = bool(
            m.geom_type[g] == m.geom_type[h] == mesh
            and old[:, 6].min() < -128 * m.opt.ccd_tolerance
            and abs(gap - old[:, 6].min()) > 4 * m.opt.ccd_tolerance
        )
        if (
            not (inverted or wrong_depth)
            or max(gap, distance) >= 0
            or abs(gap - distance) > 2e-6
            or (new[:, 7:10] @ normal).min() <= 0.99
            or abs(new[:, 6].min() - gap) > 2e-6
            or (new[:, 6] >= 0).any()
            or plane > 2e-6
            or surface is None
            or surface > 2e-6
        ):
            raise ValueError("unverified EPA manifold replacement")
        for rows in (old, new):
            np.testing.assert_array_equal(
                rows[:, 16:], np.broadcast_to(old[0, 16:], rows[:, 16:].shape)
            )
        frames = new[:, 7:16].reshape(-1, 3, 3)
        np.testing.assert_allclose(
            frames @ frames.swapaxes(1, 2),
            np.broadcast_to(np.eye(3), frames.shape),
            atol=2e-6,
        )
        replacements.append(
            {
                "kind": "orientation" if inverted else "depth",
                "world": int(w),
                "geoms": [m.geom(g).name, m.geom(h).name],
                "before": len(old),
                "after": len(new),
                "sat_gap_m": gap,
                "cpu_gap_m": distance,
                "max_dot_before": float((old[:, 7:10] @ normal).max()),
                "min_dot_after": float((new[:, 7:10] @ normal).min()),
                "midplane_error_m": plane,
                "surface_error_m": surface,
            }
        )
        a[i], b[j] = False, False
    return ref[a], test[b], replacements


class FrozenScene:
    """Compare native and conditioned searches at identical device coordinates."""

    def __init__(self, m, d, preset, *, legacy=False):
        import mujoco_warp as mw
        import warp as wp

        from .axes import FrameCompletion
        from .bridge import PRESETS
        from .manifold import SearchCounts

        settings = PRESETS[preset]
        self.multi_axis = settings.multi_axis
        if not settings.complete_frames:
            raise ValueError("select a preset with frame completion")
        self.model = mw.put_model(m)
        self.model.opt.broadphase = mw.BroadphaseType.NXN
        self.model.block_dim.convex_ccd = settings.ccd_threads
        self.data = mw.put_data(m, d, nworld=1, nconmax=256, njmax=896)
        self.search_counts = (
            SearchCounts(
                self.data,
                mesh_depth=settings.mesh_depth,
                submicron=settings.submicron,
                full_sat=settings.full_sat,
                axis_retry=settings.axis_retry,
                bidirectional=settings.bidirectional,
            )
            if self.multi_axis
            else None
        )
        self.flags = wp.zeros(1, dtype=int)
        self.completion = FrameCompletion(
            m,
            self.model,
            self.data,
            self.flags,
            hulls=settings.hull_frames,
            orient=settings.orient_frames,
        )
        self.legacy = None
        if legacy:
            self.old_flags = wp.zeros_like(self.flags)
            self.legacy = FrameCompletion(m, self.model, self.data, self.old_flags)
            self.saved_frames = wp.empty_like(self.data.contact.frame)

    def __call__(self, q, *, expect_rejection=None, expect_frame_rejection=None):
        from unittest.mock import patch

        import warp as wp
        from mujoco_warp._src import collision_driver, smooth

        from .components import LOCK
        from .manifold import launcher
        from .verify_kernels import contacts

        model, data = self.model, self.data
        if expect_rejection is not None and expect_frame_rejection is not None:
            raise ValueError("choose one fault stage")
        self.flags.zero_()
        data.overflow.zero_()
        data.qpos.assign(np.asarray(q, np.float32).reshape(1, -1))
        smooth.kinematics(model, data)
        with LOCK:
            collision_driver.collision(model, data)
            original = contacts(data)
            search = launcher(True)
            if self.search_counts:
                self.search_counts.clear()
                search = self.search_counts.search
            with patch.object(collision_driver, "convex_narrowphase", search):
                collision_driver.collision(model, data)
            if expect_rejection is not None:
                # A rejected manifold is never returned as a valid one.
                flags = int(data.overflow.numpy().item())
                if flags != expect_rejection or flags == 0:
                    raise ValueError(f"different frozen-pose rejection {flags:#x}")
                return original, flags
            if data.overflow.numpy().any():
                raise ValueError("unexpected collision rejection")
            if self.legacy is not None:
                self.old_flags.zero_()
                wp.copy(self.saved_frames, data.contact.frame)
                self.legacy.apply()
                wp.copy(data.contact.frame, self.saved_frames)
            self.completion.hull_counts.zero_()
            self.completion.apply()
            if expect_frame_rejection is not None:
                flags = int(self.flags.numpy().item())
                if flags != expect_frame_rejection or flags == 0:
                    raise ValueError(f"different frozen frame rejection {flags:#x}")
                return original, flags
            if self.flags.numpy().any():
                raise ValueError("unresolved contact frame")
            actual = contacts(data)
        return original, actual


def run(
    root=CASES,
    device="cuda:0",
    cpu_only=False,
    *,
    grazing=False,
    hulls=False,
    preset=None,
):
    if grazing and hulls:
        raise ValueError("select a single fixture set")
    if grazing or hulls:
        root = root / ("hulls" if hulls else "grazing")
    if not cpu_only:
        import warp as wp

        from .bridge import require_cuda, versions
        from .verify_kernels import check_frames

        wp.config.log_level = wp.LOG_WARNING
        require_cuda(device)
    records = []
    with (
        nullcontext() if cpu_only else wp.ScopedDevice(device),
        PackingEnv(Task.gusset()) as env,
    ):
        env.reset(seed=0)
        m, d, ids = headless(env)
        if not cpu_only:
            preset = preset or (BATCH_PRESET if hulls else DEFAULT_PRESET)
            collide = FrozenScene(m, d, preset, legacy=hulls)

        for event, objects, loads, q, pos in frozen(root):
            g, h = [int(np.flatnonzero(ids == i)[0]) for i in objects]
            gap, normal, distance = cpu_pair(m, d, q, g, h)
            near = grazing or hulls
            if near and max(abs(gap), abs(distance)) > 1e-6:
                raise ValueError("outside the near-touching regime")
            if not near and (gap >= 0 or distance >= 0 or abs(gap - distance) > 2e-6):
                raise ValueError(f"no independent intersection at {event['key']}")
            deviation = float(abs(d.xpos - pos).max())
            if deviation > 2e-6:
                raise ValueError("inconsistent pose")
            row = {
                "key": event["key"],
                "time_s": event["clock_s"],
                "reason": event["reason"],
                "geoms": [m.geom(i).name for i in (g, h)],
                "normal_load_N": loads,
                "cpu_gap_m": distance,
                "sat_gap_m": gap,
                "sat_direction": normal.tolist(),
                "pose_max_m": deviation,
                "controls": [],
            }
            records.append(row)
            if not cpu_only:
                ref, test = collide(q)
                if hulls:
                    row["legacy_fault"] = int(collide.old_flags.numpy()[0])
                    row["hull_completions"] = int(
                        collide.completion.hull_counts.numpy()[0]
                    )
                    if row["legacy_fault"] != 8 or row["hull_completions"] == 0:
                        raise ValueError("expected a singular large box-hull contact")
                match, added = check_additions(ref, test, m, q[None])
                # These earlier fixtures contain singular or absent contacts,
                # never a reversed witness. Keep the original strict check.
                changes = check_frames(ref, match, True)
                target = test[(test[:, 1] == g) & (test[:, 2] == h)]
                prior = ref[(ref[:, 1] == g) & (ref[:, 2] == h)]
                if event["reason"] == "zero":
                    if not len(prior) or prior[:, 7:10].any():
                        raise ValueError("native singularity did not reproduce")
                elif len(prior):
                    raise ValueError("native missing pair did not reproduce")
                if (
                    not len(target)
                    or (target[:, 7:10] @ normal).min() < 0.99
                    or abs(target[:, 6].min() - gap) > 2e-6
                ):
                    raise ValueError("contact recovery did not match hulls")
                row.update(
                    native_count=len(ref),
                    native_pair=prior[:, 3:16].tolist(),
                    recovered_pair=target[:, 3:16].tolist(),
                    changed_frames=changes,
                    additional_pairs=added,
                    corrected_count=len(test),
                )
            # On tray transfer the free tree is the deck. Keep the fixed
            # robot's pose intact, translating the box in the opposite sense.
            move, axis = (g, -normal) if hulls else (h, normal)
            for microns, sample in neighbors(m, q, move, axis, gap):
                projected, direction, value = cpu_pair(m, d, sample, g, h)
                if value * microns <= 0 or projected * microns <= 0:
                    raise ValueError("control did not cross the intended boundary")
                item = {
                    "target_um": microns,
                    "sat_gap_m": projected,
                    "cpu_gap_m": value,
                }
                if not cpu_only:
                    before, after = collide(sample)
                    for name, rows in (("native", before), ("robust", after)):
                        subset = rows[(rows[:, 1] == g) & (rows[:, 2] == h)]
                        item[name] = len(subset)
                        if len(subset):
                            item[name + "_m"] = float(subset[:, 6].min())
                            item[name + "_dot"] = float(
                                (subset[:, 7:10] @ direction).min()
                            )
                    if bool(item["robust"]) != (microns < 0):
                        raise ValueError(f"control mismatch {row['key']} {item}")
                row["controls"].append(item)
    return {
        "preset": None if cpu_only else preset,
        "samples_sha256": digest(root / "cases.npz"),
        "versions": {"mujoco": mj.mj_versionString()} if cpu_only else versions(),
        "cases": records,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=CASES)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--cpu-only", action="store_true")
    p.add_argument("--preset", help="override the historical CCD preset")
    variants = p.add_mutually_exclusive_group()
    variants.add_argument(
        "--grazing",
        action="store_true",
        help="additional submicron cases with ambiguous gap sign",
    )
    variants.add_argument("--hulls", action="store_true", help="tray transfer contacts")
    a = p.parse_args()
    if a.out.exists():
        p.error("choose a new file")
    report = run(
        a.root, a.device, a.cpu_only, grazing=a.grazing, hulls=a.hulls, preset=a.preset
    )
    write(a.out, report)
    print(
        "Checked",
        len(report["cases"]),
        "frozen states and",
        sum(len(x["controls"]) for x in report["cases"]),
        "perturbed poses",
    )


if __name__ == "__main__":
    main()

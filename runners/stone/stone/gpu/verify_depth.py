"""Check recorded deep mesh contacts at their original pre-integration poses.

No actions, outcomes or contacts from the recording enter the collision
function. Only the compiled scene and qpos do. Controls translate one free
body across the contact, including genuine overlap beyond the task limit.
"""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from ..config import Task
from ..env import PackingEnv
from ..invariants import fingerprint
from ..paper_stages import STARTS
from ..v41 import RECORDS, digest, read_episode
from .geometry import headless
from .incidents import unpack
from .record import NB, NQ, WIDTH, R, X
from .stats import write
from .verify_frames import (
    FrozenScene,
    check_additions,
    check_replacements,
    cpu_pair,
    support_errors,
)

ROOT = RECORDS / "ccd/depth"
CONTROLS = (-4096, -2048, -1024, -256, -128, -64, -16, -4, -1, 1, 4, 16, 64, 128)
FINE = tuple(i / 16 for i in range(-15, 16) if abs(i) >= 4)


def controls(preset):
    return (
        tuple(sorted((*CONTROLS, *FINE)))
        if preset.startswith(("precise", "sat"))
        else CONTROLS
    )


def samples():
    meta = json.loads((ROOT / "cases.json").read_bytes())
    actions = read_episode("success")[2]
    if (
        meta["schema"] != "C10/Depth-1"
        or meta["model"] != fingerprint(Task.gusset())
        or meta["samples_sha256"] != digest(ROOT / "cases.npz")
        or not meta["cases"]
        or len({c["key"] for c in meta["cases"]}) != len(meta["cases"])
    ):
        raise ValueError("unrecognized depth fixture")
    with np.load(ROOT / "cases.npz", allow_pickle=False) as z:
        for case in meta["cases"]:
            q, pos, cmd, rows = [
                z[case["key"] + "_" + name]
                for name in ("qpos", "body_pos", "action", "contacts")
            ]
            if (
                case["versions"]["mjwarp"] != "4.1.0"
                or not 0 <= case["tick"] < 80
                or not STARTS["success"][case["stage"]] <= case["step"] < len(actions)
                or not np.array_equal(cmd, actions[case["step"]])
                or q.shape != (NQ,)
                or pos.shape != (NB, 3)
                or rows.ndim != 2
                or rows.shape[1] != WIDTH
                or not len(rows)
                or not (rows[:, :2] == case["pair"]).all()
                or rows[:, 2].min() >= -0.0016
                or not all(np.isfinite(v).all() for v in (q, pos, rows))
            ):
                raise ValueError("incorrect rejected frame")
            yield case, q, pos, rows


def link_probes(probes, arrays):
    """Check the small frozen set against the original tapes in the bundle."""
    lookup = {item["group"]: item["report"] for item in probes}
    for case, q, pos, saved in samples():
        group, rep, w = case["group"], case["repeat"], case["world"]
        trial = lookup[group]
        step = case["step"] - trial["first_action"] + 1
        (entry,) = [
            v
            for v in trial["records"][rep - 1]
            if v["step"] == step and v["world"] == w
        ]
        prefix = "probe_" + group + "_" + entry["file"] + "_"
        tick = case["tick"]
        tape = unpack(arrays[prefix + "stats"], arrays[prefix + "contact"])
        state = arrays[prefix + "state"]
        rows = tape[tick]
        if (
            trial["preset"] != case["preset"]
            or trial["stage"] != case["stage"]
            or trial["versions"] != case["versions"]
            or "end_or_invalid" not in entry["reasons"]
            or np.flatnonzero(arrays[prefix + "invalid"])[0] != tick
        ):
            raise ValueError("depth incident provenance mismatch")
        before = state[tick - 1, :NQ] if tick else arrays[prefix + "prior"]
        np.testing.assert_array_equal(before, q)
        np.testing.assert_array_equal(state[tick, X:R].reshape(-1, 3), pos)
        np.testing.assert_array_equal(
            rows[(rows[:, :2] == case["pair"]).all(axis=1)], saved
        )


def poses(m, d, ids, case, q, pos, stored, *, targets=CONTROLS):
    g, h = (int(np.flatnonzero(ids == k).item()) for k in case["pair"])
    gap, normal, distance = cpu_pair(m, d, q, g, h)
    if (
        [m.geom(g).name, m.geom(h).name] != case["names"]
        or not m.geom_type[g] == m.geom_type[h] == mj.mjtGeom.mjGEOM_MESH
        or np.max(abs(d.xpos - pos)) > 2e-6
        or max(gap, distance) >= -m.opt.ccd_tolerance
        or abs(distance - gap) > 2e-6
        or gap - stored[:, 2].min() <= 4 * m.opt.ccd_tolerance
    ):
        raise ValueError("wrong depth or body pose at the archived event")
    yield g, h, None, q
    j = m.body_jntadr[m.body_rootid[m.geom_bodyid[h]]]
    if j < 0 or m.jnt_type[j] != mj.mjtJoint.mjJNT_FREE:
        raise ValueError("expected a free body")
    i = m.jnt_qposadr[j]
    for um in targets:
        pose = q.astype(float)
        pose[i : i + 3] += normal * (um * 1e-6 - gap)
        # Compute the host checks from the same coordinates sent to Warp.
        yield g, h, um, pose.astype(np.float32)


def measure(m, d, g, h, q, um, old, new):
    """Recompute gap, direction and every contact's two witnesses on CPU."""
    gap, axis, distance = cpu_pair(m, d, q, g, h)
    if (
        (um is not None and (gap * um <= 0 or abs(gap - um * 1e-6) > 1e-7))
        or abs(gap - distance) > 2e-6
        or distance * gap <= 0
        or bool(len(new)) != (gap < 0)
        or not all(np.isfinite(a).all() for a in (old, new))
    ):
        raise ValueError(f"incorrect signed mesh contact at {um} um")
    out = {
        "target_um": um,
        "sat_gap_m": gap,
        "cpu_gap_m": distance,
        "native": old.tolist(),
        "result": new.tolist(),
    }
    if len(new):
        matrices = new[:, 4:].reshape(-1, 3, 3)
        np.testing.assert_allclose(
            matrices @ matrices.swapaxes(1, 2),
            np.broadcast_to(np.eye(3), matrices.shape),
            atol=2e-6,
        )
        np.testing.assert_allclose(np.linalg.det(matrices), 1.0, atol=2e-6)
        plane, surface = support_errors(m, d, g, h, new, axis)
        dot = float((new[:, 4:7] @ axis).min())
        if (
            plane > 2e-6
            or surface is None
            or surface > 2e-6
            or dot <= 0.99
            or abs(new[:, 3].min() - gap) > 2e-6
            or (new[:, 3] >= 0).any()
        ):
            raise ValueError(
                f"inconsistent witnesses at {um} um, {plane=} {surface=} {dot=}"
            )
        out.update(midplane_error_m=plane, surface_error_m=surface, min_dot=dot)
    if um is not None and um <= -256:
        # Do not allow a correction to remove even one row of a real deep contact.
        np.testing.assert_array_equal(old, new)
    return out


def check(report):
    if (
        report["samples_sha256"] != digest(ROOT / "cases.npz")
        or report["versions"]["runtime"] != "4.1.0"
    ):
        raise ValueError("wrong version or input for mesh depth check")
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        for sample, item in zip(samples(), report["cases"], strict=True):
            case, _, _, recorded = sample
            if item["source"] != case:
                raise ValueError("wrong source event")
            for (g, h, um, q), row in zip(
                poses(m, d, ids, *sample, targets=controls(report["preset"])),
                item["measurements"],
                strict=True,
            ):
                old, new = (
                    np.asarray(row[k], float).reshape(-1, 13)
                    for k in ("native", "result")
                )
                if um is None:
                    np.testing.assert_array_equal(old[:, 3], recorded[:, 2])
                    np.testing.assert_array_equal(old[:, 4:], recorded[:, 7:])
                expected = measure(m, d, g, h, q, um, old, new)
                if expected.keys() != row.keys() or row["target_um"] != um:
                    raise ValueError("different mesh controls")
                for k in expected.keys() - {"target_um", "native", "result"}:
                    np.testing.assert_allclose(
                        expected[k], row[k], rtol=1e-8, atol=1e-11
                    )


def run(preset="checked", device="cuda:0"):
    import warp as wp

    from .bridge import PRESETS, require_cuda, versions
    from .verify_kernels import check_frames

    if not PRESETS[preset].mesh_depth:
        raise ValueError("select a mesh depth preset")
    wp.config.log_level = wp.LOG_WARNING
    require_cuda(device)
    cases = []
    with wp.ScopedDevice(device), PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        probe = FrozenScene(m, d, preset)
        for sample in samples():
            records = []
            for g, h, um, q in poses(m, d, ids, *sample, targets=controls(preset)):
                original, actual = probe(q)
                subset, extra = check_additions(original, actual, m, q[None])
                first, last, replaced = check_replacements(original, subset, m, q[None])
                check_frames(first, last, True)
                if (
                    probe.search_counts.replaced.numpy()[0] != len(replaced)
                    or probe.search_counts.recovered.numpy()[0] != len(extra)
                    or um is None
                    and not any(
                        r["kind"] == "depth" and r["geoms"] == sample[0]["names"]
                        for r in replaced
                    )
                ):
                    raise ValueError(
                        "mesh search counts disagree with independent checks"
                    )
                old, new = (
                    a[(a[:, 1] == g) & (a[:, 2] == h), 3:16] for a in (original, actual)
                )
                records.append(measure(m, d, g, h, q, um, old, new))
            cases.append({"source": sample[0], "measurements": records})
    report = {
        "preset": preset,
        "versions": versions(),
        "samples_sha256": digest(ROOT / "cases.npz"),
        "cases": cases,
    }
    check(report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--preset", default="checked")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error("choose a fresh path")
    report = run(a.preset, a.device)
    write(a.out, report)
    print(
        "Verified",
        len(report["cases"]),
        "rejected poses and",
        len(controls(a.preset)),
        "translations per pose",
    )

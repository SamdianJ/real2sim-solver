"""Reproduce an invalid transition seen under stochastic exploration.

This collision-only regression never initializes an RL rollout. The original
force record identifies a rejected contact, it cannot drive either solver.
Re-run the checks on the small archived arrays even on CPU-only installs.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from ..config import Task
from ..env import PackingEnv
from ..v41 import RECORDS, digest
from . import BATCH_PRESET
from .geometry import headless
from .grip_checks import pair_check
from .stats import write
from .verify_frames import (
    FrozenScene,
    check_additions,
    check_replacements,
    cpu_pair,
    neighbors,
)

ROOT = RECORDS / "ccd/exploration"


def samples():
    path = ROOT / "cases.npz"
    source = json.loads((ROOT / "cases.json").read_text())
    if (
        source["schema"] != "C10/Exploration-1"
        or not source["cases"]
        or source["samples_sha256"] != digest(path)
    ):
        raise ValueError("unrecognized exploration fixture")
    with np.load(path, allow_pickle=False) as z:
        for case in source["cases"]:
            q, pos, controls, stats, contacts = [
                z[case["key"] + "_" + name]
                for name in ("qpos", "body_pos", "action", "stats", "contacts")
            ]
            if (
                case["flags"] != 1 << 22
                or case["versions"]["mjwarp"] != "4.1.0"
                or not 0 <= case["substep"] <= 80
                or case["step"] < 0
                or not 0 <= case["world"] < len(case["stages"])
                or q.shape != (289,)
                or pos.shape != (166, 3)
                or controls.shape != (14,)
                or np.max(abs(controls)) > 1
                or stats.shape != (6,)
                or stats[3] != 50
                or stats[0]
                or stats[5]
                or contacts.shape != (stats[4], 16)
                or not all(np.isfinite(a).all() for a in (q, pos, controls, contacts))
            ):
                raise ValueError("unexpected rejected substep")
            mask = np.all(contacts[:, :2] == case["pair"], axis=1)
            if not mask.any():
                raise ValueError("missing recorded rejected contact")
            yield case, q, pos, contacts[mask]


def _review(case, q, pos, recorded, m, d, ids, native, actual):
    g, h = [int(np.flatnonzero(ids == k).item()) for k in case["pair"]]
    gap, axis, distance = cpu_pair(m, d, q, g, h)
    pose_error = float(abs(d.xpos - pos).max())
    rejected = recorded[:, 7:10] @ axis
    if (
        pose_error > 2e-6
        or max(gap, distance) >= -1e-6
        or abs(gap - distance) > 2e-6
        or rejected.max() >= -0.99
    ):
        raise ValueError("rejected pose is not a confirmed orientation error")
    details = pair_check(
        m,
        d,
        q,
        g,
        h,
        {
            "geoms": case["pair"],
            "kind": "reversed",
            "sat_gap_m": gap,
            "sat_direction": axis.tolist(),
            "cpu_gap_m": distance,
        },
        native,
        actual,
    )
    if not details["aligned"] or details["native_kind"] != "reversed":
        raise ValueError("unresolved orientation on exploration replay")
    return {
        "source": case,
        "names": [m.geom(g).name, m.geom(h).name],
        "pose_max_m": pose_error,
        "sat_gap_m": gap,
        "cpu_gap_m": distance,
        "rejected_gap_m": recorded[:, 2].tolist(),
        "rejected_dot": rejected.tolist(),
        "result": details,
    }


def check(report):
    """Verify the retained point pairs and translated controls without Warp."""
    if (
        report["samples_sha256"] != digest(ROOT / "cases.npz")
        or report["versions"]["runtime"] != "4.1.0"
    ):
        raise ValueError("stale exploration record")
    with PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        for (case, q, pos, bad), item in zip(samples(), report["cases"], strict=True):
            sample = item["result"]
            before, after = (np.asarray(sample[k], float) for k in ("native", "result"))
            if any(
                v.ndim != 2
                or v.shape[1] != 13
                or not len(v)
                or not np.isfinite(v).all()
                or np.max(v[:, 3]) >= 0
                for v in (before, after)
            ):
                raise ValueError("invalid contact record")
            for v in [before, after]:
                frames = v[:, 4:].reshape(-1, 3, 3)
                np.testing.assert_allclose(
                    frames @ frames.swapaxes(1, 2),
                    np.broadcast_to(np.eye(3), frames.shape),
                    atol=2e-6,
                )
            expected = _review(case, q, pos, bad, m, d, ids, before, after)
            if expected != {k: v for k, v in item.items() if k != "controls"}:
                raise ValueError("inconsistent exploration record")
            g, h = (m.geom(name).id for name in item["names"])
            gap, normal, _ = cpu_pair(m, d, q, g, h)
            for (microns, pose), control in zip(
                neighbors(m, q.astype(float), h, normal, gap),
                item["controls"],
                strict=True,
            ):
                gap, _, cpu = cpu_pair(m, d, pose, g, h)
                if (
                    microns != control["target_um"]
                    or gap * microns <= 0
                    or cpu * microns <= 0
                    or bool(control["result"]) != (microns < 0)
                    or (microns < 0 and not 0.99 < control["dot"] < 1.00001)
                    or not control["passed"]
                ):
                    raise ValueError("exploration translation control failed")
                np.testing.assert_allclose(
                    [control["gap_m"], control["distance_m"]],
                    [gap, cpu],
                    rtol=1e-8,
                    atol=1e-11,
                )


def run(preset=BATCH_PRESET, device="cuda:0"):
    import warp as wp

    from .bridge import require_cuda, versions
    from .replay_grips import _controls, _rows
    from .verify_kernels import check_frames

    require_cuda(device)
    cases = []
    with wp.ScopedDevice(device), PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        m, d, ids = headless(env)
        probe = FrozenScene(m, d, preset)
        for case, q, pos, recorded in samples():
            g, h = [int(np.flatnonzero(ids == k).item()) for k in case["pair"]]
            original, test = probe(q)
            subset, _ = check_additions(original, test, m, q[None])
            first, last, _ = check_replacements(original, subset, m, q[None])
            check_frames(first, last, True)
            item = _review(
                case,
                q,
                pos,
                recorded,
                m,
                d,
                ids,
                _rows(original, g, h),
                _rows(test, g, h),
            )
            item["controls"] = _controls(probe, m, d, q, g, h)
            cases.append(item)
    report = {
        "samples_sha256": digest(ROOT / "cases.npz"),
        "preset": preset,
        "versions": versions(),
        "cases": cases,
    }
    check(report)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--preset", default=BATCH_PRESET)
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.out.exists():
        cli.error("choose a fresh path")
    data = run(args.preset, args.device)
    write(args.out, data)
    print("Verified", len(data["cases"]), "rejected poses and all signed translations")

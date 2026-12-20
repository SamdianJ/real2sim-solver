"""Replay observed pre-handoff interruptions in a separate collision scene.

Neither the recorded forces nor the expected outcome is fed into collision.
Native, corrected and independently projected geometry are compared on the
same pre-integration qpos. The task outcomes remain those of the original
rollouts. Negative controls check translations across the contact plane.
"""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from ..config import Task
from ..env import PackingEnv
from . import BATCH_PRESET
from .evidence import BUNDLE, archive, audit, read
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


def _rows(records, g, h):
    return records[(records[:, 1] == g) & (records[:, 2] == h), 3:16]


def _controls(collide, m, d, q, g, h):
    gap, normal, _ = cpu_pair(m, d, q, g, h)
    samples = []
    for um, shifted in neighbors(m, q.astype(float), h, normal, gap):
        separation, axis, distance = cpu_pair(m, d, shifted, g, h)
        x, y = collide(shifted)
        native = _rows(x, g, h)
        contact = _rows(y, g, h)
        dot = float((contact[:, 4:7] @ axis).min()) if len(contact) else None
        ok = bool(
            um * separation > 0
            and um * distance > 0
            and bool(len(contact)) == (um < 0)
            and (dot is None or dot > 0.99)
        )
        samples.append(
            {
                "target_um": um,
                "gap_m": separation,
                "distance_m": distance,
                "native": len(native),
                "result": len(contact),
                "dot": dot,
                "passed": ok,
            }
        )
    return samples


def replay(root, preset, device, groups, controls):
    import warp as wp

    from .bridge import require_cuda, versions
    from .verify_kernels import check_frames

    audit(root)
    doc = read(root / "summary.json")
    selected = [
        r
        for r in doc["batched"]
        if r.get("carton_history") and (not groups or r["group"] in groups)
    ]
    if not selected:
        raise ValueError("no instrumented runs for the requested groups")
    records = []
    wp.config.log_level = wp.LOG_WARNING
    require_cuda(device)
    with (
        wp.ScopedDevice(device),
        PackingEnv(Task.gusset()) as env,
        archive(root, doc) as arrays,
    ):
        env.reset(seed=0)
        m, d, ids = headless(env)
        find = {int(v): i for i, v in enumerate(ids)}
        collide = FrozenScene(m, d, preset)
        for r in selected:
            key = r["period_key"]
            poses = arrays[key + "_grip_pose"]
            for e, c in zip(r["grip_losses"], r["grip_geometry"], strict=True):
                q = poses[e["record"], :289]
                ref, test = collide(q)
                retained, extra = check_additions(ref, test, m, q[None])
                unchanged, retained, replaced = check_replacements(
                    ref, retained, m, q[None]
                )
                count = check_frames(unchanged, retained, True)
                if collide.search_counts is not None and (
                    collide.search_counts.replaced.numpy()[0] != len(replaced)
                    or collide.search_counts.recovered.numpy()[0] != len(extra)
                ):
                    raise ValueError(
                        "search counters disagree with independent comparison"
                    )
                event = {
                    "source": key,
                    "record": e["record"],
                    "world": e["world"],
                    "carton": e["carton"],
                    "time_s": e["time_s"],
                    "qpos_sha256": sha256(q.tobytes()).hexdigest(),
                    "native_rows": len(ref),
                    "result_rows": len(test),
                    "retained_rows": len(retained),
                    "additional_pairs": extra,
                    "replaced_pairs": replaced,
                    "changed": count,
                    "pairs": [],
                }
                for p in c["pairs"]:
                    g, h = map(find.__getitem__, p["geoms"])
                    sample = pair_check(
                        m, d, q, g, h, p, _rows(ref, g, h), _rows(test, g, h)
                    )
                    if controls and p["kind"] in ("missing", "zero", "reversed"):
                        sample["controls"] = _controls(collide, m, d, q, g, h)
                    event["pairs"].append(sample)
                records.append(event)
    return {
        "preset": preset,
        "versions": versions(),
        "sources": [r["period_key"] for r in selected],
        "controls": controls,
        "cases": records,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=BUNDLE)
    p.add_argument("--preset", default=BATCH_PRESET)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--groups", nargs="+")
    p.add_argument(
        "--controls",
        action="store_true",
        help="ten signed translations per diagnosed anomaly",
    )
    args = p.parse_args()
    if args.out.exists():
        p.error("choose a fresh path")
    report = replay(args.root, args.preset, args.device, args.groups, args.controls)
    write(args.out, report)
    tests = [
        s
        for r in report["cases"]
        for s in r["pairs"]
        if s["kind"] in ("missing", "zero", "reversed")
    ]
    counts = Counter((p["kind"], p["native_kind"], p["aligned"]) for p in tests)
    offsets = [a for p in tests for a in p.get("controls", [])]
    print(args.preset, len(report["cases"]), "poses", counts)
    print(len(offsets), "translations", sum(a["passed"] for a in offsets), "passed")
    return (
        0
        if all(a["passed"] for a in offsets) and all(p["aligned"] for p in tests)
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())

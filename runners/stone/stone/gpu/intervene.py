"""Paired, matched-start GPU controls near four causal decisions in Stone.

This test starts at a CPU-verified prefix. It cannot replace a from-reset
acceptance replay. Both worlds start from the same complete state. The only
treatment is a change in the actions after the prefix.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
import warp as wp

from ..interventions import CONTACT, alternatives
from ..paper_stages import STARTS
from ..rollout import failure_witness
from ..v41 import controls, metadata
from . import DEFAULT_PRESET
from .bridge import PRESETS, versions
from .env import Batch
from .measure import snapshot
from .stats import write

PAIRS = {
    "tip": ("before_tip", "without_xy"),
    "bridge": ("before_bridge", "vertical_pick"),
    "drop": ("before_drop", "pitch_0pct"),
    "success": ("straighten", "no_straightening"),
}


def branches(mode):
    start, treatment = PAIRS[mode]
    doc = metadata(mode)
    ctrl, _ = controls(mode, doc["added_holds"])
    if sha256(ctrl.action.tobytes()).hexdigest() != doc["commands_sha256"]:
        raise ValueError("mismatched actions")
    annotated = {
        "action": np.vstack((np.zeros_like(ctrl.action[0]), ctrl.action)),
        "phase": np.r_[np.array(["start"]), ctrl.phases],
        "index": np.r_[-1, ctrl.indices],
    }
    edited = dict(alternatives(mode, annotated))[treatment]
    i = STARTS[mode][start]
    np.testing.assert_array_equal(ctrl.action[:i], edited[:i])
    if np.array_equal(ctrl.action, edited):
        raise ValueError("intervention missing")
    return np.stack([ctrl.action[i:], edited[i:]], axis=1)


def observe(mode, records, info):
    tr = {k: np.array([r[k] for r in records]) for k in records[0]}
    j = CONTACT[mode]
    # For drop the prefix is already airborne, so use directly observed
    # right-hand contact loss followed by a table crossing. The from-rest
    # classifier would require a second 6 cm ascent after that prefix.
    touch = tr["touch"][:, j]
    z = tr["box_xyz"][:, j, 2]
    contact = touch[:, 1]
    event = {e["event"] for e in failure_witness(tr) if e["box"] == j}
    off = bool(info["spilled"] and z[-1] < -0.05)
    verdict = {
        "tip": "tip_over_rim" in event and bool(touch[:, 0].any()),
        "bridge": "bridge_from_stock" in event,
        "drop": bool(tr["lifted"][0, j] and contact[0] and not contact[-1] and off),
        "success": bool(info["is_success"] and info["packed"] == 6),
    }[mode]
    return {
        "witnessed": verdict,
        "outcome": info["outcome"],
        "packed": info["packed"],
        "peak_tilt_deg": float(tr["tilt_deg"][:, j].max()),
        "right_contact_at_end": bool(contact[-1]),
        "off_table": off,
        "last_box_z_m": float(z[-1]),
        "last_peak_N": records[-1]["peak_N"],
    }


def pair(mode, preset=DEFAULT_PRESET, device="cuda:0"):
    stage, treatment = PAIRS[mode]
    commands = branches(mode)
    changes = np.nonzero(commands[:, 0] != commands[:, 1])
    with Batch(2, stage=stage, settings=preset, device=device, evaluator="verify") as b:
        obs, _ = b.reset()
        np.testing.assert_array_equal(obs[0], obs[1])
        s = b.engine
        for field in s.saved:
            x = getattr(s.d, field).numpy()
            np.testing.assert_array_equal(x[0], x[1])
        frames = [[snapshot(b, i)] for i in range(2)]
        valid = True
        for k, a in enumerate(commands):
            _, _, end, trunc, infos = b.step(a)
            for i, v in enumerate(infos):
                frames[i].append(snapshot(b, i))
                valid &= bool(
                    v["integrity"] and not (v["gpu_flags"] or v["recorder_flags"])
                )
            if (end | trunc).any():
                break
        valid &= all(not w.audit.applied_force for w in b.worlds)
        raw, changed = [
            observe(mode, f, info) for f, info in zip(frames, infos, strict=True)
        ]
        return {
            "mode": mode,
            "stage": stage,
            "prefix_steps": STARTS[mode][stage],
            "initial_sha256": sha256(b.start.state.tobytes()).hexdigest(),
            "treatment": treatment,
            "box": CONTACT[mode],
            "changed_channels": np.unique(changes[1]).tolist(),
            "changed_steps": len(np.unique(changes[0])),
            "action_sha256": [
                sha256(a.tobytes()).hexdigest() for a in commands.swapaxes(0, 1)
            ],
            "planned_steps": len(commands),
            "executed_steps": k + 1,
            "valid": valid,
            "original": raw,
            "edited": changed,
            "passed": bool(
                valid
                and k + 1 == len(commands)
                and raw["witnessed"]
                and not changed["witnessed"]
                and (mode != "drop" or changed["right_contact_at_end"])
            ),
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--preset", choices=tuple(PRESETS), default=DEFAULT_PRESET)
    args = p.parse_args()
    if args.out.exists():
        p.error("choose a new file")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    wp.config.log_level = wp.LOG_WARNING
    rows = []
    for mode in PAIRS:
        row = pair(mode, args.preset, args.device)
        rows.append(row)
        write(args.out, {"versions": versions(), "preset": args.preset, "pairs": rows})
        print(mode, row["passed"], row["original"]["outcome"], row["edited"]["outcome"])
    return 0 if all(r["passed"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

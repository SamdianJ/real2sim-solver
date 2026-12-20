"""Match GPU controls against independently regenerated 4.1 CPU trajectories."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from ..v41 import metadata
from .stats import distances, write


def rms(a):
    return float(np.sqrt(np.mean(a * a)))


def comparison(folder, cpu):
    row = json.loads((folder / "result.json").read_text())
    mode = row["scenario"]
    doc = metadata(mode)
    cpu = cpu / mode / "trajectory.npz"
    if sha256(cpu.read_bytes()).hexdigest() != doc["trajectory_sha256"]:
        raise ValueError(f"unexpected CPU reference for {mode}")
    fields = [
        "time",
        "tray_xyz",
        "box_xyz",
        "ctrl",
        "angles",
        "diagonal",
        "seam_m",
        "peak_N",
        "overlap_mm",
        "ft_local",
        "delivered",
        "packed",
    ]
    with (
        np.load(cpu, allow_pickle=False) as c,
        np.load(folder / "trace.npz", allow_pickle=False) as g,
    ):
        n = min(len(c["time"]), len(g["time"]))
        a = c["action"][1:n].astype(np.float32)
        np.testing.assert_array_equal(a, g["action"][: n - 1])
        if (
            sha256(g["action"].tobytes()).hexdigest() != row["action_sha256"]
            or doc["model"] != row["scene_sha256"]
        ):
            raise ValueError("inconsistent input")
        ref = {k: c[k][:n] for k in fields}
        tr = {k: g[k][:n] for k in fields}
        error = distances(tr, ref)
        force = (tr["ft_local"] - ref["ft_local"]).reshape(-1, 2, 6)
        delta = np.column_stack(
            [tr["tray_xyz"][:, None], tr["box_xyz"]]
        ) - np.column_stack([ref["tray_xyz"][:, None], ref["box_xyz"]])
        when, which = np.unravel_index(
            np.linalg.norm(delta, axis=2).argmax(), delta.shape[:2]
        )
        diff = {
            "max_position_object": "tray" if not which else f"box{which - 1}",
            "max_position_time_s": float(tr["time"][when]),
            "wall_angle_rms_deg": rms(np.degrees(tr["angles"] - ref["angles"])),
            "wall_angle_max_deg": float(
                abs(np.degrees(tr["angles"] - ref["angles"])).max()
            ),
            "diagonal_rms_deg": rms(np.degrees(tr["diagonal"] - ref["diagonal"])),
            "seam_rms_mm": rms(1000 * (tr["seam_m"] - ref["seam_m"])),
            "wrist_force_rms_N": rms(force[:, :, :3]),
            "wrist_force_max_N": float(abs(force[:, :, :3]).max()),
            "wrist_torque_rms_Nm": rms(force[:, :, 3:]),
            "wrist_torque_max_Nm": float(abs(force[:, :, 3:]).max()),
            "packed_mismatch_frames": int(
                np.count_nonzero(tr["packed"] != ref["packed"])
            ),
            "delivered_mismatch_frames": int(
                np.count_nonzero((tr["delivered"] != ref["delivered"]).any(axis=1))
            ),
            "max_abs_control_error": float(abs(tr["ctrl"] - ref["ctrl"]).max()),
            "gpu_return": float(g["reward"][: n - 1].sum()),
            "cpu_return": float(c["reward"][1:n].sum()),
            "cpu_steps": len(c["time"]) - 1,
            "gpu_steps": len(g["time"]) - 1,
            "common_steps": n - 1,
            "same_length": len(g["time"]) == len(c["time"]),
            "cpu_trajectory_sha256": doc["trajectory_sha256"],
            "gpu_trace_sha256": sha256((folder / "trace.npz").read_bytes()).hexdigest(),
        }
    return {**error, **diff}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--cpu", type=Path, required=True, help="the _traces folder from stone.v41"
    )
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "folders",
        type=Path,
        nargs="+",
        help="GPU trial directories containing result.json",
    )
    args = p.parse_args()
    if args.out.exists():
        p.error("--out must be a new file")
    rows = []
    for folder in args.folders:
        r = json.loads((folder / "result.json").read_text())
        d = comparison(folder, args.cpu)
        print(
            r["scenario"],
            r["preset"],
            r["passed"],
            "common steps",
            d["common_steps"],
            "RMS (mm)",
            round(d["position_rms_mm"], 4),
        )
        rows.append(
            {
                "trial": folder.name,
                "scenario": r["scenario"],
                "preset": r["preset"],
                "passed": r["passed"],
                "errors": d,
            }
        )
    write(args.out, rows)


if __name__ == "__main__":
    main()

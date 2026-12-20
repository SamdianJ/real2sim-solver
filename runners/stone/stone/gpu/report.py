"""Generate an offline Chinese inspection page from the verified C10 bundle."""

import argparse
import json
from pathlib import Path

import numpy as np

from . import BATCH_PRESET, DEFAULT_PRESET, NATIVE_PRESET
from .evidence import BUNDLE, STAGES, archive, audit, read, sample_hashes


def values(v, decimals=3):
    return np.round(np.asarray(v, float), decimals).tolist()


def diagnostics(groups, archive):
    """Present independently recomputed incidents and the prespecified controls."""
    rows = []
    for group in groups:
        name = group["group"]
        audit = group["audit"]
        runs = audit["repeats"]
        records = []
        for i, run in enumerate(runs, 1):
            if not run["records"]:
                continue
            prefix = f"probe_{name}_{i}_"
            prior = archive[prefix + "packed"]
            log = archive[prefix + "transitions"]
            for record in run["records"]:
                w, k = record["world"], record["step"] - 1
                records.append(
                    {
                        **record,
                        "repeat": i,
                        "previous": prior[k - 1, w].tolist() if k else None,
                        "flags": log[k, w].tolist(),
                    }
                )
        rows.append(
            {
                "name": name,
                "stage": audit["stage"],
                "preset": audit["preset"],
                "windows": audit["worlds"] * len(runs),
                "steps": audit["steps"],
                "records": records,
                "incidents": sum(
                    bool(set(e["reasons"]) - {"control"}) for e in records
                ),
                **{
                    field: sum(r[field] for r in runs)
                    for field in (
                        "ends",
                        "integrity_failures",
                        "device_faults",
                        "nonfinite",
                    )
                },
            }
        )
    return rows


def trial(row):
    error = row["against_cpu"]
    return {
        "name": row["preset"],
        "key": row["period_key"],
        "mode": row["scenario"],
        "ok": row["passed"],
        "valid": row["valid"],
        "shared": row["shared_gpu"],
        "packed": row["info"]["packed"],
        "event": [e["event"] for e in row["events"]],
        "rms": error["position_rms_mm"],
        "peak": error["max_position_mm"],
        "where": error["max_position_object"],
        "when": error["max_position_time_s"],
        "nocon": row["overflow"],
        "n": row["control_steps"],
        "rtf": row["rtf"],
        "slow": row["slowest_second_rtf"],
        "p95": row["p95_period_ms"],
        "wall": row["wall_s"],
        "clock": row.get("clock_median_MHz"),
        "contacts": row.get("peak_contacts"),
        "constraints": row.get("peak_constraints"),
        "balance": row.get("momentum", {}).get("peak_component_N"),
        "loaded_zero": row.get("momentum", {}).get("loaded_zero_normal_rows"),
        "tuned": row["settings"].get("condition_frames", False),
        "timed": row.get("instrumented") is False and row["shared_gpu"] is False,
    }


def probes(data):
    """Summarize local windows separately from whole-task outcomes."""
    rows = []
    for record in data.get("transfer_checks", []):
        batches = record["batches"]
        rows.append(
            {
                "preset": record["preset"],
                "stage": record["stage"] or "folded",
                "start": record["start"],
                "stop": record["stop"],
                "n": record["worlds"] * len(batches),
                "ends": sum(len(b["first_ends"]) for b in batches),
                "faults": sum(len(b["singular"]) for b in batches),
                "hulls": sum(sum(b["hull_completions"]) for b in batches),
            }
        )
    hands = []
    for record in data.get("tensor_handoffs", []):
        trials = record["trials"]
        hands.append(
            {
                "preset": record["preset"],
                "start": record["start"],
                "stop": record["stop"],
                "n": record["worlds"] * len(trials),
                "losses": sum(len(b["losses"]) for b in trials),
                **{
                    k: sum(sum(b[k]) for b in trials)
                    for k in ("carried", "delivered", "packed", "sat")
                },
            }
        )
    faults = []
    for run in data.get("exploration_checks", []):
        for case in run["cases"]:
            source, result = case["source"], case["result"]
            faults.append(
                {
                    "preset": run["preset"],
                    "seed": source["seed"],
                    "world": source["world"],
                    "step": source["step"],
                    "substep": source["substep"],
                    "geoms": case["names"],
                    "rejected": min(case["rejected_gap_m"]),
                    "dot": max(case["rejected_dot"]),
                    "cpu": case["cpu_gap_m"],
                    "sat": case["sat_gap_m"],
                    "gap": min(c[3] for c in result["result"]),
                    "surface": result["surface_error_m"],
                    "checked": sum(x["passed"] for x in case["controls"]),
                    "total": len(case["controls"]),
                }
            )
    return {
        "transfers": rows,
        "picks": hands,
        "mesh_depth": [
            {"preset": run["preset"], **c}
            for run in data.get("depth_checks", [])
            for c in run["cases"]
        ],
        "sweeps": [
            {
                "device": r["device"],
                "seed": r["seed"],
                "full": r["schema"] == "C10/MeshSweep-2",
                **r["result"],
            }
            for r in data.get("mesh_sweeps", [])
        ],
        "faults": [
            {
                **r["source"],
                "target": r["preset"],
                "names": r["names"],
                "tests": len(r["measurements"]),
                "pose": r["measurements"][0],
                "offsets": [
                    {
                        "offset": x["target_um"],
                        "cpu": x["cpu_gap_m"],
                        "sat": x["sat_gap_m"],
                        "native": min((v[3] for v in x["native"]), default=None),
                        "final": min((v[3] for v in x["result"]), default=None),
                        "points": len(x["result"]),
                        "dot": x.get("min_dot"),
                        "raw": x["preclip"]["epa"][0] if "preclip" in x else None,
                        "retry": x["preclip"]["epa"][3] if "preclip" in x else None,
                    }
                    for x in r["measurements"]
                ],
            }
            for r in data.get("fault_replays", [])
        ],
        "rejected": [
            {
                "name": r["group"],
                "preset": r["preset"],
                "seed": r["seed"],
                "updates": r["updates"],
                "captured": len(r["records"]),
                **r["failure"],
            }
            for r in data.get("rejected_learning", [])
        ],
        "exploration": faults,
        "grouping": [
            dict(r, preset=k["preset"])
            for k in data["kernels"]
            for r in k.get("pair_grouping", [])
        ],
    }


def replays(data):
    """Join every re-searched pair to the original history and force tape."""
    runs = {b["period_key"]: b for b in data["batched"]}
    incidents = {}
    for trial in data.get("grip_replays", []):
        for case in trial["cases"]:
            r = runs[case["source"]]
            i = case["record"]
            entry = r["grip_losses"][i]
            originals = r["grip_geometry"][i]["pairs"]
            for sample, origin in zip(case["pairs"], originals, strict=True):
                if origin["kind"] not in ("missing", "zero", "reversed"):
                    continue
                tag = case["source"], i, tuple(origin["geoms"])
                item = incidents.setdefault(
                    tag,
                    {
                        "name": f"{r['group']} / {r['repeat']} / {r['preset']}",
                        "world": case["world"],
                        "box": case["carton"],
                        "time": case["time_s"],
                        "survived": r["passed"][case["world"]],
                        "force": entry["pad_N"],
                        "names": origin["names"],
                        "kind": origin["kind"],
                        "sat": origin["sat_gap_m"],
                        "cpu": origin["cpu_gap_m"],
                        "versions": [],
                    },
                )
                result = np.asarray(sample["result"]).reshape(-1, 13)
                controls = sample.get("controls", [])
                item["versions"].append(
                    {
                        "name": trial["preset"],
                        "reproduced": sample["native_kind"],
                        "original": len(sample["native"]),
                        "count": len(result),
                        "gap": float(result[:, 3].min()) if len(result) else None,
                        "dot": float((result[:, 4:7] @ origin["sat_direction"]).min())
                        if len(result)
                        else None,
                        "plane": sample["midplane_error_m"],
                        "native_plane": sample["native_midplane_error_m"],
                        "surface": sample["surface_error_m"],
                        "ok": sample["aligned"],
                        "controls": len(controls),
                        "passed": sum(x["passed"] for x in controls),
                        "misses": [x["target_um"] for x in controls if not x["passed"]],
                    }
                )
    return list(incidents.values())


def build(root):
    audit(root)
    data = read(root / "summary.json")
    out = {
        **probes(data),
        "preset": DEFAULT_PRESET,
        "batch_preset": BATCH_PRESET,
        "batch_pairs": data["batch_pairs"],
        "realtime": [
            {
                "name": f"{r['group']} / {r['repeat']} / {r['preset']}",
                "preset": r["preset"],
                "passed": r["passed"],
                "exclusive": r["shared_gpu"] is False,
                **r["deadlines"],
            }
            for r in data.get("realtime", [])
        ],
        "withdrawals": [
            {
                "name": f"{r['group']} / {r['repeat']} / {r['preset']}",
                "samples": r.get("support_checks", []),
                **r["withdrawal"],
            }
            for r in data.get("batched", []) + data.get("ablation", [])
            if r.get("support_steps")
        ],
        "deck_sweeps": data.get("deck_sweeps", []),
        "solver_pairs": data.get("solver_pairs", []),
        "systems": [
            {"preset": p["preset"], **p["metrics"]}
            for p in data.get("live_systems", [])
        ],
        "ablation": [
            {
                k: r[k]
                for k in (
                    "group",
                    "repeat",
                    "preset",
                    "wall_s",
                    "rtf",
                    "shared_gpu",
                    "passed_worlds",
                    "final_packed",
                    "transitions_per_second",
                    "p95_period_ms",
                    "slowest_second_rtf",
                    "zero_normal_rows",
                    "position_rms_mm",
                    "max_position_mm",
                    "wrist_force_rms_N",
                )
            }
            for r in data.get("ablation", [])
        ],
        "grips": replays(data),
        "learning": data.get("learning", []),
        "native": NATIVE_PRESET,
        "phases": STAGES,
        "device": data["profile"]["gpu"],
        "versions": data["profile"]["versions"],
        "pairs": [],
        "episodes": [],
        "scale": [],
        "batched": [
            {
                k: r[k]
                for k in (
                    "group",
                    "repeat",
                    "worlds",
                    "preset",
                    "valid_worlds",
                    "passed_worlds",
                    "early_ends",
                    "error_worlds",
                    "control_steps",
                    "transitions_per_second",
                    "p95_period_ms",
                    "slow_window_start_s",
                    "slowest_second_rtf",
                    "shared_gpu",
                    "position_rms_mm",
                    "max_position_mm",
                    "peak_usage_MiB",
                    "wall_s",
                    "passed",
                    "final_packed",
                    "first_end_steps",
                    "rms_by_world_mm",
                    "peak_by_world_mm",
                    "peak_step_by_world",
                    "wrist_force_rms_by_world_N",
                    "wrist_torque_rms_by_world_Nm",
                    "packed_mismatch_by_world",
                    "longest_mismatch_steps_by_world",
                    "delivery_mismatch_by_world",
                    "interrupted_transit",
                    "missing_delivery",
                    "seated_without_handoff",
                    "last_support_loss",
                    "last_unseated",
                    "last_carton_flags",
                    "force_windows",
                    "grip_losses",
                    "grip_geometry",
                    "zero_normal_rows",
                    "loaded_zero_normal_rows",
                    "zero_normal_peak_N",
                    "loaded_zero_by_world",
                    "sat_completions_by_world",
                    "hull_completions_by_world",
                    "recovered_by_world",
                    "replaced_by_world",
                )
                if k in r
            }
            for r in data.get("batched", [])
        ],
        "mix": [
            {
                k: r[k]
                for k in (
                    "preset",
                    "worlds",
                    "transitions",
                    "max_reward_delta",
                    "reset_counts",
                    "matched_reset",
                    "matched_termination",
                    "passed",
                )
            }
            for r in data.get("mixed_checks", [])
        ],
        "scoring": [
            {
                "preset": r["preset"],
                "mode": r["scenario"],
                "n": r["control_steps"],
                "ok": r["passed"],
                "reward": r["max_reward_delta"],
                "geometry": r["max_geometry_delta_m"],
                "end": r["matched_termination"],
            }
            for r in data.get("tensor_checks", [])
        ],
        "training": [
            {
                "key": r["group"] + " / " + str(r["repeat"]),
                "preset": r["preset"],
                "ok": r["passed"],
                "shared": r["shared_gpu"],
                "rtf": r["rtf"],
                "slow": r["slowest_second_rtf"],
                "p95": r["p95_period_ms"],
                "wall": r["wall_s"],
                "on_time": r["period_within_40ms_pct"],
                "clock": r.get("clock_median_MHz"),
                "speedup": r.get("pair", {}).get("speedup"),
                "rms": r.get("pair", {}).get("position_rms_mm"),
                "cpu": r["against_cpu"],
            }
            for r in data.get("training", [])
        ],
        "interventions": data["gpu_interventions"],
        "cases": [
            {**case, "grazing": name == "grazing_checks", "hull": name == "hull_checks"}
            for name in ("contact_checks", "grazing_checks", "hull_checks")
            for case in (data.get(name) or {}).get("cases", [])
        ],
        "handoffs": [g for t in data.get("handoff_checks", []) for g in t["groups"]],
        "hashes": sample_hashes(data),
    }
    with archive(root, data) as a:
        out["incidents"] = diagnostics(data.get("probes", []), a)
        measured = [
            r
            for r in data.get("batched", []) + data.get("ablation", [])
            if r.get("support_steps")
        ]
        for src, row in zip(measured, out["withdrawals"], strict=True):
            if not row["losses"]:
                continue
            loads = a[src["period_key"] + "_support"]
            for loss in row["losses"]:
                i = loss["step"] - row["start_step"]
                tick = loss["min_tick"]
                start = min(max(tick, 1), 78) - 1
                loss["first_sample"] = start
                loss["loads"] = loads[
                    loss["world"], i, start : start + 3, loss["box"]
                ].tolist()
        for src, batch in zip(data.get("batched", []), out["batched"], strict=True):
            log = a[src["period_key"] + "_log"]
            stop = np.array([end or log.shape[1] for end in src["first_end_steps"]])
            batch["packed_at_stop"] = log[np.arange(len(log)), stop - 1, 3].tolist()
            batch["errors"] = np.bitwise_or.reduce(log[:, :, 6], axis=1).tolist()
            batch["first_error"] = np.where(
                log[:, :, 6].any(axis=1), (log[:, :, 6] != 0).argmax(axis=1) + 1, 0
            ).tolist()
        for group in data["pairs"]:
            for i, base in enumerate(group["baseline"]):
                cohort = {
                    "id": group["id"],
                    "repeat": i + 1,
                    "target": group["objective"]["target_rtf"],
                    "selected": group["selected"],
                    "runs": [],
                }
                for candidate in [None, *group["candidates"]]:
                    r = base if not candidate else candidate["runs"][i]
                    k = r["period_key"]
                    cohort["runs"].append(
                        {
                            **trial(r),
                            "accepted": None
                            if not candidate
                            else candidate["accepted"],
                            "period": values(a[k] * 1000),
                            "force": values(a[k + "_peak_N"]),
                            "count": a[k + "_packed"].tolist(),
                        }
                    )
                out["pairs"].append(cohort)
        for group, runs in data["validation"].items():
            for row in runs.values():
                k = row["period_key"]
                err = a[k + "_error_mm"][1:]
                n = len(err)
                out["episodes"].append(
                    {
                        **trial(row),
                        "group": group,
                        "position": values(err.max(axis=1), 5),
                        "angle": values(a[k + "_angle_deg"][1:], 5),
                        "force": values(a[k + "_peak_N"][1:]),
                        "count": a[k + "_packed"][1:].tolist(),
                        "residual": values(a[k + "_residual_N"][:n], 6)
                        if k + "_residual_N" in a
                        else [],
                    }
                )
    for r in data["scale"]:
        out["scale"].append(
            {
                k: r[k]
                for k in (
                    "settings",
                    "level",
                    "stage",
                    "worlds",
                    "steps",
                    "group",
                    "repeat",
                    "flags",
                    "motor_mismatches",
                    "valid_segment",
                    "transitions_per_second",
                    "p95_period_ms",
                    "shared_gpu",
                )
                if k in r
            }
        )
    return out


def render(root, dest):
    data = json.dumps(build(root), separators=(",", ":"), allow_nan=False)
    template = Path(__file__).with_name("inspection.html.in").read_text()
    if template.count("__STONE_EVIDENCE__") != 1:
        raise ValueError("missing report template slot")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open("x", encoding="utf-8") as f:
        f.write(template.replace("__STONE_EVIDENCE__", data.replace("<", r"\u003c")))
    print(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=BUNDLE)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    render(args.root, args.out)

"""Export portable evidence from fresh trials, or audit an exported bundle.

Raw states and 2 kHz contacts are not policy inputs. Keep the large run folders
outside the package. Store per-control wall times and the original monitor
sample values so the real-time factors and exclusivity can be recomputed.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np

from ..paper_gym import AVAILABLE
from ..paper_stages import NAMES, STARTS
from ..v41 import RECORDS, digest, metadata, read_episode
from .group_checks import include_samples, verify_grouping
from .stats import classify, timing, write

BUNDLE = RECORDS / "gpu"
LEARNING_ARRAYS = ("weights", "obs", "final", "actions", "noise", "log")
HYBRID = "125d9f6ea7836dba9513bca2142c70842bf14488"
MONITOR = (
    "t",
    "shared",
    "graphics",
    "clock_MHz",
    "load_pct",
    "memory_MiB",
    "temperature_C",
)
STAGES = {
    "draw": 220,
    "transfer": 450,
    "open": 990,
    "pack": 3193,
    "insert": 3879,
    "withdraw": 3977,
}


def read(file):
    return json.loads(file.read_text())


def periods(folder, arrays, key):
    path = folder / "trace.npz"
    with np.load(path, allow_pickle=False) as z:
        arrays[key] = z["period_s"]
    sample = folder / "monitor.json"
    row = {"period_key": key, "trace_sha256": digest(path)}
    if sample.exists():
        raw = np.asarray(
            [[v[k] for k in MONITOR] for v in read(sample)], dtype=float
        ).reshape(-1, len(MONITOR))
        arrays[key + "_nvml"] = raw
        # Early runs kept only the per-sample quantities and the shared
        # flag. Derive missing summaries from the original NVML trace.
        recorded = read(folder / "result.json")
        if len(raw) and "shared_samples" not in recorded:
            row["shared_samples"] = int(raw[:, 1].sum())
            row["clock_median_MHz"] = float(np.median(raw[:, 3]))
            row["summarized_from_monitor"] = True
    return row


def phase_stats(values):
    out = {}
    start = 0
    for label, stop in STAGES.items():
        stop = min(stop, len(values))
        if start < stop:
            v = values[start:stop]
            out[label] = {
                "begin": start,
                "end_exclusive": stop,
                "rtf": float(len(v) * 0.04 / v.sum()),
                "p95_ms": float(1000 * np.percentile(v, 95)),
            }
        start = stop
    return out


def window_endpoint(row, arrays, reference):
    """Audit post-step motors, including the failed scaling windows.

    Enumerate possible *last* resets. Only drive kinematics are replayed.
    A unique suffix match cannot recover the termination cause or rule
    out earlier resets. Preserve non-matches instead of picking a nearest.
    """
    i, n = row["first_action"], row["steps"]
    obs = arrays[row["period_key"] + "_endpoint"]
    target = reference[3]["next_obs"][i + n - 1]
    if (
        obs.shape != (row["worlds"], 54)
        or obs.dtype != np.float32
        or not np.isfinite(obs).all()
    ):
        raise ValueError("invalid final scaling observation")
    delta = abs(obs - target)
    motors = delta[:, 28:42].max(axis=1)
    if row["max_final_target_error"] != float(motors.max()) or row[
        "max_final_joint_error"
    ] != float(delta[:, :14].max()):
        raise ValueError("inconsistent window motor or joint error")
    changed = np.flatnonzero(motors > 1e-6)
    if not len(changed):
        return []
    if row["valid_segment"]:
        raise ValueError("reset or motor drift in a qualified window")
    from ..config import Task
    from ..motion import Drive, motor_targets
    from ..paper_stages import load_start

    drive = Drive(Task.gusset())
    start = (
        drive.target
        if row["stage"] == "reset"
        else load_start(row["stage"]).arrays["drive.target"]
    )
    commands = np.clip(reference[2][i : i + n].astype(float).reshape(n, 2, 7), -1, 1)
    pose = np.broadcast_to(start, (n + 1, 2, 7)).copy()
    for j, step in enumerate(commands, 1):
        pose[:j] = np.clip(pose[:j] + step * drive.increments, drive.low, drive.limit)
    options = np.stack([motor_targets(p, drive.task) for p in pose])
    np.testing.assert_allclose(options[0], target[28:42], rtol=0, atol=1e-6)
    result = []
    for w in changed:
        error = abs(options - obs[w, 28:42]).max(axis=1)
        result.append(
            {
                "world": int(w),
                "last_reset_candidates": np.flatnonzero(error <= 1e-6).tolist(),
                "minimum_motor_error": float(error.min()),
            }
        )
    return result


def pair(group, cpu, arrays):
    from .compare import comparison

    path = group / "decision" / "report.json"
    data = read(path)
    data.pop("workdir", None)
    data["source_report_sha256"] = digest(path)
    data["id"] = group.name
    runs = [*data["baseline"]]
    for candidate in data["candidates"]:
        runs.extend(candidate["runs"])
        runs.extend(candidate.get("paced", []))
    for row in runs:
        trial = row["trial"]
        folder = group / "raw" / trial
        key = f"{group.name}_{trial}"
        row.update(periods(folder, arrays, key))
        row["phases"] = phase_stats(arrays[key])
        # A distribution of measured step times, not a paced hardware loop.
        row["period_within_40ms_pct"] = float(100 * np.mean(arrays[key] <= 0.04))
        row["period_within_50ms_pct"] = float(100 * np.mean(arrays[key] <= 0.05))
        row["against_cpu"] = comparison(folder, cpu)
        with np.load(folder / "trace.npz", allow_pickle=False) as z:
            if sha256(z["action"].tobytes()).hexdigest() != row["action_sha256"]:
                raise ValueError("action bytes differ from trial")
            arrays[key + "_peak_N"] = z["peak_N"][1:].astype(np.float32)
            arrays[key + "_packed"] = z["packed"][1:].astype(np.int8)
    return data


def physics(folder, cpu, arrays):
    from .compare import comparison

    row = read(folder / "result.json")
    mode = row["scenario"]
    row["against_cpu"] = comparison(folder, cpu)
    key = f"{folder.parent.name}_{mode}"
    row.update(periods(folder, arrays, key))
    if "momentum" in row:
        path = folder / "momentum.npz"
        row["momentum_sha256"] = digest(path)
        with np.load(path, allow_pickle=False) as z:
            err = (z["dp"] - z["contact_Ns"]) / 0.04 - z["mass"] * z["gravity"]
            np.testing.assert_array_equal(err, z["residual_N"])
            if "handoff" in z:
                arrays[key + "_handoff"] = z["handoff"]
            arrays[key + "_residual_N"] = np.max(abs(err), axis=(1, 2)).astype(
                np.float32
            )
    with (
        np.load(cpu / mode / "trajectory.npz", allow_pickle=False) as ref,
        np.load(folder / "trace.npz", allow_pickle=False) as gpu,
    ):
        n = row["against_cpu"]["common_steps"] + 1
        delta = np.column_stack(
            [
                (gpu["tray_xyz"][:n] - ref["tray_xyz"][:n])[:, None],
                gpu["box_xyz"][:n] - ref["box_xyz"][:n],
            ]
        )
        err = np.linalg.norm(delta, axis=-1) * 1000
        arrays[key + "_error_mm"] = err.astype(np.float32)
        angles = np.degrees(gpu["angles"][:n] - ref["angles"][:n])
        arrays[key + "_angle_deg"] = np.max(abs(angles), axis=1).astype(np.float32)
        for f, dtype in (("packed", np.int8), ("peak_N", np.float32)):
            arrays[key + "_" + f] = np.column_stack([ref[f][:n], gpu[f][:n]]).astype(
                dtype
            )
    return row


def save_parts(out, data, arrays):
    """Store full-precision histories in individually hashed, portable parts."""

    def part(stem, keys):
        if not keys:
            return
        path = out / (stem + ".npz")
        np.savez_compressed(path, **{k: arrays.pop(k) for k in keys})
        data[stem + "_sha256"] = digest(path)

    # Keep each archive individually downloadable and hashable, with all
    # pre-reset observations available for independent bootstrap checks.
    part(
        "pre_reset",
        [k for k in arrays if k.startswith("learner_") and k.endswith("_final")],
    )
    part("learners", [k for k in arrays if k.startswith("learner_")])
    part(
        "diagnostics",
        [k for k in arrays if k.startswith(("systems_", "mesh_sweep_", "deck_sweep_"))],
    )
    # Each 64-world withdrawal alone contains 40 MB of double-precision
    # loads. Preserve all 80 ticks and all 10 cartons, including failures.
    groups = {"history": [], "batches": [], "witnessed": []}
    for i, r in enumerate(data["batched"], 1):
        key = r["period_key"]
        if r.get("support_steps"):
            part(f"support{i}", [key + "_support"])
        if r.get("support_capture"):
            stem = "witnessed"
        else:
            stem = "history" if r["group"] in ("batch1", "batch2") else "batches"
        groups[stem].extend(k for k in arrays if k == key or k.startswith(key + "_"))
    for stem, keys in groups.items():
        part(stem, keys)
    part("samples", list(arrays))


def sample_hashes(data):
    """Return the complete ordered filename to SHA-256 binding, including v1."""
    names = [
        "samples",
        "batches",
        "history",
        "learners",
        "probes",
        "pre_reset",
        "diagnostics",
        "witnessed",
    ]
    names.extend(
        f"support{i}"
        for i, row in enumerate(data.get("batched", []), 1)
        if row.get("support_steps")
    )
    return {
        name + ".npz": data[name + "_sha256"]
        for name in names
        if name == "samples" or name.startswith("support") or name + "_sha256" in data
    }


def contact_reports(data):
    for field in ("contact_checks", "grazing_checks", "hull_checks"):
        if data.get(field):
            yield field, data[field]
    for replay in data.get("frame_replays", []):
        field = replay["family"]
        if field not in ("contact_checks", "grazing_checks", "hull_checks"):
            raise ValueError("unknown contact fixture")
        yield field, replay["report"]


def export(args):
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    arrays = {}
    host = read(args.native / "result.json")
    host.update(periods(args.native, arrays, "cpu"))
    profile = args.profile / "raw"
    probe = read(profile / "result.json")
    probe.update(periods(profile, arrays, "profile"))
    with np.load(profile / "profile.npz", allow_pickle=False) as raw:
        arrays["profile_columns"] = raw["columns"]
        arrays["profile_phases"] = raw["phases"]
        arrays["profile_samples"] = raw["samples"]
    data = {
        "format": "stone-4.1-gpu-v1",
        "hybrid_solver_revision": HYBRID,
        "monitor_columns": list(MONITOR),
        "physics_position_columns": ["tray", *[f"box{i}" for i in range(10)]],
        "paired_columns": ["cpu", "gpu"],
        "cpu_reference": host,
        "profile": probe,
        "pairs": [pair(p, args.cpu, arrays) for p in args.search],
        "validation": {},
        "kernels": [read(p) for p in args.kernels],
        "live_systems": [],
        "cpu_interventions": [read(p) for p in args.controls],
        "gpu_interventions": [read(p) for p in args.interventions],
        "contact_checks": read(args.frames[-1]) if args.frames else None,
        "grazing_checks": read(args.grazing[-1]) if args.grazing else None,
        "hull_checks": read(args.hulls[-1]) if args.hulls else None,
        "frame_replays": [
            {"family": family, "report": read(path)}
            for family, reports in (
                ("contact_checks", args.frames),
                ("grazing_checks", args.grazing),
                ("hull_checks", args.hulls),
            )
            for path in reports[:-1]
        ],
        "transfer_checks": [
            dict(
                read(p / "summary.json"),
                group=p.name,
                sha256=digest(p / "summary.json"),
            )
            for p in args.transfers
        ],
        "handoff_checks": [read(p) for p in args.handoffs],
        "tensor_handoffs": [read(p) for p in args.tensor_handoffs],
        "grip_replays": [read(p) for p in args.grip_replays],
        "exploration_checks": [read(p) for p in args.exploration],
        "depth_checks": [read(p) for p in args.depth],
        "mesh_sweeps": [],
        "mixed_checks": [read(p) for p in args.mixed],
        "tensor_checks": [],
        "training": [],
        "realtime": [],
        "learning": [],
        "rejected_learning": [],
        "batched": [],
        "ablation": [],
        "training_log_columns": [
            "terminated",
            "truncated",
            "is_success",
            "packed",
            "integrity",
            "spilled",
            "errors",
            "finite",
        ],
        "reset_checks": [read(p) for p in args.resets],
        "scale": [],
    }
    for record, file in zip(data["kernels"], args.kernels, strict=True):
        include_samples(record, file, arrays)
    for folder in args.sweeps:
        row = read(folder / "result.json")
        name = "mesh_sweep_" + folder.name
        if name in arrays:
            raise ValueError("duplicate mesh perturbation sweep")
        arrays[name] = np.frombuffer(
            (folder / "trace.npz").read_bytes(), dtype=np.uint8
        )
        data["mesh_sweeps"].append(dict(row, key=name))
    data["deck_sweeps"] = []
    for i, folder in enumerate(args.deck):
        key = f"deck_sweep_{i}"
        with np.load(folder / "trace.npz", allow_pickle=False) as trace:
            for field in ("gap", "contacts"):
                arrays[key + "_" + field] = trace[field]
        data["deck_sweeps"].append(dict(read(folder / "result.json"), key=key))
    if args.probes:
        from .incidents import audit_folder

        incidents = {}
        data["probes"] = [audit_folder(folder, incidents) for folder in args.probes]
        np.savez_compressed(out / "probes.npz", **incidents)
        data["probes_sha256"] = digest(out / "probes.npz")
    for file in args.systems:
        from .systems import load_report

        data["live_systems"].append(load_report(file, arrays))
    for group in args.validation:
        data["validation"][group.name] = {
            folder.name: physics(folder, args.cpu, arrays)
            for folder in sorted(group.iterdir())
            if folder.name in AVAILABLE and (folder / "result.json").is_file()
        }
    for group in args.tensor:
        for mode in AVAILABLE:
            folder = group / mode
            if not (folder / "result.json").is_file():
                continue
            record = read(folder / "result.json")
            sample = folder / "samples.npz"
            if record["scenario"] != mode or digest(sample) != record["samples_sha256"]:
                raise ValueError("unmatched tensor samples")
            key = f"{group.name}_{mode}_tensor"
            with np.load(sample, allow_pickle=False) as z:
                for name in ("rewards", "flags", "deltas", "drive"):
                    arrays[key + "_" + name] = z[name]
            data["tensor_checks"].append(dict(record, key=key, group=group.name))
    for group in [*args.training, *args.realtime]:
        clocked = group in args.realtime
        if clocked and group in args.training:
            raise ValueError("clocked trials and throughput trials must be separate")
        paired = []
        for folder in sorted(group.iterdir()):
            if not (folder / "result.json").is_file():
                continue
            row = read(folder / "result.json")
            if ("deadlines" in row) != clocked or (clocked and row.get("paired")):
                raise ValueError("incorrect timing protocol")
            key = f"{group.name}_{folder.name}_training"
            row.update(group=group.name, repeat=int(folder.name))
            row.update(periods(folder, arrays, key))
            with np.load(folder / "trace.npz", allow_pickle=False) as z:
                for name in ("log", "reward"):
                    arrays[key + "_" + name] = z[name]
                if ("clock_ns" in z) != clocked:
                    raise ValueError("incorrect clock sample protocol")
                if clocked:
                    arrays[key + "_clock_ns"] = z["clock_ns"]
                if row.get("paired"):
                    for name in ("xyz", "proprio"):
                        arrays[key + "_" + name] = z[name]
                    if "training_cpu_xyz" not in arrays:
                        path = args.cpu / "paced" / "trajectory.npz"
                        checksum = digest(path)
                        if checksum != metadata("paced")["trajectory_sha256"]:
                            raise ValueError("different CPU training reference")
                        with np.load(path, allow_pickle=False) as ref:
                            xyz = np.concatenate(
                                (ref["tray_xyz"][1:, None], ref["box_xyz"][1:]),
                                axis=1,
                            )
                        arrays["training_cpu_xyz"] = xyz
                        data["training_reference"] = {
                            "trajectory_sha256": checksum,
                            "xyz_sha256": sha256(xyz.tobytes()).hexdigest(),
                        }
                    paired.append(row)
            row["against_cpu"] = training_cpu(row, arrays)
            data["realtime" if clocked else "training"].append(row)
        for base, candidate in training_pairs(paired):
            candidate["pair"] = training_comparison(base, candidate, arrays)
    for group in args.learning:
        row = read(group / "result.json")
        row["group"] = group.name
        with np.load(group / "trace.npz", allow_pickle=False) as z:
            for name in LEARNING_ARRAYS:
                arrays[f"learner_{group.name}_{name}"] = z[name]
        data["learning"].append(row)
    for group in args.rejected_learning:
        from .verify_rejected import include
        from .verify_rejected import verify as verify_rejected

        row = include(group, arrays)
        row["local_checks"] = verify_rejected(row, arrays, probe["initial_sha256"])
        data["rejected_learning"].append(row)
    data["fault_replays"] = [read(p) for p in args.fault_replays]
    for group in [*args.batched, *args.ablation]:
        from .batch_data import comparison as batched_comparison

        for folder in sorted(
            (p for p in group.iterdir() if p.is_dir()), key=lambda p: int(p.name)
        ):
            row = read(folder / "result.json")
            key = f"{group.name}_{folder.name}_batch"
            row.update(group=group.name, repeat=int(folder.name))
            row.update(periods(folder, arrays, key))
            row["phases"] = phase_stats(arrays[key])
            row.update(batched_comparison(folder, row, args.cpu, arrays))
            collection = "ablation" if group in args.ablation else "batched"
            data[collection].append(row)
    reference = read_episode("success")
    for group in args.scale:
        for folder in sorted(group.iterdir()):
            if not (folder / "result.json").is_file():
                continue
            row = read(folder / "result.json")
            row.update(group=group.name, repeat=int(folder.name.split("-")[0]))
            row.update(periods(folder, arrays, f"{group.name}_{folder.name}"))
            with np.load(folder / "trace.npz", allow_pickle=False) as z:
                arrays[row["period_key"] + "_endpoint"] = z["obs"]
            row["motor_mismatches"] = window_endpoint(row, arrays, reference)
            data["scale"].append(row)
    from .qualify import batch_pairs, solver_pairs

    data["batch_pairs"] = batch_pairs(data["batched"])
    data["solver_pairs"] = solver_pairs(data["ablation"])
    save_parts(out, data, arrays)
    write(out / "summary.json", data)
    return audit(out)


def verify_time(row, arrays):
    key = row["period_key"]
    values = arrays[key]
    if not np.isfinite(values).all() or values.min() <= 0:
        raise ValueError(key)
    actual = timing(values)
    for k, v in actual.items():
        if k in row:
            np.testing.assert_allclose(v, row[k], rtol=1e-10, atol=1e-10, err_msg=key)
    if "monitor_samples" in row:
        nvml = arrays[key + "_nvml"]
        if len(nvml) != row["monitor_samples"]:
            raise ValueError("monitor length differs")
        if len(nvml):
            if (
                bool(nvml[:, 1].any()) != row["shared_gpu"]
                or int(nvml[:, 1].sum()) != row["shared_samples"]
            ):
                raise ValueError("shared GPU labels differ")
            np.testing.assert_equal(np.median(nvml[:, 3]), row["clock_median_MHz"])
        elif row["shared_gpu"] is not None:
            raise ValueError("cannot confirm GPU exclusivity")
    return len(values)


def verify_full(row, arrays):
    n = verify_time(row, arrays)
    mode = row["scenario"]
    ref = metadata(mode)
    key = row["period_key"]
    if (
        row["dt_ms"] != 0.5
        or row["control_hz"] != 25
        or row["reduction"] != "off"
        or row["steps"] != n * 80
        or row["collision_updates"] != n * 80
        or row["boundary_forwards"] != n
        or row["scene_sha256"] != ref["model"]
        or row["versions"]["runtime"] != "4.1.0"
        or row["versions"]["mjwarp"] != "4.1.0"
        or row["against_cpu"]["cpu_trajectory_sha256"] != ref["trajectory_sha256"]
        or row["against_cpu"]["gpu_trace_sha256"] != row["trace_sha256"]
    ):
        raise ValueError(f"invalid simulation accounting {key}")
    if row["passed"]:
        # The first exploratory trials recorded outcomes and contact events
        # without a separate terminal-bit column. Keep that as missing data,
        # and require the richer record for all double-scored replays.
        if row.get("evaluator") == "verify" and (
            not row["termination_match"] or not row["event_match"]
        ):
            raise ValueError(f"missing strict replay evidence {key}")
        if "terminated" in row:
            gym = read(RECORDS / mode / "gym.json")
            if any(row[k] != gym[k] for k in ("terminated", "truncated")):
                raise ValueError(f"Gym flags differ {key}")
        if n != ref["steps"] or row["action_sha256"] != ref["commands_sha256"]:
            raise ValueError(f"reference mismatch {key}")
        if (
            not row["valid"]
            or row.get("termination_match") is False
            or row.get("event_match") is False
            or row["overflow"]
            or not row["info"]["integrity"]
            or row["audit"]["external_force_detected"]
        ):
            raise ValueError(f"invalid accepted trial {key}")
        if row["info"]["outcome"] != ref["info"]["outcome"]:
            raise ValueError(f"outcome mismatch {key}")
        expected = [(v["box"], v["event"]) for v in ref["mechanism_events"]]
        actual = [(v["box"], v["event"]) for v in row["events"]]
        if expected != actual:
            raise ValueError(f"mechanism mismatch {key}")
        if mode in ("paced", "success") and not (
            row["info"]["is_success"] and row["info"]["packed"] == 6
        ):
            raise ValueError(f"incomplete packing {key}")


def verify_transfer(data):
    """Check the prefix, pre-reset faults and coverage of transfer replays."""
    sources = {}
    for row in data.get("transfer_checks", []):
        stage, w, begin, end = row["stage"], row["worlds"], row["start"], row["stop"]
        prefix = read_episode("success")[2][begin:end]
        source = {k: v for k, v in row.items() if k not in ("group", "sha256")}
        original = (json.dumps(source, indent=2, allow_nan=False) + "\n").encode()
        if stage:
            path = RECORDS / "success" / "starts" / f"{stage}.npz"
            with np.load(path, allow_pickle=False) as record:
                initial = sha256(record["state"].tobytes()).hexdigest()
        else:
            initial = data["profile"]["initial_sha256"]
        if (
            sha256(original).hexdigest() != row["sha256"]
            or stage not in (None, "draw", "transfer")
            or begin != STARTS["success"].get(stage, 0)
            or not begin < end <= 990
            or row["initial_sha256"] != initial
            or sha256(prefix.tobytes()).hexdigest() != row["actions_sha256"]
            or not np.array_equal(read_episode("paced")[2][begin:end], prefix)
            or w <= 0
            or not row["batches"]
        ):
            raise ValueError("transfer conditions disagree")
        for i, batch in enumerate(row["batches"]):
            first = {a: (b, c) for a, b, c in batch["first_ends"]}
            flags = Counter(str(c) for _, c in first.values())
            counts = batch["frame_completions"]
            large = batch["hull_completions"]
            if (
                i != batch["repeat"]
                or len(first) != len(batch["first_ends"])
                or any(
                    not 0 <= a < w or not begin < b <= end
                    for a, (b, _) in first.items()
                )
                or flags - Counter(batch["all_end_flags"])
                or len(batch["final_packed"]) != w
                or len(counts) != w
                or len(large) != w
                or any(not 0 <= x <= y for x, y in zip(large, counts, strict=True))
                or any(large)
                and row["preset"] in ("batch64", "resolved")
            ):
                raise ValueError("transfer history mismatch")
            for sample in batch["singular"]:
                step, tick = sample["action_index"], sample["tick"]
                action, bits = first.get(sample["world"], (0, 0))
                key = (row["group"], sample["key"])
                if (
                    key in sources
                    or action != step + 1
                    or not bits & (1 << 22)
                    or not 0 <= tick <= 80
                    or sample["boundary"] != (tick == 80)
                    or sample["repeat"] != i
                    or sample["time_s"] != (step * 80 + min(tick + 1, 80)) * 0.0005
                    or len(sample["normal_N"]) != len(sample["depth_m"])
                ):
                    raise ValueError(
                        "transfer frame is not from the first rejected step"
                    )
                sources[key] = row, sample
    if data.get("hull_checks"):
        root = RECORDS / "ccd/hulls"
        with np.load(root / "cases.npz", allow_pickle=False) as z:
            for entry in read(root / "cases.json")["cases"]:
                row, sample = sources.pop((entry["source_group"], entry["trial"]))
                rows = z[entry["key"] + "_contacts"]
                if (
                    entry["raw_json_sha256"] != row["sha256"]
                    or row["preset"] != entry["preset"]
                    or row["stage"] != entry["stage"]
                    or sample["world"] != entry["world"]
                    or sample["time_s"] != entry["clock_s"]
                    or (rows[:, :2] != sample["geoms"]).any()
                    or rows[:, 7:10].any()
                    or rows[:, 2].tolist() != sample["depth_m"]
                    or rows[:, 4].tolist() != sample["normal_N"]
                ):
                    raise ValueError("transfer contact provenance mismatch")
        if sources:
            raise ValueError("missing singular transfer samples")


def verify_contacts(data):
    """Reject sign errors, unjustified new contact rows and mispaired resets."""
    verify_transfer(data)
    for row in data.get("tensor_handoffs", []):
        start = STARTS["success"]["pick1"]
        cmd = read_episode("success")[2][start:1350]
        with np.load(
            RECORDS / "success/starts/pick1.npz", allow_pickle=False
        ) as record:
            initial = sha256(record["state"].tobytes()).hexdigest()
        n = row["worlds"]
        if (
            n < 1
            or not row["trials"]
            or row["stage"] != "pick1"
            or (start, 1350) != (row["start"], row["stop"])
            or row["actions_sha256"] != sha256(cmd.tobytes()).hexdigest()
            or row["initial_sha256"] != initial
        ):
            raise ValueError("incorrect large-batch handoff conditions")
        for i, r in enumerate(row["trials"]):
            status = np.asarray(
                [r[k] for k in ("carried", "delivered", "seated", "packed")]
            )
            if (
                r["repeat"] != i
                or status.shape != (4, n)
                or not np.isin(status, [0, 1]).all()
                or not np.array_equal(status[3], np.all(status[:3], axis=0))
                or len(r["sat"]) not in (0, n)
                or any(k < 0 for k in r["sat"])
                or any(
                    not 0 <= x["world"] < n
                    or not 0 <= x["box"] < 10
                    or x["hand"] not in (0, 1)
                    or not start <= x["step"] < 1350
                    for x in r["losses"]
                )
            ):
                raise ValueError("incorrect large-batch handoff record")
    for field, frames in contact_reports(data):
        grazing = field != "contact_checks"
        manifest = RECORDS / "ccd"
        if grazing:
            manifest = manifest / ("hulls" if field == "hull_checks" else "grazing")
        if (
            frames["samples_sha256"] != digest(manifest / "cases.npz")
            or frames["versions"]["runtime"] != "4.1.0"
        ):
            raise ValueError("incorrect contact fixtures")
        cases = read(manifest / "cases.json")["cases"]
        for sample, case in zip(frames["cases"], cases, strict=True):
            added = sample["additional_pairs"]
            if (
                sample["key"] != case["key"]
                or sample["reason"] != case["reason"]
                or sample["time_s"] != case["clock_s"]
                or sample["corrected_count"] - sample["native_count"]
                != sum(len(p["depths_m"]) for p in added)
                or len(added) != int(case["reason"] == "loss")
                or not grazing
                and max(sample["cpu_gap_m"], sample["sat_gap_m"]) >= 0
                or grazing
                and max(abs(sample["cpu_gap_m"]), abs(sample["sat_gap_m"])) >= 1e-6
                or abs(sample["cpu_gap_m"] - sample["sat_gap_m"]) > 2e-6
            ):
                raise ValueError("unconfirmed CCD correction")
            native = np.asarray(sample["native_pair"]).reshape(-1, 13)
            recovered = np.asarray(sample["recovered_pair"]).reshape(-1, 13)
            if (
                len(native) != sample["changed_frames"]
                or native[:, 4:7].any()
                or len(recovered) == 0
                or (recovered[:, 4:7] @ np.array(sample["sat_direction"]) < 0.99).any()
                or abs(recovered[:, 3].min() - sample["sat_gap_m"]) > 2e-6
            ):
                raise ValueError("invalid recovered frame")
            if len(native):
                np.testing.assert_array_equal(native[:, :4], recovered[:, :4])
            if field == "hull_checks" and (
                sample["legacy_fault"] != 8
                or sample["hull_completions"] != len(recovered)
                or abs(recovered[:, 3].min() - sample["sat_gap_m"]) > 1e-6
            ):
                raise ValueError("incorrect large-hull completion")
            for pair in added:
                if (
                    pair["geoms"] != sample["geoms"]
                    or min(pair["depths_m"]) >= -1e-6
                    or pair["sat_gap_m"] >= 0
                    or pair["cpu_gap_m"] >= 0
                    or pair["min_dot"] < 0.99
                ):
                    raise ValueError("unsupported new contact")
            if sorted(c["target_um"] for c in sample["controls"]) != [
                -128,
                -64,
                -16,
                -4,
                -1,
                1,
                4,
                16,
                64,
                128,
            ]:
                raise ValueError("missing separation controls")
            for c in sample["controls"]:
                if (
                    c["cpu_gap_m"] * c["target_um"] <= 0
                    or c["sat_gap_m"] * c["target_um"] <= 0
                    or bool(c["robust"]) != (c["target_um"] < 0)
                ):
                    raise ValueError("separation control mismatch")
    for test in data.get("handoff_checks", []):
        groups = test["groups"]
        for group in groups:
            for field in (
                "mode",
                "stage",
                "initial_sha256",
                "action_sha256",
                "steps",
                "first_action",
                "worlds",
                "repeats",
            ):
                if group[field] != groups[0][field]:
                    raise ValueError("unequal handoff conditions")
            expected = [
                (r, w) for r in range(group["repeats"]) for w in range(group["worlds"])
            ]
            if [(r["repeat"], r["world"]) for r in group["trials"]] != expected:
                raise ValueError("missing handoff trial")
            for r in group["trials"]:
                if (
                    r["delivered"]
                    and (
                        not r["carried"]
                        or r["delivery_s"] is None
                        or r["longest_overlap_s"] < 0.008 - 1e-10
                    )
                    or not 0
                    <= r["loaded_zero_normals"]
                    <= r["zero_normals"]
                    <= r["contact_rows"]
                ):
                    raise ValueError("invalid handoff evidence")


def verify_tensor(row, arrays):
    mode = row["scenario"]
    doc = metadata(mode)
    key = row["key"]
    n = row["control_steps"]
    rewards, flags, diff, drive = [
        arrays[key + "_" + name] for name in ("rewards", "flags", "deltas", "drive")
    ]
    if (
        not row["instrumented"]
        or n * 80 != row["substeps"]
        or row["versions"]["runtime"] != "4.1.0"
        or row["scene_sha256"] != doc["model"]
        or rewards.shape != (n, 2)
        or flags.shape != (n, 4)
        or diff.shape != (n, 3)
        or drive.shape != (n, 2)
        or not all(np.isfinite(x).all() for x in (rewards, diff, drive))
        or not row["matched_termination"]
        or not np.array_equal(flags[:, :2], flags[:, 2:])
        or flags[:-1].any()
        or list(flags[-1, :2]) != [row["terminated"], row["truncated"]]
    ):
        raise ValueError("invalid tensor audit")
    peak = np.max(abs(rewards[:, 0] - rewards[:, 1]))
    if peak > 2e-6 or np.max(abs(diff)) > 1e-8 or np.max(abs(drive)) > 1e-6:
        raise ValueError("device scoring mismatch")
    np.testing.assert_allclose(
        [peak, *rewards.sum(axis=0), *diff.max(axis=0), *drive.max(axis=0)],
        [
            row[k]
            for k in (
                "max_reward_delta",
                "host_return",
                "cuda_return",
                "max_potential_delta",
                "max_history_delta",
                "max_geometry_delta_m",
                "max_target_delta",
                "max_motor_delta",
            )
        ],
        rtol=1e-10,
        atol=1e-12,
    )
    if row["passed"]:
        gym = read(RECORDS / mode / "gym.json")
        if (
            row["action_sha256"] != doc["commands_sha256"]
            or n != doc["steps"]
            or not row["info"]["integrity"]
            or row["info"]["outcome"] != doc["info"]["outcome"]
            or row["info"]["is_success"] != (mode in ("success", "paced"))
            or any(row[k] != gym[k] for k in ("terminated", "truncated"))
            or [(v["box"], v["event"]) for v in row["events"]]
            != [(v["box"], v["event"]) for v in doc["mechanism_events"]]
        ):
            raise ValueError("accepted tensor episode differs from reference")


def training_pairs(rows):
    """Require complete pairs in alternating order, including failed trials."""
    rows = sorted(rows, key=lambda r: r["repeat"])
    if len(rows) % 2 or [r["repeat"] for r in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("missing CUDA training pair")
    for i in range(0, len(rows), 2):
        base, candidate = rows[i : i + 2][:: -1 if i % 4 else 1]
        if base["preset"] != "baseline" or candidate["preset"] == "baseline":
            raise ValueError("reversed CUDA control")
        for k in (
            "scene_sha256",
            "initial_sha256",
            "action_sha256",
            "versions",
            "steps",
            "gpu",
            "group",
        ):
            if base[k] != candidate[k]:
                raise ValueError(f"CUDA pair differs in {k}")
        yield base, candidate


def training_comparison(base, candidate, arrays):
    """Compare all logged pre-reset control frames, excluding the initial state."""
    a = base["period_key"]
    b = candidate["period_key"]
    n = min(
        r.get("against_cpu", {}).get(
            "common_steps", len(arrays[r["period_key"] + "_xyz"])
        )
        for r in (base, candidate)
    )
    xyz = arrays[a + "_xyz"][:n].astype(float)
    diff = (arrays[b + "_xyz"][:n] - xyz) * 1000
    delta = np.linalg.norm(diff, axis=2)
    when, which = np.unravel_index(delta.argmax(), delta.shape)
    obs = arrays[b + "_proprio"][:n].astype(float) - arrays[a + "_proprio"][:n]
    force = obs[:, 42:].reshape(-1, 2, 6)[:, :, :3]
    ok = all(
        r["passed"] and r["valid"] and r["shared_gpu"] is False
        for r in (base, candidate)
    )
    return {
        "baseline_key": a,
        "common_steps": n,
        "valid_comparison": ok,
        "speedup": candidate["rtf"] / base["rtf"] if ok else None,
        "position_rms_mm": float(np.sqrt(np.mean(delta**2))),
        "max_position_mm": float(delta.max()),
        "max_position_object": "tray" if not which else f"box{which - 1}",
        "max_position_time_s": float(when + 1) * 0.04,
        "wrist_force_rms_N": float(np.sqrt(np.mean(force**2))),
        "max_abs_control_error": float(abs(obs[:, 28:42]).max()),
    }


def training_cpu(row, arrays, ref=None):
    """Check task signals independently of origin errors, including failures.

    Stop at the first reset. A new episode after an early termination does
    not have a corresponding CPU state on this reference trajectory.
    """
    key = row["period_key"]
    if ref is None:
        ref = read_episode("paced")[3]
    log = arrays[key + "_log"]
    ends = np.flatnonzero(log[:, :2].any(axis=1))
    n = int(ends[0]) + 1 if len(ends) else len(log)
    flags = ref["packed_after"][:n] != log[:n, 3]
    edges = np.flatnonzero(np.diff(flags, prepend=False, append=False))
    spans = edges[1::2] - edges[::2]
    result = {
        "common_steps": n,
        "packed_at_stop": int(log[n - 1, 3]),
        "packed_mismatch_frames": int(flags.sum()),
        "longest_mismatch_steps": int(spans.max(initial=0)),
        "longest_start_step": int(edges[2 * spans.argmax()] + 1)
        if spans.size
        else None,
    }
    if row.get("paired"):
        delta = arrays[key + "_xyz"][:n] - arrays["training_cpu_xyz"][:n]
        error = 1000 * np.linalg.norm(delta, axis=2)
        obs = arrays[key + "_proprio"][:n].astype(float) - ref["next_obs"][:n]
        force = obs[:, 42:].reshape(-1, 2, 6)[:, :, :3]
        result.update(
            position_rms_mm=float(np.sqrt(np.mean(error**2))),
            max_position_mm=float(error.max()),
            wrist_force_rms_N=float(np.sqrt(np.mean(force**2))),
            max_abs_control_error=float(abs(obs[:, 28:42]).max()),
        )
    return result


def verify_training(row, arrays):
    key = row["period_key"]
    n = verify_time(row, arrays)
    ref = metadata("paced")
    log = arrays[key + "_log"]
    reward = arrays[key + "_reward"]
    if (
        row["scenario"] != "paced"
        or row["evaluator"] != "tensor"
        or row["versions"]["runtime"] != "4.1.0"
        or row["versions"]["mjwarp"] != "4.1.0"
        or row["action_sha256"] != ref["commands_sha256"]
        or row["scene_sha256"] != ref["model"]
        or not n == row["control_steps"] == ref["steps"]
        or row["dt_ms"] != 0.5
        or row["control_hz"] != 25
        or row["steps"] != 80 * n
        or log.shape != (n, 8)
        or reward.shape != (n,)
        or not np.isfinite(reward).all()
        or not np.isin(log[:, [0, 1, 2, 4, 5, 7]], [0, 1]).all()
        or (log[:, 3] < 0).any()
        or row["packed"] != log[-1, 3]
        or classify(log) != (row["valid"], row["passed"])
    ):
        raise ValueError(f"invalid training evidence {key}")
    np.testing.assert_allclose(
        [reward.sum(dtype=float), 100 * np.mean(arrays[key] <= 0.04)],
        [row["reward_sum"], row["period_within_40ms_pct"]],
        rtol=1e-10,
    )
    if row.get("paired"):
        xyz = arrays[key + "_xyz"]
        obs = arrays[key + "_proprio"]
        if (
            xyz.shape != (n, 11, 3)
            or obs.shape != (n, 54)
            or not np.isfinite(xyz).all()
            or not np.isfinite(obs).all()
        ):
            raise ValueError("invalid paired state record")
    expected = training_cpu(row, arrays)
    actual = row.get("against_cpu", {})
    if (
        expected.keys() != actual.keys()
        or expected.get("max_abs_control_error", 0) > 1e-6
    ):
        raise ValueError("unmatched CPU state or motor targets")
    for field, value in expected.items():
        if isinstance(value, float):
            np.testing.assert_allclose(actual[field], value, rtol=1e-9, atol=1e-12)
        elif actual[field] != value:
            raise ValueError(f"incorrect CPU comparison in {field}")


def verify_mixed(row):
    stages = [None, *NAMES]
    events = row["events"]
    n = row["steps"] * len(stages)
    expected = {("withdraw", "success"), ("before_drop", "off_table")}
    witnessed = {(x["stage"], x["outcome"]) for x in events}
    if (
        row["versions"]["runtime"] != "4.1.0"
        or row["stages"] != stages
        or len(row["initial_sha256"]) != row["worlds"]
        or row["worlds"] != len(stages)
        or n != row["transitions"]
        or n * 80 != row["substeps"]
        or not (row["matched_reset"] and row["matched_termination"])
        or row["max_reward_delta"] > 2e-6
        or row["max_geometry_delta_m"] > 1e-8
        or row["max_history_delta"] > 1e-8
        or row["max_potential_delta"] > 1e-8
        or row["max_target_delta"] > 1e-12
        or row["reset_counts"] != dict(Counter(x["outcome"] for x in events))
        or any(
            not 1 <= x["step"] <= row["steps"]
            or not 0 <= x["world"] < len(stages)
            or stages[x["world"]] != x["stage"]
            for x in events
        )
        or (row["steps"] >= 98 and expected <= witnessed) != row["passed"]
    ):
        raise ValueError("invalid heterogeneous batch evidence")
    # A seed alone does not determine this action stream. After a reset the
    # driver returns to that world's own demonstration offset. Reconstruct
    # each command using the observed events, without any CUDA dependencies.
    reset = {(e["step"], e["world"]) for e in events}
    if len(reset) != len(events) or row["perturbation"] != 0.0125:
        raise ValueError("invalid mixed-action protocol")
    modes = [NAMES.get(stage, "success") for stage in stages]
    commands = {mode: read_episode(mode)[2] for mode in set(modes)}
    starts = [STARTS[m].get(s, 0) for m, s in zip(modes, stages, strict=True)]
    for w, stage in enumerate(stages[1:], 1):
        path = RECORDS / modes[w] / "starts" / f"{stage}.npz"
        with np.load(path, allow_pickle=False) as record:
            if (
                sha256(record["state"].tobytes()).hexdigest()
                != row["initial_sha256"][w]
            ):
                raise ValueError("incorrect mixed-stage initial state")
    idx = starts.copy()
    rng = np.random.default_rng(row["seed"])
    stream = sha256()
    for step in range(1, row["steps"] + 1):
        u = rng.uniform(-0.0125, 0.0125, (len(stages), 14)).astype(np.float32)
        for w, stage in enumerate(stages):
            reference = commands[modes[w]]
            if idx[w] < len(reference):
                if stage in ("before_drop", "withdraw"):
                    u[w] = reference[idx[w]]
                else:
                    u[w] += reference[idx[w]]
            idx[w] = starts[w] if (step, w) in reset else idx[w] + 1
        stream.update(np.clip(u, -1, 1).tobytes())
    if stream.hexdigest() != row["action_sha256"]:
        raise ValueError("action bytes disagree with the reset log")


def archive(root, data):
    """Open a verified bundle, with lazy access across separate archives."""
    from collections import ChainMap
    from contextlib import ExitStack, contextmanager

    @contextmanager
    def opened():
        with ExitStack() as stack:
            tables = []
            seen = set()
            for filename, checksum in sample_hashes(data).items():
                path = root / filename
                if digest(path) != checksum:
                    raise ValueError(f"wrong {path.stem} archive")
                src = stack.enter_context(np.load(path, allow_pickle=False))
                if len(src.files) != len(set(src.files)) or seen.intersection(
                    src.files
                ):
                    raise ValueError("duplicate sample names")
                seen.update(src.files)
                tables.append(src)
            yield ChainMap(*tables)

    return opened()


def audit(root=BUNDLE):
    """Recompute throughput and check the distinction between task and speed."""
    data = read(root / "summary.json")
    if data["hybrid_solver_revision"] != HYBRID:
        raise ValueError("wrong evidence or optimizer revision")
    trials = 0
    verify_contacts(data)
    for item in data.get("exploration_checks", []):
        from .verify_exploration import check

        check(item)
    for row in data.get("mixed_checks", []):
        verify_mixed(row)
    initial = data["profile"]["initial_sha256"]
    if any(r["initial_sha256"][0] != initial for r in data.get("mixed_checks", [])):
        raise ValueError("incorrect initial folded stack in mixed batch")
    replays = [
        *data.get("batched", []),
        *data.get("ablation", []),
        *data.get("training", []),
        *data.get("realtime", []),
        *data.get("tensor_checks", []),
        *(r for p in data["pairs"] for r in p["baseline"]),
        *(r for group in data["validation"].values() for r in group.values()),
    ]
    if any(r["initial_sha256"] != initial for r in replays):
        raise ValueError("full-scene reset mismatch")
    for row in data["cpu_interventions"]:
        if row["mujoco"] != "4.1.0" or not all(row["checks"].values()):
            raise ValueError("invalid CPU intervention")
    for run in data["gpu_interventions"]:
        for row in run["pairs"]:
            if row["passed"] and (
                not row["valid"]
                or row["changed_steps"] == 0
                or len(set(row["action_sha256"])) != 2
                or row["planned_steps"] != row["executed_steps"]
                or row["executed_steps"] + row["prefix_steps"]
                != metadata(row["mode"])["steps"]
                or not row["original"]["witnessed"]
                or row["edited"]["witnessed"]
                or (row["mode"] == "drop" and not row["edited"]["right_contact_at_end"])
            ):
                raise ValueError("invalid GPU intervention")
    with archive(root, data) as arrays:
        if data.get("deck_sweeps"):
            from .verify_deck import verify as verify_deck

            verify_deck(data["deck_sweeps"], arrays)
        for sweep in data.get("mesh_sweeps", []):
            from .verify_sweep import verify as verify_sweep

            verify_sweep(sweep, arrays[sweep["key"]])
        if data.get("rejected_learning"):
            from .incidents import compare_audit
            from .verify_rejected import verify as verify_rejected

            groups = [
                row["group"] for row in data["learning"] + data["rejected_learning"]
            ]
            if len(groups) != len(set(groups)):
                raise ValueError("duplicate or reused learning group")
            for row in data["rejected_learning"]:
                checks = verify_rejected(row, arrays, initial)
                if checks or "local_checks" in row:
                    compare_audit(checks, row["local_checks"])
        for replay in data.get("fault_replays", []):
            from .verify_faults import check as check_faults

            check_faults(replay, data["rejected_learning"], arrays)
        if data.get("depth_checks"):
            from .verify_depth import check as check_depth
            from .verify_depth import link_probes

            link_probes(data["probes"], arrays)
            for item in data["depth_checks"]:
                check_depth(item)
        for item in data.get("probes", []):
            from .incidents import verify_probe

            verify_probe(item, arrays)
        for report in data["kernels"]:
            verify_grouping(report, arrays)
        for sample in data.get("live_systems", []):
            from .systems import verify_report

            verify_report(sample, arrays)
        for row in data.get("tensor_checks", []):
            verify_tensor(row, arrays)
        if any(r.get("paired") for r in data.get("training", [])):
            xyz = arrays["training_cpu_xyz"]
            cpu = metadata("paced")
            if (
                xyz.shape != (cpu["steps"], 11, 3)
                or xyz.dtype != np.float64
                or not np.isfinite(xyz).all()
                or data["training_reference"]
                != {
                    "trajectory_sha256": cpu["trajectory_sha256"],
                    "xyz_sha256": sha256(xyz.tobytes()).hexdigest(),
                }
            ):
                raise ValueError("different CPU training reference")
        for row in data.get("training", []):
            if "deadlines" in row or row["period_key"] + "_clock_ns" in arrays:
                raise ValueError("clocked record used for throughput")
            verify_training(row, arrays)
        for row in data.get("realtime", []):
            from .cadence import analyze
            from .cadence import periods as clock_periods

            verify_training(row, arrays)
            key = row["period_key"]
            bounds = arrays[key + "_clock_ns"]
            if row.get("paired") or analyze(bounds, STAGES) != row["deadlines"]:
                raise ValueError("incorrect absolute-clock results")
            np.testing.assert_array_equal(clock_periods(bounds), arrays[key])
        for row in data.get("learning", []):
            from .verify_learning import audit as verify_learning

            if (
                row["versions"]["runtime"] != "4.1.0"
                or len(row["stages"]) != row["worlds"]
                or len(row["initial_sha256"]) != row["worlds"]
            ):
                raise ValueError("invalid actor-critic setup")
            starts = {"reset": initial}
            for stage, state in zip(row["stages"], row["initial_sha256"], strict=True):
                if stage not in starts:
                    src = RECORDS / NAMES[stage] / "starts" / f"{stage}.npz"
                    with np.load(src, allow_pickle=False) as z:
                        starts[stage] = sha256(z["state"].tobytes()).hexdigest()
                if starts[stage] != state:
                    raise ValueError("invalid actor-critic reset")
            trace = {k: arrays[f"learner_{row['group']}_{k}"] for k in LEARNING_ARRAYS}
            for k, v in verify_learning(row, trace).items():
                if isinstance(v, float | list):
                    np.testing.assert_allclose(row[k], v, atol=1e-12, rtol=1e-10)
                elif row[k] != v:
                    raise ValueError("invalid actor-critic result")
        for row in [*data.get("batched", []), *data.get("ablation", [])]:
            from .batch_data import verify

            verify(row, arrays, verify_time(row, arrays))
            expected_phases = phase_stats(arrays[row["period_key"]])
            if row["phases"].keys() != expected_phases.keys():
                raise ValueError("incomplete batch timing windows")
            for name, part in expected_phases.items():
                for key, expected in part.items():
                    np.testing.assert_allclose(
                        row["phases"][name][key], expected, rtol=1e-10, atol=1e-12
                    )
        from .qualify import batch_pairs, solver_pairs

        if data.get("batch_pairs", []) != batch_pairs(data.get("batched", [])):
            raise ValueError("unmatched or unqualified parallel timing")
        if data.get("solver_pairs", []) != solver_pairs(data.get("ablation", [])):
            raise ValueError("unmatched or unqualified solver timing")
        if data.get("grip_replays"):
            from .grip_checks import verify_replays

            verify_replays(data, arrays)
        pairs = [r for r in data.get("training", []) if r.get("paired")]
        for name in {r["group"] for r in pairs}:
            for base, candidate in training_pairs(
                r for r in pairs if r["group"] == name
            ):
                expected = training_comparison(base, candidate, arrays)
                for k, v in expected.items():
                    if isinstance(v, float):
                        np.testing.assert_allclose(
                            candidate["pair"][k], v, rtol=1e-9, atol=1e-12
                        )
                    elif candidate["pair"][k] != v:
                        raise ValueError(f"CUDA training mismatch in {k}")
        cpu = data["cpu_reference"]
        if cpu["commands_sha256"] != metadata(cpu["scenario"])["commands_sha256"]:
            raise ValueError("wrong CPU actions")
        verify_time(cpu, arrays)
        probe = data["profile"]
        if verify_time(probe, arrays) != len(arrays["profile_samples"]):
            raise ValueError("profile does not have one sample per control interval")
        for row in probe["phases"]:
            samples = arrays["profile_samples"]
            if row["phase"] != "all":
                samples = samples[arrays["profile_phases"] == row["phase"]]
            if len(samples) != row["samples"]:
                raise ValueError("wrong number of profiling samples")
            _, loop, gpu, factor, *parts = samples.mean(axis=0)
            np.testing.assert_allclose(
                [loop, gpu, factor, *[100 * t / gpu for t in parts]],
                [
                    row["loop_us"],
                    row["gpu_us"],
                    row["initial_factor_us"],
                    *[row[k + "_pct"] for k in arrays["profile_columns"][4:]],
                ],
            )
        for group in data["pairs"]:
            for row in group["baseline"]:
                trials += 1
                verify_full(row, arrays)
                if row["settings"].get("condition_frames"):
                    raise ValueError("non-native CCD baseline")
            speed = np.median([x["rtf"] for x in group["baseline"]])
            if group["selected"] is not None and not any(
                x["accepted"] and x["name"] == group["selected"]
                for x in group["candidates"]
            ):
                raise ValueError("invalid optimizer selection")
            for candidate in group["candidates"]:
                for run, base in zip(candidate["runs"], group["baseline"], strict=True):
                    trials += 1
                    verify_full(run, arrays)
                    if run["settings"].get("condition_frames"):
                        raise ValueError("non-native CCD speed candidate")
                    if any(
                        run[k] != base[k]
                        for k in (
                            "initial_sha256",
                            "action_sha256",
                            "scene_sha256",
                            "steps",
                        )
                    ):
                        raise ValueError("unpaired states or actions")
                    if candidate["accepted"] and (
                        not run["passed"]
                        or not base["passed"]
                        or run["shared_gpu"] is not False
                        or base["shared_gpu"] is not False
                        or run.get("instrumented")
                        or base.get("instrumented")
                        or run["rtf"] < group["objective"]["target_rtf"]
                    ):
                        raise ValueError("unqualified speed claim")
                np.testing.assert_allclose(
                    candidate["speedup"],
                    np.median([x["rtf"] for x in candidate["runs"]]) / speed,
                )
        for group in data["validation"].values():
            for row in group.values():
                verify_full(row, arrays)
                key = row["period_key"]
                error = arrays[key + "_error_mm"].astype(float)
                actual = [np.sqrt(np.mean(error**2)), error.max()]
                expected = [
                    row["against_cpu"][k]
                    for k in ("position_rms_mm", "max_position_mm")
                ]
                np.testing.assert_allclose(actual, expected, rtol=1e-6)
                if "momentum" in row:
                    momentum = row["momentum"]
                    if (
                        momentum["intervals"] != row["control_steps"]
                        or len(momentum["objects"]) != 21
                        or (row["passed"] and not momentum["finite"])
                    ):
                        raise ValueError("invalid momentum audit")
                    if "first_box" in momentum:
                        grip = arrays[key + "_handoff"]
                        report = momentum["first_box"]
                        if (
                            grip.shape != (report["samples"], 5)
                            or not np.isfinite(grip).all()
                        ):
                            raise ValueError("missing handoff measurements")
                        if len(grip):
                            np.testing.assert_allclose(
                                np.diff(grip[:, 0]), 0.0005, atol=1e-10
                            )
                        if report["first_loss_s"] is not None:
                            at = grip[
                                np.argmin(abs(grip[:, 0] - report["first_loss_s"]))
                            ]
                            v = report["at_loss"]
                            np.testing.assert_allclose(
                                [at[0], min(at[1:3]), at[3], at[4]],
                                [
                                    report["first_loss_s"],
                                    v["min_pad_N"],
                                    v["deck_N"],
                                    v["opposition"],
                                ],
                            )
                    np.testing.assert_allclose(
                        arrays[key + "_residual_N"].max(),
                        row["momentum"]["peak_component_N"],
                        rtol=1e-6,
                    )
        reference = read_episode("success")
        commands = reference[2]
        for row in data["scale"]:
            n = verify_time(row, arrays)
            speed = n * row["worlds"] / row["wall_s"]
            np.testing.assert_allclose(
                [speed, speed * 0.04],
                [row["transitions_per_second"], row["aggregate_rtf"]],
            )
            i = 0 if row["stage"] == "reset" else STARTS["success"][row["stage"]]
            if (
                n != row["steps"]
                or row["substeps_per_world"] != 80 * n
                or i != row["first_action"]
                or i + n > len(commands)
                or row["action_sha256"]
                != sha256(commands[i : i + n].tobytes()).hexdigest()
                or row["valid_segment"]
                and row["flags"]
            ):
                raise ValueError("invalid benchmark window")
            if "motor_mismatches" in row:
                actual = window_endpoint(row, arrays, reference)
                if len(actual) != len(row["motor_mismatches"]):
                    raise ValueError("missing endpoint diagnostics")
                for a, b in zip(actual, row["motor_mismatches"], strict=True):
                    if any(a[k] != b[k] for k in ("world", "last_reset_candidates")):
                        raise ValueError("invalid last reset candidates")
                    np.testing.assert_allclose(
                        a["minimum_motor_error"], b["minimum_motor_error"], atol=1e-12
                    )
    return {
        "trials": trials,
        "grouping_comparisons": sum(
            len(k.get("pair_grouping", [])) for k in data["kernels"]
        ),
        "validation_runs": sum(map(len, data["validation"].values())),
        "tensor_runs": len(data.get("tensor_checks", [])),
        "training_runs": len(data.get("training", [])),
        "clocked_runs": len(data.get("realtime", [])),
        "live_systems": sum(
            r["metrics"]["checked"] for r in data.get("live_systems", [])
        ),
        "newton_decisions": sum(
            r["metrics"]["iterations"] for r in data.get("live_systems", [])
        ),
        "actor_updates": sum(r["updates"] for r in data.get("learning", [])),
        "rejected_rollouts": len(data.get("rejected_learning", [])),
        "mesh_queries": sum(
            r["result"]["queries"] for r in data.get("mesh_sweeps", [])
        ),
        "deck_queries": sum(
            (r["result"]["anchor_poses"] + r["result"]["perturbed"]) * 2
            for r in data.get("deck_sweeps", [])
        ),
        "rejected_tapes": sum(
            len(r["records"]) for r in data.get("rejected_learning", [])
        ),
        "batched_runs": len(data.get("batched", [])),
        "ablation_runs": len(data.get("ablation", [])),
        "qualified_batch_pairs": sum(
            row["speedup"] is not None for row in data.get("batch_pairs", [])
        ),
        "grip_replays": sum(len(r["cases"]) for r in data.get("grip_replays", [])),
        "mixed_transitions": sum(
            x["transitions"] for x in data.get("mixed_checks", [])
        ),
        "windows": len(data["scale"]),
        "probe_transitions": sum(
            v["report"]["repeats"] * v["report"]["worlds"] * v["report"]["steps"]
            for v in data.get("probes", [])
        ),
        "interventions": sum(len(x["pairs"]) for x in data["gpu_interventions"]),
        "contact_cases": len((data.get("contact_checks") or {}).get("cases", [])),
        "prior_frame_cases": sum(
            len(item["report"]["cases"]) for item in data.get("frame_replays", [])
        ),
        "depth_poses": sum(
            len(case["measurements"])
            for report in data.get("depth_checks", [])
            for case in report["cases"]
        ),
        "grazing_cases": len((data.get("grazing_checks") or {}).get("cases", [])),
        "hull_cases": len((data.get("hull_checks") or {}).get("cases", [])),
        "transfer_windows": sum(
            len(r["batches"]) * r["worlds"] for r in data.get("transfer_checks", [])
        ),
        "tensor_handoff_windows": sum(
            len(r["trials"]) * r["worlds"] for r in data.get("tensor_handoffs", [])
        ),
        "handoff_windows": sum(
            len(g["trials"])
            for t in data.get("handoff_checks", [])
            for g in t["groups"]
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check")
    check.add_argument("--root", type=Path, default=BUNDLE)
    new = sub.add_parser("export")
    for name in ("out", "cpu", "native", "profile"):
        new.add_argument("--" + name, type=Path, required=True)
    for name in ("search", "validation", "kernels", "scale"):
        new.add_argument("--" + name, type=Path, nargs="+", required=True)
    for name in ("frames", "grazing", "hulls"):
        new.add_argument("--" + name, type=Path, nargs="+", default=[])
    new.add_argument("--tensor-handoffs", type=Path, nargs="+", default=[])
    new.add_argument("--grip-replays", type=Path, nargs="+", default=[])
    new.add_argument("--exploration", type=Path, nargs="+", default=[])
    new.add_argument("--rejected-learning", type=Path, nargs="+", default=[])
    new.add_argument("--fault-replays", type=Path, nargs="+", default=[])
    for name in (
        "transfers",
        "controls",
        "interventions",
        "resets",
        "handoffs",
        "tensor",
        "training",
        "realtime",
        "systems",
        "depth",
        "sweeps",
        "deck",
        "probes",
        "learning",
        "batched",
        "ablation",
        "mixed",
    ):
        new.add_argument("--" + name, type=Path, nargs="+", default=[])
    args = parser.parse_args()
    print(audit(args.root) if args.cmd == "check" else export(args))

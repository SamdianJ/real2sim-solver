"""Read Stone 4.1 records on a catalog machine without the GPU stack."""

import csv
import json
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "runners/stone"
PACKAGE = RUNNER / "stone"
HERE = PACKAGE / "reports/gusset41"
OLD = PACKAGE / "reports/gusset"
MODES = ("paced", "success", "tip", "bridge", "drop")


def load(file):
    return json.loads(file.read_bytes())


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


class Stone41Archive(unittest.TestCase):
    def test_protocol_references(self):
        path = ROOT / "evidence/stone/protocol-4.1.json"
        protocol = load(path)
        self.assertEqual(
            protocol["source_sha256"], digest(ROOT / protocol["source_protocol"])
        )
        self.assertEqual(protocol["environment"]["mujoco"], "4.1.0")
        bench = protocol["benchmark"]
        self.assertEqual(bench["training_preset"], "sat_bidir")
        self.assertEqual(bench["batched_preset"], "sat_bidir_grouped")
        self.assertEqual(bench["cuda_pair_group"], "train7")
        self.assertEqual(bench["summary_sha256"], digest(ROOT / bench["all_trials"]))
        self.assertEqual(bench["samples_sha256"], digest(ROOT / bench["samples"]))
        gpu = load(ROOT / bench["all_trials"])
        self.assertEqual(bench["optimizer_revision"], gpu["hybrid_solver_revision"])
        self.assertEqual(bench["solver_group"], "isolate3")
        self.assertEqual(bench["batched_group"], "batch5")
        self.assertEqual(bench["validation_group"], "validated6")
        self.assertEqual(bench["single_tensor_group"], "train8")
        self.assertEqual(bench["scale_group"], "scale7")
        parts = {
            "batches",
            "probes",
            "history",
            "learners",
            "pre_reset",
            "diagnostics",
            "witnessed",
        }
        support = {
            f"support{i}"
            for i, r in enumerate(gpu["batched"], 1)
            if r.get("support_steps")
        }
        self.assertEqual(len(support), 12)
        self.assertEqual(set(bench["sample_parts"]), parts | support)
        self.assertEqual(
            bench["sample_hashes"],
            {
                name + ".npz": gpu[name + "_sha256"]
                for name in parts | support | {"samples"}
            },
        )
        self.assertEqual(
            set(bench["sample_hashes"]), {p.name for p in (HERE / "gpu").glob("*.npz")}
        )
        for name, file in bench["sample_parts"].items():
            self.assertEqual(ROOT / file, HERE / "gpu" / f"{name}.npz")
            self.assertEqual(digest(ROOT / file), gpu[f"{name}_sha256"])
            self.assertLess((ROOT / file).stat().st_size, 100_000_000)
        for name in ("solver_pairs", "live_systems"):
            self.assertEqual(bench[name], gpu[name])
        for source in bench["solver_checks"]:
            self.assertTrue((PACKAGE / source).is_file())
        expected = {
            (engine, mode)
            for engine in ("mujoco-41", "newton-sat-bidir")
            for mode in MODES
        }
        for r in protocol["references"]:
            expected.remove((r["engine"], r["mode"]))
            doc = load(HERE / r["mode"] / "manifest.json")
            self.assertEqual(r["steps"], doc["steps"])
            self.assertEqual(r["commands_sha256"], doc["commands_sha256"])
            self.assertEqual(r["held_steps"], doc["added_holds"])
            result = load(ROOT / r["manifest"])
            if r["engine"] == "newton-sat-bidir":
                self.assertEqual(r["key"], ["validation", "validated6", r["mode"]])
                for key in r["key"]:
                    result = result[key]
                self.assertTrue(result["passed"] and result["instrumented"])
                self.assertEqual(result["trace_sha256"], r["trace_sha256"])
                self.assertEqual(result["momentum_sha256"], r["momentum_sha256"])
                events = result["events"]
            else:
                self.assertEqual(result, doc)
                self.assertEqual(result["trajectory_sha256"], r["trajectory_sha256"])
                events = result["mechanism_events"]
            self.assertEqual(r["packed"], result["info"]["packed"])
            self.assertEqual(r["outcome"], result["info"]["outcome"])
            self.assertEqual(
                r["events"],
                [{key: e[key] for key in ("event", "time_s", "box")} for e in events],
            )
        self.assertEqual(expected, set())
        for lang in ("en", "zh"):
            case = load(ROOT / f"cases/C10/case.{lang}.json")
            self.assertEqual(case["version"], protocol["version"])
            self.assertEqual(case["protocols"][1]["sha256"], digest(path))
            engines = {e["id"]: e for e in case["engines"]}
            for engine in ("newton-sat-bidir", "mujoco-41"):
                self.assertEqual(engines[engine]["status"], "tested_task")
            for engine in (
                "newton-baseline",
                "newton-symbolic",
                "newton-sat-bidir-grouped",
            ):
                self.assertEqual(engines[engine]["status"], "diagnostic")

    def test_live_newton_decisions(self):
        systems = load(HERE / "gpu/summary.json")["live_systems"]
        self.assertEqual(len({s["commands"] for s in systems}), 1)
        self.assertEqual(len({tuple(s["starts"]) for s in systems}), 1)
        self.assertTrue(
            {
                "convex",
                "symbolic",
                "cohort64",
                "checked",
                "grouped",
                "sat",
                "sat_grouped",
                "sat_axis",
                "sat_bidir",
                "sat_axis_grouped",
                "sat_bidir_grouped",
            }
            <= {s["preset"] for s in systems}
        )
        for sample in systems:
            self.assertEqual(sample["ticks"], [79, 80])
            self.assertEqual(len(set(sample["stages"])), 8)
            m = sample["metrics"]
            self.assertEqual((m["integrations"], m["observation_forwards"]), (640, 8))
            self.assertEqual(
                m["skipped"],
                sum(m[k + "_stops"] for k in ("alpha", "improvement", "gradient")),
            )
            self.assertLessEqual(m["skipped"] + m["decrement_stops"], 648)
            self.assertGreaterEqual(
                m["iterations"], m["skipped"] + m["decrement_stops"]
            )
            self.assertTrue(1 <= m["max_iterations"] <= 40)
            self.assertTrue(16 <= m["checked"] <= 48)
            self.assertGreater(m["constraint_rows"], m["sliding_blocks"])
            self.assertTrue(0 <= m["max_backward_error"] < 1e-5)
            for k, v in m.items():
                if k.endswith("_scaled_error"):
                    self.assertTrue(0 <= v <= 256 * 2**-23)

    def test_fixed_contact_ablation(self):
        data = load(HERE / "gpu/summary.json")
        self.assertEqual(
            [(p["group"], p["candidate"]) for p in data["solver_pairs"]],
            [
                ("isolate1", "convex"),
                ("isolate2", "checked"),
                ("isolate3", "sat_bidir"),
            ],
        )
        self.assertEqual(len(data["ablation"]), 12)
        for pair in data["solver_pairs"]:
            runs = [r for r in data["ablation"] if r["group"] == pair["group"]]
            name = pair["candidate"]
            control = name + "_stock"
            self.assertEqual(
                [r["preset"] for r in runs],
                [control, name, name, control],
            )
            self.assertEqual(pair["baseline"], control)
            self.assertEqual(pair["keys"], [r["period_key"] for r in runs])
            self.assertEqual(len(pair["changed_settings"]), 10)
            self.assertIn("schur", pair["changed_settings"])
            self.assertIn("final_direction", pair["changed_settings"])
            for r in runs:
                self.assertEqual(
                    (r["worlds"], r["modes"], r["control_steps"]), (1, ["paced"], 3977)
                )
                self.assertTrue(r["carton_history"])
                self.assertEqual(r["support_steps"], 98)
                self.assertEqual(
                    r["settings"].get("mesh_depth", False),
                    name in ("checked", "sat_bidir"),
                )
                for option in ("submicron", "full_sat", "axis_retry", "bidirectional"):
                    self.assertIs(r["settings"].get(option, False), name == "sat_bidir")
                for k in (
                    "scene_sha256",
                    "action_sha256",
                    "initial_sha256",
                    "versions",
                ):
                    self.assertEqual(r[k], runs[0][k])
                self.assertTrue(
                    all(
                        r["settings"][k]
                        for k in (
                            "multi_axis",
                            "retry_epa",
                            "complete_frames",
                            "hull_frames",
                            "orient_frames",
                        )
                    )
                )
                self.assertAlmostEqual(r["wall_s"] * r["transitions_per_second"], 3977)
            eligible = all(
                r["passed_worlds"] == r["valid_worlds"] == 1
                and r["shared_gpu"] is False
                and r["zero_normal_rows"] == 0
                for r in runs
            )
            self.assertEqual(eligible, not pair["rejected_by"])
            if eligible:
                a, b = (
                    median(
                        r["transitions_per_second"] for r in runs if r["preset"] == k
                    )
                    for k in (control, name)
                )
                self.assertAlmostEqual(pair["speedup"], b / a)
            else:
                self.assertIsNone(pair["speedup"])

    def test_pre_reset_incidents(self):
        groups = load(HERE / "gpu/summary.json")["probes"]
        self.assertTrue({"insert", "withdraw"} <= {x["audit"]["stage"] for x in groups})
        for x in groups:
            r, a = x["report"], x["audit"]
            self.assertEqual(len(a["repeats"]), r["repeats"])
            for k in ("stage", "worlds", "steps", "preset"):
                self.assertEqual(a[k], r[k])
            for i, repeat in enumerate(a["repeats"]):
                self.assertEqual(len(repeat["first_end_steps"]), a["worlds"])
                self.assertEqual(
                    [v["file"] for v in repeat["records"]],
                    [v["file"] for v in r["records"][i]],
                )
                for entry in repeat["records"]:
                    self.assertEqual(len(entry["support_min_N"]), 10)
                    self.assertTrue(all(0 <= k < 80 for k in entry["support_min_tick"]))
                    self.assertTrue(
                        all(0 <= k <= 80 for k in entry["below_or_at_threshold"])
                    )
                    self.assertEqual(
                        entry["first_invalid"], entry["host_first_invalid"]
                    )
                if i == 0:
                    self.assertTrue(
                        any("control" in e["reasons"] for e in repeat["records"])
                    )

    def test_withdrawal_latches(self):
        data = load(HERE / "gpu/summary.json")
        for run in data["ablation"] + data["batched"]:
            captured = run["group"] in {"isolate3", "batch5"}
            self.assertIs(run.get("support_capture", False), captured)
            self.assertEqual("support_checks" in run, captured)
            if captured:
                self.assertEqual(run["support_steps"], 98)
            if not run.get("support_steps", 0):
                self.assertNotIn("withdrawal", run)
                continue
            r = run["withdrawal"]
            self.assertEqual(run["support_steps"], 98)
            self.assertEqual(r["start_step"], 3880)
            self.assertAlmostEqual(r["threshold_N"], 3.70818)
            self.assertTrue(0 <= r["prior_eligible"] <= 980 * run["worlds"])
            self.assertEqual(
                r["worlds_with_loss"], len({x["world"] for x in r["losses"]})
            )
            self.assertEqual(
                {e["world"] for e in run["endpoint_checks"]},
                {
                    i
                    for i, v in enumerate(run["passed"])
                    if not v and not run["first_end_steps"][i]
                },
            )
            for x in r["losses"]:
                self.assertIn(x["box"], range(10))
                stop = run["first_end_steps"][x["world"]] or run["control_steps"]
                self.assertTrue(r["start_step"] <= x["step"] <= stop)
                self.assertTrue(0 <= x["first_tick"] <= x["min_tick"] < 80)
                self.assertTrue(1 <= x["longest"] <= x["count"] <= 80)
                self.assertTrue(0 <= x["min_N"] <= r["threshold_N"])
                self.assertLessEqual(x["min_N"], x["mean_N"] + 1e-12)
                if x["step"] == stop:
                    self.assertIn(x["box"], run["last_support_loss"][x["world"]])
            if not captured:
                continue
            first = {}
            for loss in r["losses"]:
                first.setdefault(loss["world"], loss)
            checks = run["support_checks"]
            self.assertEqual([x["world"] for x in checks], [*sorted(first), 0])
            for i, x in enumerate(checks):
                self.assertIs(x["control"], i == len(checks) - 1)
                if x["control"]:
                    self.assertEqual((x["step"], x["box"], x["hit"]), (3929, 1, 40))
                else:
                    loss = first[x["world"]]
                    self.assertEqual(
                        (x["step"], x["box"], x["hit"]),
                        (loss["step"], loss["box"], loss["min_tick"]),
                    )
                start = min(max(x["hit"], 1), 78) - 1
                self.assertEqual(
                    [f["tick"] for f in x["frames"]], list(range(start, start + 3))
                )
                for f in x["frames"]:
                    self.assertTrue(0 < f["uncertainty_m"] < 1e-5)
                    self.assertLessEqual(f["position_error_m"], 2e-6)
                    self.assertLessEqual(f["rotation_error"], 5e-6)
                    self.assertEqual(len(f["parts"]), 6)
                    for key in ("active", "points"):
                        self.assertEqual(f[key], sum(p[key] for p in f["parts"]))
                    self.assertTrue(0 <= f["active"] <= f["points"])
                    if not f["active"]:
                        self.assertEqual(f["force_N"], 0)
                    if not x["control"] and f["tick"] == x["hit"]:
                        self.assertAlmostEqual(f["force_N"], loss["min_N"], delta=1e-8)
                        self.assertLessEqual(f["force_N"], r["threshold_N"])
                    if f["active"]:
                        kind = "active_constraints"
                    elif f["points"]:
                        kind = "inactive_contacts"
                    elif any(
                        max(p["cpu_gap_m"], p["sat_gap_m"]) < -f["uncertainty_m"]
                        for p in f["parts"]
                    ):
                        kind = "overlap_without_contacts"
                    elif all(
                        min(p["cpu_gap_m"], p["sat_gap_m"]) > f["uncertainty_m"]
                        for p in f["parts"]
                    ):
                        kind = "separated"
                    else:
                        kind = "near_touch_or_disagreement"
                    self.assertEqual(f["evidence"], kind)

    def test_heterogeneous_resets(self):
        data = load(HERE / "gpu/summary.json")
        stages = {x["stage"] for x in load(HERE / "verified.json")["starts"]}
        self.assertTrue(data["mixed_checks"])
        for row in data["mixed_checks"]:
            self.assertEqual(row["stages"][0], None)
            self.assertEqual(set(row["stages"][1:]), stages)
            self.assertEqual(row["worlds"], len(stages) + 1)
            self.assertEqual(len(row["initial_sha256"]), row["worlds"])
            self.assertEqual(row["transitions"], row["worlds"] * row["steps"])
            self.assertEqual(row["substeps"], row["transitions"] * 80)
            self.assertTrue(row["matched_reset"] and row["matched_termination"])
            self.assertLessEqual(row["max_reward_delta"], 2e-6)
            outcomes = {}
            for event in row["events"]:
                self.assertEqual(event["stage"], row["stages"][event["world"]])
                self.assertTrue(1 <= event["step"] <= row["steps"])
                name = event["outcome"]
                outcomes[name] = outcomes.get(name, 0) + 1
                if name == "success":
                    self.assertEqual(event["packed"], 6)
            self.assertEqual(outcomes, row["reset_counts"])
            if row["passed"]:
                self.assertTrue({"success", "off_table"} <= outcomes.keys())
        self.assertEqual(
            {r["preset"] for r in data["mixed_checks"] if r["passed"]},
            {
                "resolved",
                "batch64",
                "convex",
                "cohort64",
                "checked",
                "grouped",
                "sat",
                "sat_grouped",
                "sat_axis",
                "sat_bidir",
                "sat_axis_grouped",
                "sat_bidir_grouped",
            },
        )

    def test_tensor_pair_order_and_accounting(self):
        data = load(HERE / "gpu/summary.json")
        self.assertEqual(
            data["training_reference"]["trajectory_sha256"],
            load(HERE / "paced/manifest.json")["trajectory_sha256"],
        )
        self.assertEqual(len(data["training_reference"]["xyz_sha256"]), 64)
        for row in data["training"]:
            cpu = row["against_cpu"]
            n = cpu["common_steps"]
            self.assertTrue(1 <= n <= row["control_steps"])
            length = cpu["longest_mismatch_steps"]
            self.assertTrue(0 <= length <= cpu["packed_mismatch_frames"] <= n)
            if length:
                self.assertTrue(1 <= cpu["longest_start_step"] <= n - length + 1)
            else:
                self.assertIsNone(cpu["longest_start_step"])
            if row.get("paired"):
                self.assertLessEqual(cpu["max_abs_control_error"], 1e-6)
                self.assertTrue(0 <= cpu["position_rms_mm"] <= cpu["max_position_mm"])
            if row["passed"]:
                self.assertEqual(n, row["control_steps"])
                self.assertEqual(cpu["packed_at_stop"], 6)
        paired = [r for r in data["training"] if r.get("paired")]
        self.assertGreaterEqual(len(paired), 4)
        for group in {r["group"] for r in paired}:
            runs = sorted(
                (r for r in paired if r["group"] == group), key=lambda r: r["repeat"]
            )
            self.assertEqual(len(runs) % 2, 0)
            self.assertEqual([r["repeat"] for r in runs], list(range(1, len(runs) + 1)))
            for i in range(0, len(runs), 2):
                control, candidate = runs[i : i + 2][:: -1 if i % 4 else 1]
                self.assertEqual(control["preset"], "baseline")
                self.assertNotEqual(candidate["preset"], "baseline")
                for field in (
                    "steps",
                    "scene_sha256",
                    "initial_sha256",
                    "action_sha256",
                    "versions",
                    "gpu",
                ):
                    self.assertEqual(control[field], candidate[field])
                comparison = candidate["pair"]
                self.assertEqual(
                    comparison["common_steps"],
                    min(r["against_cpu"]["common_steps"] for r in (control, candidate)),
                )
                self.assertEqual(comparison["baseline_key"], control["period_key"])
                eligible = all(
                    r["passed"] and r["valid"] and r["shared_gpu"] is False
                    for r in (control, candidate)
                )
                self.assertEqual(comparison["valid_comparison"], eligible)
                self.assertGreaterEqual(
                    comparison["max_position_mm"], comparison["position_rms_mm"]
                )
                if eligible:
                    self.assertAlmostEqual(
                        comparison["speedup"], control["wall_s"] / candidate["wall_s"]
                    )
                else:
                    self.assertIsNone(comparison["speedup"])

    def test_narrowphase_batch_comparison(self):
        data = load(HERE / "gpu/summary.json")
        cases = {(n, stage) for n in (16, 64, 128) for stage in ("pick2", "insert")}
        for group, targets in (
            ("scale4", {"resolved", "batch64"}),
            ("scale5", {"convex", "convex64", "cohort64"}),
            ("scale6", {"checked", "checked64", "grouped"}),
            ("scale7", {"sat_bidir", "sat_bidir64", "sat_bidir_grouped"}),
        ):
            runs = [v for v in data["scale"] if v["group"] == group]
            self.assertEqual({(r["worlds"], r["stage"]) for r in runs}, cases)
            self.assertEqual({r["steps"] for r in runs}, {60})
            for size, stage in cases:
                items = [r for r in runs if (r["worlds"], r["stage"]) == (size, stage)]
                self.assertEqual(len(items), 2 * len(targets))
                self.assertEqual({r["level"] for r in items}, {"tensor"})
                self.assertEqual(len({r["action_sha256"] for r in items}), 1)
                self.assertEqual(
                    {(r["repeat"], r["settings"]) for r in items},
                    {(repeat, preset) for repeat in range(2) for preset in targets},
                )
            self.assertTrue(targets <= {r["preset"] for r in data["kernels"]})
        targets = {
            "convex",
            "cohort64",
            "checked",
            "grouped",
            "sat_axis",
            "sat_bidir",
            "sat_axis_grouped",
            "sat_bidir_grouped",
        }
        self.assertTrue(targets <= {r["preset"] for r in data["mixed_checks"]})
        handoffs = [
            g
            for h in data["handoff_checks"]
            for g in h["groups"]
            if g["preset"] in targets
        ]
        self.assertEqual({g["preset"] for g in handoffs}, targets)
        for key in ("action_sha256", "initial_sha256", "steps", "worlds", "repeats"):
            self.assertEqual(len({g[key] for g in handoffs}), 1)

    def test_interleaved_batches(self):
        data = load(HERE / "gpu/summary.json")
        rows = data["batched"]
        for name, names, history in (
            ("batch1", ["resolved", "batch64"], False),
            ("batch2", ["baseline", "hulls", "hulls64"], True),
            ("batch3", ["convex", "convex64", "cohort64"], True),
            ("batch4", ["checked", "checked64", "grouped"], True),
            ("batch5", ["sat_bidir", "sat_bidir64", "sat_bidir_grouped"], True),
        ):
            subset = [x for x in rows if x["group"] == name]
            self.assertEqual([x["preset"] for x in subset], names + names[::-1])
            self.assertEqual(
                [x["repeat"] for x in subset], list(range(1, 2 * len(names) + 1))
            )
            self.assertTrue(
                all(x.get("carton_history", False) == history for x in subset)
            )
        self.assertEqual(len({x["action_sha256"] for x in rows}), 1)
        for x in rows:
            self.assertEqual(x["modes"], ["paced", "success"])
            self.assertEqual(x["first_difference"], 990)
            self.assertEqual(x["initial_sha256"], data["profile"]["initial_sha256"])
            self.assertEqual(x["worlds"], 64)
            self.assertEqual(x["transitions"], 64 * 3977)
            self.assertEqual(x["substeps_per_world"], 3977 * 80)
            elapsed = 0.0
            start = 0
            for stage in ("draw", "transfer", "open", "pack", "insert", "withdraw"):
                window = x["phases"][stage]
                self.assertEqual(window["begin"], start)
                self.assertGreater(window["end_exclusive"], start)
                elapsed += (window["end_exclusive"] - start) * 0.04 / window["rtf"]
                start = window["end_exclusive"]
            self.assertEqual(start, 3977)
            self.assertAlmostEqual(elapsed, x["wall_s"])
            self.assertEqual(x["valid_worlds"], sum(x["valid"]))
            self.assertEqual(x["passed_worlds"], sum(x["passed"]))
            if x.get("carton_history"):
                baseline = x["preset"] == "baseline"
                cfg = x["settings"]
                mapping = x["mapping"]
                self.assertEqual(
                    cfg["ccd_threads"],
                    2
                    if x["preset"] in ("convex", "hulls", "checked", "sat_bidir")
                    else 64,
                )
                self.assertEqual(
                    cfg.get("scheduled", False),
                    x["preset"] in ("cohort64", "grouped", "sat_bidir_grouped"),
                )
                self.assertEqual(
                    cfg.get("grouped_pairs", False),
                    x["preset"] in ("cohort64", "grouped", "sat_bidir_grouped"),
                )
                self.assertEqual(
                    cfg.get("multi_axis", False),
                    x["group"] in ("batch3", "batch4", "batch5"),
                )
                for key in ("full_sat", "axis_retry", "submicron"):
                    self.assertIs(cfg.get(key, False), x["group"] == "batch5")
                self.assertEqual(
                    cfg.get("mesh_depth", False), x["group"] in ("batch4", "batch5")
                )
                self.assertEqual(
                    x.get("support_steps", 0),
                    98 if x["group"] in ("batch4", "batch5") else 0,
                )
                if x["group"] in ("batch3", "batch4", "batch5"):
                    self.assertTrue(cfg["orient_frames"] and cfg["hull_frames"])
                    for k in ("recovered_by_world", "replaced_by_world"):
                        self.assertEqual(len(x[k]), 64)
                        self.assertGreaterEqual(min(x[k]), 0)
                self.assertEqual(cfg["complete_frames"], not baseline)
                self.assertTrue(mapping["coefficient_cast_exact"])
                self.assertEqual(mapping["integrated_geoms"], 1251 if baseline else 183)
                self.assertEqual(mapping["gpu_iterations"], 40)
                self.assertEqual(mapping["nonlinear_joints"], 44)
                self.assertEqual(mapping["npair"], 78)
                self.assertEqual(len(mapping["verified_model_arrays"]), 28)
                self.assertEqual(
                    sum(x["loaded_zero_by_world"]), x["loaded_zero_normal_rows"]
                )
                self.assertLessEqual(
                    x["loaded_zero_normal_rows"], x["zero_normal_rows"]
                )
                self.assertLessEqual(x["zero_normal_rows"], x["contact_rows"])
                self.assertGreater(x["solver_iterations"], 0)
                if not baseline:
                    self.assertEqual(len(x["sat_completions_by_world"]), x["worlds"])
            self.assertEqual(
                x["matched_frames"], sum(t or 3977 for t in x["first_end_steps"])
            )
            self.assertAlmostEqual(
                x["transitions_per_second"] * x["wall_s"], x["transitions"]
            )
            counts = [end or 3977 for end in x["first_end_steps"]]
            for signal, unit in (("force", "N"), ("torque", "Nm")):
                grouped = x[f"wrist_{signal}_rms_by_world_{unit}"]
                self.assertEqual(len(grouped), len(counts))
                squared = sum(e * e * k for k, e in zip(counts, grouped, strict=True))
                self.assertAlmostEqual(
                    (squared / sum(counts)) ** 0.5, x[f"wrist_{signal}_rms_{unit}"]
                )
                self.assertLessEqual(max(grouped), x[f"wrist_{signal}_max_{unit}"])
            for w in range(x["worlds"]):
                if x["passed"][w]:
                    self.assertTrue(x["valid"][w])
                    self.assertEqual(x["first_end_steps"][w], 3977)
                    self.assertEqual(x["final_packed"][w], 6)
                self.assertLessEqual(x["rms_by_world_mm"][w], x["peak_by_world_mm"][w])
                self.assertLessEqual(x["peak_by_world_mm"][w], x["max_position_mm"])
                self.assertLessEqual(x["peak_step_by_world"][w], counts[w])
                self.assertLessEqual(
                    x["longest_mismatch_steps_by_world"][w],
                    x["packed_mismatch_by_world"][w],
                )
                self.assertLessEqual(x["packed_mismatch_by_world"][w], counts[w])
                if x.get("carton_history"):
                    self.assertLessEqual(x["delivery_mismatch_by_world"][w], counts[w])
                    if x["missing_delivery"][w]:
                        self.assertGreater(x["delivery_mismatch_by_world"][w], 0)
                    for interruption in x["interrupted_transit"][w]:
                        self.assertIn(interruption["box"], range(10))
                        self.assertIn(
                            interruption["first_step"], range(2, counts[w] + 1)
                        )

    def test_qualified_parallel_timing(self):
        data = load(HERE / "gpu/summary.json")
        rows = data["batched"]
        self.assertEqual(
            Counter(p["group"] for p in data["batch_pairs"]),
            {"batch1": 1, "batch2": 3, "batch3": 3, "batch4": 3, "batch5": 3},
        )
        for pair in data["batch_pairs"]:
            names = (pair["baseline"], pair["candidate"])
            attempts = [
                r for r in rows if r["group"] == pair["group"] and r["preset"] in names
            ]
            self.assertEqual([a["period_key"] for a in attempts], pair["keys"])
            self.assertEqual(
                [a["preset"] for a in attempts], [*names, *reversed(names)]
            )
            a, b = (
                median(
                    r["transitions"] / r["wall_s"]
                    for r in attempts
                    if r["preset"] == name
                )
                for name in names
            )
            self.assertAlmostEqual(pair["baseline_per_s"], a)
            self.assertAlmostEqual(pair["candidate_per_s"], b)
            eligible = set(pair["changed_settings"]) <= {
                "scheduled",
                "grouped_pairs",
                "ccd_threads",
            } and all(
                r.get("zero_normal_rows") == 0
                and r["shared_gpu"] is False
                and r["passed_worlds"] == r["valid_worlds"] == r["worlds"]
                for r in attempts
            )
            self.assertEqual(eligible, not pair["rejected_by"])
            if eligible:
                self.assertAlmostEqual(pair["speedup"], b / a)
            else:
                self.assertIsNone(pair["speedup"])

    def test_support_loss_and_force_peaks(self):
        data = load(HERE / "gpu/summary.json")
        for x in data["batched"] + data["ablation"]:
            if not x.get("settings", {}).get("multi_axis"):
                continue
            self.assertEqual(len(x["last_carton_flags"]), x["worlds"])
            for w, flags in enumerate(x["last_carton_flags"]):
                self.assertEqual(len(flags), 10)
                for box in x["last_support_loss"][w]:
                    self.assertFalse(flags[box] & 8)
                    self.assertIn(box, x["last_unseated"][w])
            self.assertEqual([f["mode"] for f in x["force_windows"]], x["modes"])
            for idx, f in enumerate(x["force_windows"]):
                self.assertEqual(f["world"] % len(x["modes"]), idx)
                self.assertTrue(f["first_step"] <= f["step"] <= f["last_step"])
                self.assertLessEqual(f["last_step"] - f["first_step"] + 1, 75)
                self.assertTrue(
                    0 <= f["above_5N"] <= f["matched_worlds"] <= x["worlds"]
                )
                self.assertAlmostEqual(abs(f["cpu_N"] - f["gpu_N"]), f["peak_N"])
                self.assertEqual(f["consecutive_samples"] > 0, f["peak_N"] > 5)
            self.assertAlmostEqual(
                max(f["peak_N"] for f in x["force_windows"]), x["wrist_force_max_N"]
            )
        runs = {x["repeat"]: x for x in data["batched"] if x["group"] == "batch3"}
        self.assertEqual(runs[4]["last_support_loss"][22], [1])
        self.assertEqual(runs[4]["last_carton_flags"][22][1], 7)
        self.assertFalse(runs[4]["passed"][22])
        self.assertTrue(runs[5]["shared_gpu"])
        for p in data["batch_pairs"]:
            if p["group"] == "batch3":
                self.assertIsNone(p["speedup"])

    def test_failure_replays(self):
        data = load(HERE / "gpu/summary.json")
        archive = HERE / "ccd/exploration"
        self.assertEqual(
            {e["preset"] for e in data["exploration_checks"]},
            {
                "cohort64",
                "grouped",
                "sat_grouped",
                "sat_axis_grouped",
                "sat_bidir_grouped",
            },
        )
        for exploration in data["exploration_checks"]:
            target = digest(archive / "cases.npz")
            self.assertEqual(load(archive / "cases.json")["samples_sha256"], target)
            self.assertEqual(exploration["samples_sha256"], target)
            self.assertEqual(
                {p["source"]["seed"] for p in exploration["cases"]}, {204, 205}
            )
            for p in exploration["cases"]:
                self.assertTrue(p["result"]["aligned"])
                self.assertTrue(max(p["rejected_dot"]) < -0.99)
                self.assertLess(max(p["cpu_gap_m"], p["sat_gap_m"]), -1e-6)
                self.assertEqual(len(p["controls"]), 10)
                self.assertTrue(all(c["passed"] for c in p["controls"]))
        source = [x for x in data["batched"] if x["group"] == "batch2"]
        self.assertEqual(sum(len(x["grip_losses"]) for x in source), 97)
        self.assertEqual(
            [g["preset"] for g in data["grip_replays"]],
            [
                "hulls64",
                "cohort64",
                "checked",
                "grouped",
                "sat",
                "sat_grouped",
                "sat_axis",
                "sat_axis_grouped",
                "sat_bidir",
                "sat_bidir_grouped",
                "sat_bidir64",
            ],
        )
        for g in data["grip_replays"]:
            if g["preset"] == "sat_bidir64":
                last = [x for x in data["batched"] if x["group"] == "batch5"]
                self.assertEqual(g["sources"], [x["period_key"] for x in last])
                (case,) = g["cases"]
                self.assertEqual(
                    (case["source"], case["carton"], case["world"]),
                    (last[1]["period_key"], 0, 34),
                )
                self.assertAlmostEqual(case["time_s"], 49.9215)
                left, right = case["pairs"]
                self.assertEqual(left["kind"], "missing")
                self.assertFalse(left["aligned"])
                self.assertFalse(left["native"])
                self.assertFalse(left["result"])
                self.assertEqual(len(left["controls"]), 10)
                self.assertTrue(all(x["passed"] for x in left["controls"]))
                self.assertTrue(right["aligned"])
                continue
            self.assertEqual(g["sources"], [x["period_key"] for x in source])
            self.assertEqual(len(g["cases"]), 97)
            cases = [
                p
                for r in g["cases"]
                for p in r["pairs"]
                if p["kind"] in {"zero", "missing", "reversed"}
            ]
            self.assertEqual(
                Counter(p["kind"] for p in cases),
                {"zero": 14, "missing": 14, "reversed": 69},
            )
            if g["preset"] != "hulls64":
                for p in cases:
                    self.assertTrue(p["aligned"])
                    self.assertLess(p["midplane_error_m"], 2e-6)
                    self.assertLess(p["surface_error_m"], 2e-6)
                    self.assertEqual(len(p["controls"]), 10)
                    self.assertTrue(all(c["passed"] for c in p["controls"]))
            else:
                self.assertEqual(sum(p["aligned"] for p in cases), 26)

    def test_learning_trace(self):
        data = load(HERE / "gpu/summary.json")
        learning = data["learning"]
        # Repeating a seed does not erase an earlier rejected rollout.
        rejected = data["rejected_learning"]
        attempts = learning + rejected
        self.assertEqual(len(attempts), len({r["group"] for r in attempts}))
        self.assertEqual(
            {r["group"]: (r["preset"], r["seed"]) for r in attempts},
            {
                "learn1": ("convex64", 204),
                "learn3": ("cohort64", 204),
                "learn4": ("cohort64", 205),
                "learn5": ("grouped", 204),
                "learn6": ("grouped", 205),
                "learn7": ("grouped", 204),
                "learn8": ("precise_grouped", 204),
                "learn9": ("precise_grouped", 205),
                "learn10": ("sat_grouped", 204),
                "learn11": ("sat_grouped", 205),
                **{f"learn{i + 12}": ("sat_axis_grouped", 204 + i) for i in range(3)},
                **{f"learn{i + 15}": ("sat_bidir_grouped", 204 + i) for i in range(3)},
            },
        )
        completed = {r["group"] for r in learning}
        self.assertTrue({"learn3", "learn4", "learn6"} <= completed)
        self.assertEqual(len({r["actor_sha256"] for r in learning}), len(learning))
        self.assertEqual(sum(r["transitions"] for r in learning), 12800 * len(learning))
        faults = {r["group"]: r for r in rejected}
        self.assertEqual(
            faults["learn5"]["failure"],
            {"update": 19, "step": 292, "world": 6, "flags": 0x802000, "count": 2},
        )
        self.assertEqual(faults["learn1"]["failure"]["update"], 2)
        for r in rejected:
            f = r["failure"]
            self.assertTrue(1 <= f["update"] <= r["updates"])
            if r["group"] in {"learn1", "learn5"}:
                self.assertEqual(r["schema"], "C10/RejectedLog-1")
                self.assertFalse(r["records"])
                line = ("FloatingPointError: " + r["error"] + "\n").encode()
                self.assertEqual(r["line_sha256"], sha256(line).hexdigest())
            else:
                self.assertEqual(r["schema"], "C10/RejectedRollout-1")
                self.assertTrue(r["records"])
                self.assertEqual(f["count"], len(r["records"]))
                for k in ("step", "world", "flags"):
                    self.assertEqual(f[k], r["records"][0][k])
                for obs in r["records"]:
                    self.assertEqual(obs["step"] // r["horizon"], f["update"] - 1)
                    self.assertTrue(0 <= obs["world"] < r["worlds"])
                    self.assertNotEqual(obs["flags"], 0)
        protocol = load(ROOT / "evidence/stone/protocol-4.1.json")
        checks = protocol["policy"]["cuda_diagnostics"]
        for k, rows in (("runs", learning), ("rejected", rejected)):
            self.assertEqual(len(checks[k]), len(rows))
            for entry, row in zip(checks[k], rows, strict=True):
                self.assertEqual(entry, {field: row[field] for field in entry})
        for r in learning:
            self.assertEqual(
                r["transitions"], r["worlds"] * r["horizon"] * r["updates"]
            )
            self.assertEqual(r["transitions"], 12800)
            self.assertEqual(len(r["actor_step_l2"]), 25)
            self.assertGreater(min(r["actor_step_l2"]), 0)
            self.assertGreater(r["critic_step_l2"], 0)
            self.assertEqual(len(r["initial_sha256"]), r["worlds"])
            self.assertEqual(
                set(r["stages"]), {"reset", "unfold", "pick1", "before_drop"}
            )

    def test_grouped_contacts(self):
        data = load(HERE / "gpu/summary.json")
        for name in (
            "cohort64",
            "grouped",
            "sat_grouped",
            "sat_axis_grouped",
            "sat_bidir_grouped",
        ):
            (report,) = [r for r in data["kernels"] if r["preset"] == name]
            self.assertTrue(
                {"ScheduledSolve", "OneWorker"} <= report["directions"].keys()
            )
            pairs = report["pair_grouping"]
            self.assertEqual(len(pairs), 6)
            self.assertEqual(
                {(p["worlds"], p["stage"]) for p in pairs},
                {(n, k) for n in (33, 64) for k in ("pick2", "insert", "mixed")},
            )
            for p in pairs:
                self.assertEqual(p["tile"], 32)
                for field in ("pairs", "contacts"):
                    self.assertEqual(
                        p[field + "_sha256"], p["native_" + field + "_sha256"]
                    )
                self.assertGreater(p["contacts"], p["worlds"])
                self.assertGreater(p["candidates"], p["worlds"])
            for stage in report["scenes"].values():
                for step in stage:
                    for e, q in zip(
                        step["structural_edges"], step["upper_blocks"], strict=True
                    ):
                        self.assertTrue(0 <= e <= q <= 253)

    def test_kernel_and_reset_evidence(self):
        data = load(HERE / "gpu/summary.json")
        for name in (
            "convex",
            "checked",
            "checked64",
            "sat",
            "sat64",
            "sat_axis",
            "sat_bidir",
            "sat_axis64",
            "sat_bidir64",
        ):
            (report,) = [r for r in data["kernels"] if r["preset"] == name]
            self.assertEqual(report["worlds"], 2)
            self.assertEqual(len(report["directions"]), 9)
            for result in report["directions"].values():
                self.assertEqual(len(result["relative_residual"]), 9)
                self.assertEqual(len(result["groups"]), 10)
                self.assertLess(max(result["relative_residual"]), 1e-4)
            self.assertEqual(
                set(report["scenes"]), {"draw", "unfold", "pick1", "insert", "withdraw"}
            )
            for sequence in report["scenes"].values():
                self.assertEqual(len(sequence), 6)
                for item in sequence:
                    self.assertTrue(item["plan_verified"] and item["inertia_exact"])
                    self.assertGreater(item["contacts_exact"], 0)
                    self.assertLess(item["inertia_relative_residual"], 1e-4)
                    self.assertLess(item["inertia_relative_delta"], 1e-4)
            stable, default = report["reset_check"]
            self.assertEqual(stable["preset"], "stable")
            self.assertEqual(stable["action_sha256"], default["action_sha256"])
            self.assertTrue(stable["exact"])
            self.assertEqual(len(set(stable["state_sha256"])), 1)
            self.assertEqual(default["exact"], len(set(default["state_sha256"])) == 1)

    def test_contact_reconstruction(self):
        data = load(HERE / "gpu/summary.json")
        for label, subdir, total in (
            ("contact_checks", "", 13),
            ("grazing_checks", "grazing", 2),
            ("hull_checks", "hulls", 2),
        ):
            result = data[label]
            folder = HERE / "ccd" / subdir
            meta = load(folder / "cases.json")
            self.assertEqual(result["samples_sha256"], digest(folder / "cases.npz"))
            self.assertEqual(meta["sha256"], result["samples_sha256"])
            self.assertEqual(len(result["cases"]), total)
            for sample, case in zip(result["cases"], meta["cases"], strict=True):
                self.assertEqual(sample["key"], case["key"])
                self.assertEqual(len(sample["controls"]), 10)
                self.assertEqual(
                    len(sample["additional_pairs"]), int(case["reason"] == "loss")
                )
                self.assertGreater(len(sample["recovered_pair"]), 0)
                for c in sample["controls"]:
                    self.assertEqual(c["target_um"] < 0, bool(c["robust"]))
                    self.assertGreater(c["target_um"] * c["sat_gap_m"], 0)
                    self.assertGreater(c["target_um"] * c["cpu_gap_m"], 0)
                if subdir:
                    self.assertLess(abs(sample["sat_gap_m"]), 1e-6)
                    self.assertEqual(
                        sample["native_pair"][0][:4], sample["recovered_pair"][0][:4]
                    )
                else:
                    self.assertLess(sample["cpu_gap_m"], 0)
                    self.assertLess(sample["sat_gap_m"], 0)

    def test_synchronized_video(self):
        doc = load(ROOT / "evidence/stone/protocol-4.1.json")
        movie = doc["clock"]["comparison"]
        self.assertEqual(movie["fps"], 25)
        self.assertEqual(movie["tracks"], ["mujoco-41", "newton-sat-bidir"])
        self.assertEqual(
            movie["validation_group"], doc["benchmark"]["validation_group"]
        )
        self.assertEqual(movie["sha256"], digest(ROOT / movie["source"]))
        table = ROOT / movie["frame_map"]
        self.assertEqual(movie["frame_map_sha256"], digest(table))
        with table.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), movie["frames"])
        self.assertAlmostEqual(len(rows) / 25, movie["duration_s"])
        keyframes = movie["keyframes"]
        self.assertEqual(
            [s["mode"] for s in keyframes], ["paced"] * 6 + ["tip", "bridge", "drop"]
        )
        runs = load(ROOT / doc["benchmark"]["all_trials"])["validation"][
            movie["validation_group"]
        ]
        first = 0
        for shot in keyframes:
            key = shot["mode"]
            start, stop, rate = (
                shot[k] for k in ("first_step", "last_step", "playback")
            )
            self.assertTrue(0 <= start < stop <= runs[key]["control_steps"])
            self.assertEqual(first, shot["start_frame"])
            self.assertIn(rate, (0.5, 1, 2, 3))
            for j in [*range(start, stop, max(int(rate), 1)), stop]:
                for _ in range(max(int(1 / rate), 1)):
                    r = rows[first]
                    self.assertEqual(
                        (int(r["frame"]), r["mode"], int(r["control_step"])),
                        (first, key, j),
                    )
                    self.assertAlmostEqual(float(r["sim_s"]), j / 25)
                    self.assertTrue(
                        0
                        <= float(r["max_position_mm"])
                        <= runs[key]["against_cpu"]["max_position_mm"] + 1e-5
                    )
                    first += 1
            self.assertEqual(shot["end_frame_inclusive"], first - 1)
        self.assertEqual(first, len(rows))

    def test_clock_is_separate_from_throughput(self):
        data = load(HERE / "gpu/summary.json")
        protocol = load(ROOT / "evidence/stone/protocol-4.1.json")
        rows = data["realtime"]
        clocks = protocol["benchmark"]["deadlines"]
        self.assertEqual(clocks["period_ns"], 40_000_000)
        self.assertEqual(clocks["group"], "clock2")
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(clocks["runs"]), 4)
        self.assertTrue(all("deadlines" not in r for r in data["training"]))
        self.assertFalse(
            {r["period_key"] for r in rows}
            & {r["period_key"] for r in data["training"]}
        )
        for i, r in enumerate(rows, 1):
            self.assertFalse(r["paired"])
            self.assertEqual(
                (r["group"], r["repeat"], r["preset"]),
                ("clock1", i, "checked") if i < 3 else ("clock2", i - 2, "sat_bidir"),
            )
            self.assertEqual(
                r["action_sha256"],
                load(HERE / "paced/manifest.json")["commands_sha256"],
            )
            v = r["deadlines"]
            self.assertEqual(v, clocks["runs"][i - 1]["deadlines"])
            self.assertEqual(v["period_ns"], clocks["period_ns"])
            self.assertEqual(v["steps"], 3977)
            self.assertTrue(0 <= v["on_time"] <= v["active_within_40ms"] <= v["steps"])
            self.assertTrue(0 <= v["final_late_ms"] <= v["max_late_ms"])
            self.assertAlmostEqual(100 * v["on_time"] / v["steps"], v["on_time_pct"])
            self.assertAlmostEqual(
                max(0, 1000 * r["wall_s"] - 40 * v["steps"]),
                v["final_late_ms"],
                places=4,
            )
            phases = v["phases"]
            self.assertEqual(
                {k: p["steps"] for k, p in phases.items()},
                {
                    "draw": 220,
                    "transfer": 230,
                    "open": 540,
                    "pack": 2203,
                    "insert": 686,
                    "withdraw": 98,
                },
            )
            self.assertEqual(v["on_time"], sum(p["on_time"] for p in phases.values()))
            self.assertEqual(
                v["max_late_ms"], max(p["max_late_ms"] for p in phases.values())
            )
            self.assertGreaterEqual(
                v["longest_late_streak"],
                max(p["longest_late_streak"] for p in phases.values()),
            )

    def test_mesh_perturbations(self):
        data = load(HERE / "gpu/summary.json")
        protocol = load(ROOT / "evidence/stone/protocol-4.1.json")
        rows = data["mesh_sweeps"]
        self.assertEqual(protocol["benchmark"]["mesh_sweeps"], rows)
        self.assertEqual([r["device"] for r in rows], ["cpu", "cuda:0"])
        self.assertEqual(len({r["key"] for r in rows}), 2)
        for row in rows:
            self.assertEqual(row["schema"], "C10/MeshSweep-2")
            self.assertEqual(len(row["baseline_sha256"]), 64)
            self.assertEqual(row["input_sha256"], digest(HERE / "ccd/depth/cases.npz"))
            self.assertEqual((row["seed"], row["repeats"]), (686, 32))
            v = row["result"]
            screen = v["screen"]
            self.assertEqual(screen["selected"] + screen["missed"], v["contradictions"])
            self.assertEqual(screen["rejected"], 0)
            self.assertEqual(len(set(screen["missed_indices"])), screen["missed"])
            self.assertEqual(screen["missed"], 13 if row["device"] == "cuda:0" else 0)
            for i, orig, gap, got in zip(
                screen["missed_indices"],
                screen["native_gap_m"],
                screen["input_gap_m"],
                screen["corrected_gap_m"],
                strict=True,
            ):
                self.assertTrue(0 <= i < v["queries"])
                self.assertTrue(orig < -0.0068 and -1.6e-6 < gap < -1e-6)
                self.assertTrue(got < 0 and abs(got - gap) <= 1e-6)
            self.assertEqual(v["queries"], 196608)
            self.assertTrue(
                0 < v["submicron"] <= v["contradictions"] <= v["deep"] < v["queries"]
            )
            self.assertEqual(v["deep"] - v["contradictions"], v["untouched_deep"])
            self.assertLessEqual(v["max_untouched_error_m"], 4e-6)
            self.assertLessEqual(v["max_sat_delta_m"], 5e-9)
            self.assertEqual(
                v["checked"]["rejected"] - v["precise"]["rejected"],
                v["resolved_rejections"] - v["new_rejections"],
            )
            for name in ("checked", "precise"):
                ref = v[name]
                self.assertEqual(ref["rejected"] + ref["replaced"], v["contradictions"])
                self.assertGreater(ref["min_dot"], 0.99)
                self.assertLessEqual(
                    max(ref["max_depth_error_m"], ref["max_witness_error_m"]), 1e-6
                )
                self.assertLessEqual(ref["replaced_submicron"], v["submicron"])
            self.assertEqual(v["checked"]["replaced_submicron"], 0)
            self.assertEqual(v["new_rejections"], 0)
            self.assertGreater(v["resolved_rejections"], 0)

    def test_rejected_pose_recovery(self):
        data = load(HERE / "gpu/summary.json")
        fault = next(r for r in data["rejected_learning"] if r["group"] == "learn7")
        (local,) = fault["local_checks"]
        self.assertFalse(local["local_integrity"])
        self.assertIsNone(local["host_first_invalid"])
        self.assertEqual(local["first_invalid"], 46)
        expected = {
            ("learn7", "sat"),
            ("learn7", "sat_grouped"),
            *(
                (group, preset)
                for group in ("learn7", "learn10")
                for preset in (
                    "sat_axis",
                    "sat_axis_grouped",
                    "sat_bidir",
                    "sat_bidir_grouped",
                )
            ),
        }
        self.assertCountEqual(
            (
                (r["source"]["group"], r["source"].get("index", 0), r["preset"])
                for r in data["fault_replays"]
            ),
            [(group, 0, cfg) for group, cfg in expected]
            + [
                ("learn14", i, cfg)
                for i in (0, 1)
                for cfg in ("sat_bidir", "sat_bidir_grouped")
            ],
        )
        for r in data["fault_replays"]:
            src = r["source"]
            run = next(
                x for x in data["rejected_learning"] if x["group"] == src["group"]
            )
            self.assertEqual(
                src["sha256"], run["records"][src.get("index", 0)]["sha256"]
            )
            self.assertEqual(src["rollout_flags"], run["failure"]["flags"])
            stamp = (src["tick"], src["step"], src["world"])
            start = r["measurements"][0]
            self.assertLess(abs(start["sat_gap_m"] - start["cpu_gap_m"]), 2e-6)
            if src["group"] == "learn14":
                ix = src["index"]
                self.assertEqual((src["kind"], r["reproduced_flag"]), ("shallow", 8192))
                self.assertEqual(stamp, [(41, 349, 11), (43, 351, 31)][ix])
                self.assertEqual(src["pair"], [[338, 560], [338, 574]][ix])
                self.assertEqual(start["preclip"]["epa"][0], src["depth_m"])
                self.assertGreater(src["depth_m"] - start["sat_gap_m"], 70e-6)
                self.assertLess(
                    abs(start["preclip"]["epa"][3] - start["sat_gap_m"]), 1e-6
                )
                self.assertEqual(start["surface_pass"], bool(ix))
                self.assertEqual(start["cpu_surface_pass"], bool(ix))
                self.assertLess(start["clip_position_error_m"], 2e-6)
                self.assertLess(start["clip_depth_error_m"], 2e-6)
                self.assertLess(
                    abs(start["surface_error_m"] - start["cpu_surface_error_m"]), 2e-6
                )
                self.assertEqual(len(start["cpu_clip"]), [4, 2][ix])
            elif src["group"] == "learn7":
                self.assertEqual((src["kind"], r["reproduced_flag"]), ("depth", 0x2000))
                self.assertEqual(stamp, (46, 103, 6))
                self.assertEqual(src["pair"], [480, 513])
                self.assertEqual(src["depth_m"], local["deepest"]["gpu_m"])
                self.assertEqual(r["names"], local["deepest"]["geoms"])
                self.assertEqual(len(r["measurements"]), 39)
                self.assertTrue(-1e-6 < start["sat_gap_m"] < 0)
                self.assertLess(abs(start["sat_gap_m"] - start["cpu_gap_m"]), 1e-9)
                self.assertEqual(start["preclip"]["epa"][0], src["depth_m"])
                self.assertEqual(r["retries"], 5)
                for m in r["measurements"]:
                    self.assertEqual(m["native"], m["result"])
            else:
                self.assertEqual(
                    (src["kind"], r["reproduced_flag"]), ("orientation", 8)
                )
                self.assertEqual(stamp, (70, 388, 14))
                self.assertEqual(src["pair"], [211, 466])
                self.assertEqual(src["pairs_checked"], 487)
                self.assertEqual(r["names"], ["box0", "box5_base_minus"])
                self.assertEqual(len(r["measurements"]), 11)
                self.assertEqual(start["rejected"][0][3], src["depth_m"])
                self.assertEqual(start["rejected"][0][4:], src["rejected_frame"])
                self.assertLess(start["rejected_dot"], -0.99)
                self.assertGreater(start["min_dot"], 0.99)
                self.assertEqual(len(start["result"]), 2)
                self.assertTrue(-2e-6 < start["sat_gap_m"] < -1e-6)
            for item in r["measurements"]:
                gap = item["sat_gap_m"]
                self.assertEqual(bool(item["result"]), gap < 0)
                if item["result"]:
                    self.assertLess(abs(min(x[3] for x in item["result"]) - gap), 2e-6)
                    self.assertGreater(item["min_dot"], 0.99)
                if gap < -0.0016:
                    self.assertEqual(item["native"], item["result"])

    def test_deck_primitive(self):
        data = load(HERE / "gpu/summary.json")
        runs = data["deck_sweeps"]
        self.assertEqual([r["device"] for r in runs], ["cpu", "cuda:0"])
        (source,) = (
            r for r in data["batched"] if r["group"] == "batch4" and r["repeat"] == 3
        )
        (loss,) = source["withdrawal"]["losses"]
        self.assertEqual(
            [loss[k] for k in ("step", "world", "box", "min_tick", "count")],
            [3960, 26, 1, 67, 1],
        )
        self.assertEqual(loss["min_N"], 0)
        self.assertEqual([e["world"] for e in source["endpoint_checks"]], [26])
        for row in runs:
            r = row["result"]
            self.assertEqual(r["source"], source["period_key"] + "_end_26_")
            self.assertEqual(r["seed"], 107)
            self.assertEqual((r["anchor_poses"], r["perturbed"]), (80, 131072))
            self.assertEqual(r["band_m"], 1e-6)
            self.assertEqual(
                sum(r[k] for k in ("overlapping", "separated", "uncertain")), 131152
            )
            self.assertEqual([v["first"] for v in r["orders"]], ["deck", "box1"])
            for v in r["orders"]:
                self.assertGreaterEqual(v["hits"], r["overlapping"])
                self.assertLessEqual(v["hits"] + r["separated"], 131152)
                self.assertLessEqual(v["missed"] + v["extra"], r["uncertain"])
                for key in ("max_miss_m", "max_extra_m"):
                    self.assertTrue(0 <= v[key] <= r["band_m"])

    def test_mesh_depth_and_signed_controls(self):
        gpu = load(HERE / "gpu/summary.json")
        folder = HERE / "ccd/depth"
        meta = load(folder / "cases.json")
        self.assertEqual(meta["samples_sha256"], digest(folder / "cases.npz"))
        self.assertEqual(
            {r["preset"] for r in gpu["depth_checks"]},
            {
                "checked",
                "checked64",
                "grouped",
                "precise",
                "precise64",
                "precise_grouped",
                "sat",
                "sat64",
                "sat_grouped",
                "sat_axis",
                "sat_bidir",
                "sat_axis64",
                "sat_bidir64",
                "sat_axis_grouped",
                "sat_bidir_grouped",
            },
        )
        self.assertEqual(len(gpu["depth_checks"]), 15)
        protocol = load(ROOT / "evidence/stone/protocol-4.1.json")
        depth = protocol["benchmark"]["mesh_depth_checks"]
        self.assertEqual(depth["presets"], [x["preset"] for x in gpu["depth_checks"]])
        self.assertEqual(len(meta["cases"]), 3)
        probes = {p["group"]: p["audit"] for p in gpu["probes"]}
        self.assertEqual(
            set(probes),
            {f"insert{i}" for i in range(1, 9)}
            | {"withdraw1", "withdraw2", "withdraw3"},
        )
        for p in gpu["depth_checks"]:
            self.assertEqual(p["samples_sha256"], meta["samples_sha256"])
            self.assertEqual([c["source"] for c in p["cases"]], meta["cases"])
            for c in p["cases"]:
                a = c["source"]
                r = probes[a["group"]]["repeats"][a["repeat"] - 1]
                (fault,) = [
                    e
                    for e in r["records"]
                    if e["world"] == a["world"] and e["step"] == 31
                ]
                self.assertEqual(fault["first_invalid"], a["tick"])
                self.assertEqual(a["step"], 3605)
                self.assertEqual(a["pair"], [480, 560])
                rows = c["measurements"]
                offsets = [
                    -4096,
                    -2048,
                    -1024,
                    -256,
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
                ]
                if p["preset"].startswith(("precise", "sat")):
                    offsets.extend(i / 16 for i in range(-15, 16) if abs(i) >= 4)
                self.assertEqual(
                    [m["target_um"] for m in rows], [None, *sorted(offsets)]
                )
                self.assertEqual(len(offsets), depth["offsets_per_pose"][p["preset"]])
                self.assertLess(min(x[3] for x in rows[0]["native"]), -0.0068)
                self.assertTrue(-5e-6 < rows[0]["sat_gap_m"] < -3e-6)
                for m in rows:
                    delta = m["target_um"]
                    gap = m["sat_gap_m"]
                    if delta is not None:
                        self.assertLess(abs(gap - delta * 1e-6), 1e-7)
                        if delta <= -256:
                            self.assertEqual(m["native"], m["result"])
                    self.assertLess(abs(m["cpu_gap_m"] - gap), 2e-6)
                    self.assertEqual(bool(m["result"]), gap < 0)
                    if m["result"]:
                        self.assertLess(abs(min(x[3] for x in m["result"]) - gap), 2e-6)
                        self.assertGreater(m["min_dot"], 0.99)
                        self.assertLess(m["surface_error_m"], 2e-6)
                        self.assertLess(m["midplane_error_m"], 2e-6)
        for k in (
            "insert4",
            "insert5",
            "insert6",
            "insert7",
            "insert8",
            "withdraw2",
            "withdraw3",
        ):
            p = probes[k]
            withdrawal = k.startswith("withdraw")
            n, steps, reps = (64, 98, 2) if withdrawal else (128, 60, 4)
            self.assertEqual(
                (p["worlds"], p["steps"], len(p["repeats"])), (n, steps, reps)
            )
            for r in p["repeats"]:
                self.assertEqual(r["ends"], n if withdrawal else 0)
                self.assertTrue(
                    all(
                        r[x] == 0
                        for x in ("integrity_failures", "device_faults", "nonfinite")
                    )
                )
                if withdrawal:
                    self.assertEqual(r["first_end_steps"], [98] * 64)

    def test_versions_and_commands(self):
        self.assertIn("mujoco==3.17.0", (RUNNER / "requirements-3.17.txt").read_text())
        self.assertIn("mujoco==4.1.0", (RUNNER / "requirements.txt").read_text())
        self.assertIn(
            "mujoco-warp==4.1.0", (RUNNER / "requirements-gpu.txt").read_text()
        )
        seen = {}
        total = 0
        for name in MODES:
            doc = load(HERE / name / "manifest.json")
            old = load(OLD / name / "result.json")
            self.assertEqual(doc["source_sha256"], old["trajectory_sha256"])
            self.assertEqual(doc["model"], old["model"]["fingerprint"])
            self.assertEqual(doc["original_steps"], old["steps"])
            self.assertEqual(doc["added_holds"], int(name == "drop"))
            self.assertEqual(doc["steps"], old["steps"] + doc["added_holds"])
            total += doc["steps"]
            gym = load(HERE / name / "gym.json")
            balance = load(HERE / name / "balance.json")
            for result in (doc, gym, balance):
                self.assertEqual(result["mujoco"], "4.1.0")
            self.assertTrue(gym["exact_sensor_and_reward_float32"])
            self.assertEqual(gym["commands_sha256"], doc["commands_sha256"])
            self.assertEqual(gym["demonstration_cut"], name in {"tip", "bridge"})
            self.assertTrue(balance["passed"] and balance["exact_states"])
            self.assertEqual(doc["steps"], balance["samples"])
            self.assertEqual(balance["trajectory_sha256"], doc["trajectory_sha256"])
            self.assertEqual(
                balance["xml_sha256"], digest(PACKAGE / "scenes/gusset/full.xml")
            )
            for file, checksum in doc["files"].items():
                self.assertEqual(checksum, digest(HERE / name / file))
            for stage, row in doc["starts"].items():
                self.assertEqual(
                    row["sha256"], digest(HERE / name / "starts" / f"{stage}.npz")
                )
                seen[stage] = (name, row["steps"])
        self.assertEqual(total, 15302)
        check = load(HERE / "verified.json")
        self.assertEqual(len(seen), 23)
        self.assertEqual(
            {r["stage"]: (r["mode"], r["step"]) for r in check["starts"]}, seen
        )
        metrics = load(HERE / "opening/metrics.json")["metrics"]
        self.assertEqual(
            [metrics[k]["success"] for k in ("policy", "blind", "random")], [59, 40, 6]
        )

    def test_cuda_evidence(self):
        evidence = HERE / "gpu"
        data = load(evidence / "summary.json")
        self.assertEqual(data["samples_sha256"], digest(evidence / "samples.npz"))
        self.assertTrue(data["pairs"] and data["scale"] and data["kernels"])
        seen = set()
        accepted = set()
        for group in data["validation"].values():
            for mode, row in group.items():
                doc = load(HERE / mode / "manifest.json")
                self.assertEqual(row["scene_sha256"], doc["model"])
                self.assertEqual(row["steps"], 80 * row["control_steps"])
                self.assertEqual(row["steps"], row["collision_updates"])
                self.assertEqual(row["reduction"], "off")
                if "momentum" in row:
                    self.assertTrue(row["instrumented"])
                    self.assertEqual(row["evaluator"], "verify")
                    self.assertEqual(row["momentum"]["intervals"], row["control_steps"])
                    self.assertEqual(len(row["momentum"]["objects"]), 21)
                    if row["passed"]:
                        self.assertTrue(row["valid"] and row["info"]["integrity"])
                        self.assertEqual(row["action_sha256"], doc["commands_sha256"])
                        self.assertTrue(row["termination_match"] and row["event_match"])
                        seen.add(mode)
                        if row["settings"].get("complete_frames"):
                            self.assertEqual(row["momentum"]["zero_normal_rows"], 0)
                            accepted.add(mode)
        self.assertEqual(seen, set(MODES))
        self.assertEqual(accepted, set(MODES))
        for group in data["pairs"]:
            for candidate in group["candidates"]:
                for base, run in zip(group["baseline"], candidate["runs"], strict=True):
                    self.assertFalse(run["settings"].get("condition_frames", False))
                    for k in (
                        "scene_sha256",
                        "initial_sha256",
                        "steps",
                        "action_sha256",
                    ):
                        self.assertEqual(run[k], base[k])
                    if candidate["accepted"]:
                        for r in (base, run):
                            self.assertTrue(r["passed"] and r["valid"])
                            self.assertIs(r["shared_gpu"], False)
                            self.assertFalse(r["instrumented"])
                        self.assertGreaterEqual(
                            run["rtf"], group["objective"]["target_rtf"]
                        )

    def test_tensor_and_scale(self):
        data = load(HERE / "gpu/summary.json")
        modes = set()
        for row in data["tensor_checks"]:
            name = row["scenario"]
            ref = load(HERE / name / "manifest.json")
            self.assertEqual(row["scene_sha256"], ref["model"])
            self.assertEqual(row["control_steps"] * 80, row["substeps"])
            self.assertTrue(row["matched_termination"] and row["instrumented"])
            self.assertLessEqual(row["max_reward_delta"], 2e-6)
            self.assertLessEqual(row["max_history_delta"], 1e-8)
            self.assertLessEqual(row["max_geometry_delta_m"], 1e-8)
            if row["passed"] and row["preset"] in ("convex", "checked", "sat_bidir"):
                self.assertEqual(row["control_steps"], ref["steps"])
                self.assertEqual(row["action_sha256"], ref["commands_sha256"])
                self.assertEqual(
                    row["info"]["is_success"], name in {"success", "paced"}
                )
                modes.add((row["preset"], name))
        self.assertEqual(
            modes, {(n, m) for n in ("convex", "checked", "sat_bidir") for m in MODES}
        )
        paced = load(HERE / "paced/manifest.json")
        self.assertGreaterEqual(len(data["training"]), 2)
        for row in data["training"]:
            self.assertEqual(row["evaluator"], "tensor")
            self.assertEqual(row["scene_sha256"], paced["model"])
            self.assertEqual(row["action_sha256"], paced["commands_sha256"])
            self.assertEqual(row["steps"], 80 * paced["steps"])
            self.assertAlmostEqual(row["rtf"] * row["wall_s"], paced["steps"] * 0.04)
            if row["passed"]:
                self.assertTrue(row["valid"])
                self.assertEqual(row["packed"], 6)
        windows = {}
        for row in data["scale"]:
            key = (row["stage"], row["first_action"], row["steps"])
            actions, levels = windows.setdefault(key, (row["action_sha256"], set()))
            self.assertEqual(row["action_sha256"], actions)
            self.assertEqual(row["substeps_per_world"], 80 * row["steps"])
            self.assertAlmostEqual(
                row["transitions_per_second"] * row["wall_s"],
                row["steps"] * row["worlds"],
            )
            if row["valid_segment"] and row["shared_gpu"] is False:
                self.assertEqual(row["flags"], 0)
                levels.add(row["level"])
        for stage in ("draw", "insert", "pick2"):
            self.assertTrue(
                any(
                    key[0] == stage and levels >= {"gym", "device", "tensor"}
                    for key, (_, levels) in windows.items()
                )
            )

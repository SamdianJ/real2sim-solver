"""Exercise the reusable workflow and check C10 directly against the archived trials."""

import copy
import runpy
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import markdown
from bs4 import BeautifulSoup
from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import workflow as wf
from validation import check_url
from workflow_model import LEVELS, STEPS, TEAMS, bi, schema

C10 = ROOT / "cases/C10/workflow.json"
PROOF = ROOT / "evidence/stone/workflow"
TODAY = "2026-12-20"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.data = wf.read(C10)
        self.steps = self.data["steps"]

    def rejects(self, reason=None):
        if reason:
            with self.assertRaisesRegex(ValueError, reason):
                wf.validate(self.data)
        else:
            with self.assertRaises((ValueError, ValidationError)):
                wf.validate(self.data)

    def test_schema_and_handoffs(self):
        contract = wf.read(wf.CONTRACT)
        self.assertEqual(schema(), contract)
        Draft202012Validator.check_schema(contract)
        self.assertEqual(list(STEPS), [f"{n:02}" for n in range(1, 15)])
        self.assertEqual({s["owner"] for s in STEPS.values()}, set(TEAMS))
        for num, s in STEPS.items():
            self.assertTrue(all(k in STEPS and k < num for k in s["needs"]))
            self.assertTrue(set(s["return_to"]) <= STEPS.keys())
            self.assertTrue(s["to"])
            self.assertEqual(
                contract["properties"]["steps"]["properties"][num]["x-handoff"], s
            )

    def test_current_cases_scaffold_without_assessment(self):
        cases = list(ROOT.glob("cases/*/case.zh.json"))
        self.assertIn(ROOT / "cases/C10/case.zh.json", cases)
        for case in cases:
            with self.subTest(case=case.parent.name):
                doc = wf.scaffold(case.parent.name, TODAY)
                self.assertEqual(len(doc["steps"]), 14)
                self.assertTrue(
                    all(
                        row["status"] == "pending" and row["outputs"] is None
                        for row in doc["steps"].values()
                    )
                )
                reports = wf.generate(doc)
                self.assertEqual(len(reports), 2)
                self.assertIn("L1 待证", reports[case.parent / "ACCEPTANCE.zh.md"])

    def test_generated_reports_and_anchors(self):
        for path, body in wf.generate(self.data).items():
            self.assertEqual(path.read_text(), body)
            if path.name.endswith(".en.md"):
                self.assertNotRegex(
                    body.replace("[中文](ACCEPTANCE.zh.md)", ""), "[\u3400-\u9fff]"
                )
            doc = BeautifulSoup(
                markdown.markdown(body, extensions=["tables", "fenced_code"]),
                "html.parser",
            )
            anchors = [item["id"] for item in doc.select("[id]")]
            self.assertCountEqual(anchors, [f"step-{n}" for n in STEPS])
            for link in doc.select("a[href]"):
                url = link["href"]
                if url.startswith("#"):
                    self.assertIn(urlsplit(url).fragment, anchors)
                else:
                    check_url(url, path.parent)
            for table in doc.select("table"):
                for tr in table.select("tbody tr"):
                    self.assertEqual(len(tr.select("td")), len(table.select("th")))

    def test_generated_team_page_and_local_navigation(self):
        for path, body in wf.generate(self.data, views=True).items():
            if path.suffix != ".html":
                continue
            self.assertEqual(path.read_text(), body)
            doc = BeautifulSoup(body, "html.parser")
            ids = [t["id"] for t in doc.select("[id]")]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(doc.select("article")), 14)
            self.assertEqual(len(doc.select(".step-title")), 14)
            self.assertEqual(len(doc.select("#owner option")), 7)
            self.assertFalse(
                doc.select("script[src],iframe,img[src],link[rel=stylesheet]")
            )
            self.assertIn("guide", ids)
            self.assertEqual(
                len(doc.select("#sources table tbody tr")), len(self.data["evidence"])
            )
            if path.name.endswith(".en.html"):
                self.assertNotRegex(
                    doc.get_text().replace("中文", ""), "[\u3400-\u9fff]"
                )
            for link in doc.select("a[href]"):
                url = link["href"]
                if url.startswith("#"):
                    self.assertIn(url[1:], ids)
                else:
                    check_url(url, path.parent)
            for n in STEPS:
                article = doc.find(id="step-" + n)
                self.assertIn(
                    STEPS[n]["gate"][doc.html["lang"][:2]], article.get_text()
                )

    def test_cli_from_empty_instance_to_stale_check(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            cid = "C10"
            for path in (ROOT / "tools").glob("workflow*.py"):
                (base / "tools").mkdir(exist_ok=True)
                shutil.copy(path, base / "tools" / path.name)
            for path in (
                "schema/workflow.schema.json",
                "web/workflow.jinja",
                "docs/WORKFLOW.en.md",
                "docs/WORKFLOW.zh.md",
                f"cases/{cid}/case.en.json",
                f"cases/{cid}/case.zh.json",
            ):
                (base / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / path, base / path)

            def run(*args, expect=True):
                result = subprocess.run(
                    [sys.executable, "tools/workflow.py", *args],
                    cwd=base,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode == 0, expect, result.stderr)

            run("init", cid, "--as-of", TODAY)
            case = base / "cases" / cid
            instance = case / "workflow.json"
            original = instance.read_bytes()
            run("init", cid, "--as-of", "2026-12-19", expect=False)
            self.assertEqual(original, instance.read_bytes())
            run("render", cid)
            run("check")
            self.assertIn("L1 待证", (case / "REVIEW.zh.html").read_text())
            self.assertIn(
                "No per-configuration training data",
                (case / "ACCEPTANCE.en.md").read_text(),
            )
            (case / "REVIEW.zh.html").write_text("stale")
            run("check", cid, expect=False)

    def test_bound_case_and_evidence(self):
        for lang in wf.LANGS:
            old = self.data["case"][lang]
            self.data["case"][lang] = "0" * 64
            self.rejects("pinned case")
            self.data["case"][lang] = old
        self.data["evidence"][0]["sha256"] = "0" * 64
        self.rejects("changed evidence")

    def test_reject_duplicate_keys_and_nonfinite_values(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "bad.json"
            for data in ('{"x": 1, "x": 2}', '{"x": NaN}', '{"x": Infinity}'):
                f.write_text(data)
                with self.assertRaises(ValueError):
                    wf.read(f)

    def test_required_step_and_gap(self):
        item = self.steps.pop("14")
        self.rejects()
        self.steps["14"] = item
        self.steps["08"]["gap"] = None
        self.rejects()

    def test_unsupported_grades(self):
        self.steps["13"]["status"] = "met"
        self.rejects("unqualified target configuration")
        self.steps["13"]["status"] = "failed"
        self.data["dimensions"]["rl"]["status"] = "met"
        self.rejects("whole-task policy")

    def test_cannot_label_simulation_as_qualified_physics(self):
        self.data["dimensions"]["physics"]["status"] = "met"
        self.rejects("physical confirmation unsupported")

    def test_expert_review_is_distinct(self):
        self.steps["01"]["reviews"] = [
            {
                "team": "ego",
                "reviewer": "Sample",
                "date": TODAY,
                "verdict": "accept",
                "record": "optical",
            }
        ]
        self.rejects("cannot sign")
        self.steps["01"]["reviews"] = []
        self.steps["01"]["outputs"]["criteria"][0]["kind"] = "expert_confirmed"
        self.rejects("lacks expert confirmation")

    def test_waiver_only_for_evidenced_steps_with_recipient(self):
        for key, source in (("08", "cpu"), ("14", "native")):
            row = self.steps[key]
            old = copy.deepcopy(row)
            row["status"] = "waived"
            row["evidence_ids"] = [source]
            self.rejects("receiver acceptance")
            self.steps[key] = old
        self.steps["13"]["status"] = "waived"
        self.rejects()

    def test_no_calibration_from_empty_sheet(self):
        self.steps["08"]["status"] = "met"
        self.rejects("without physical samples")
        self.steps["08"]["status"] = "missing"
        self.steps["06"]["outputs"]["priors"][0]["kind"] = "measured"
        self.rejects("lacks measurement")

    def test_reference_chain(self):
        for obj, key in [
            (self.steps["02"]["outputs"]["responses"][0], k)
            for k in (
                "entities",
                "stages",
                "channels",
                "calibration",
                "criterion_ids",
                "evidence_ids",
            )
        ] + [(self.steps["11"]["outputs"]["drives"][0], "response_ids")]:
            with self.subTest(key=key):
                obj[key].append("unbound")
                self.rejects()
                obj[key].pop()
        self.steps["06"]["outputs"]["priors"].pop(0)
        self.rejects("missing response or parameter groups")

    def test_intervals_and_budgets(self):
        item = self.steps["06"]["outputs"]["priors"][0]
        item.update(lower=0.2, upper=0.1)
        self.rejects("unjustified range")
        item.update(upper=0.6)
        self.rejects("unjustified range")
        item.update(range_basis=bi("测试依据", "Test basis"))
        wf.validate(self.data)
        self.steps["03"]["outputs"]["budget"]["substeps"] = 81
        self.rejects("physics clock")

    def test_incomplete_and_duplicate_launch(self):
        campaign = self.steps["13"]["outputs"]["campaigns"][0]
        failed = next(r for r in campaign["runs"] if r["outcome"] != "complete")
        failed["completed_steps"] = 11
        self.rejects("never pool")
        failed["completed_steps"] = 0
        failed["id"] = campaign["runs"][0]["id"]
        self.rejects("duplicate launch")

    def test_invalid_policy_denominator(self):
        self.steps["13"]["outputs"]["evaluations"][0]["results"][0]["invalid"] = 6
        self.rejects("episode accounting")

    def test_holdout_overlap(self):
        # Synthetic metadata tests the validator only. No case records are modified.
        stub = dict(self.data["evidence"][0], id="synthetic", kind="measurement")
        self.data["evidence"].append(stub)
        e = {
            "prior_id": "crease_k",
            "fit_ids": ["piece1"],
            "holdout_ids": ["piece1"],
            "estimate": 0.1,
            "lower": 0.08,
            "upper": 0.2,
            "basis": bi("测试区间", "Test interval"),
            "channel": "fold_m",
            "metric": bi("最大误差", "Maximum error"),
            "error_unit": "N.m",
            "holdout_error": 0.001,
            "max_error": 0.01,
            "evidence_ids": ["synthetic"],
        }
        self.steps["08"]["outputs"]["estimates"] = [e]
        self.rejects("holdout leakage")
        e["holdout_ids"] = ["piece2"]
        e["estimate"] = 1
        self.rejects("outside interval")


class GradeTests(unittest.TestCase):
    @staticmethod
    def campaign(level):
        q = LEVELS[level]
        n = q["seeds"]
        runs = [
            {
                "id": f"run{i}",
                "seed": i,
                "outcome": "complete",
                "completed_steps": q["steps"] // n + (i < q["steps"] % n),
                "completed_updates": 1,
                "recovered_steps": 0,
            }
            for i in range(n)
        ]
        return {
            "runs": runs,
            "worlds": q["worlds"],
            "randomization": "unknown" if level == "L1" else q["randomization"],
            "invalid_used": 0,
            "memory_stable": True,
            "updates_verified": True,
        }

    def test_exact_limits_and_strict_recovery(self):
        for level, q in LEVELS.items():
            with self.subTest(level=level):
                c = self.campaign(level)
                self.assertEqual(wf.highest(c), level)
                self.assertEqual(wf.metrics(c)["steps"], q["steps"])
                threshold = round(q["recovery_lt"] * q["steps"])
                c["runs"][0]["recovered_steps"] = threshold
                self.assertFalse(wf.qualified(c, level))
                c["runs"][0]["recovered_steps"] -= 1
                self.assertTrue(wf.qualified(c, level))
                c["runs"][0]["completed_steps"] -= 1
                self.assertFalse(wf.qualified(c, level))

    def test_missing_or_insufficient_evidence(self):
        for field, new in [
            ("worlds", 31),
            ("invalid_used", None),
            ("invalid_used", 1),
            ("memory_stable", False),
            ("memory_stable", None),
            ("updates_verified", False),
            ("updates_verified", None),
        ]:
            c = self.campaign("L1")
            c[field] = new
            self.assertIsNone(wf.highest(c))
        c = self.campaign("L1")
        c["runs"][1]["seed"] = c["runs"][0]["seed"]
        self.assertIsNone(wf.highest(c))
        c = self.campaign("L3")
        c["randomization"] = "unknown"
        self.assertIsNone(wf.grade(c, "L2")["randomization"])
        self.assertEqual(wf.highest(c), "L1")
        c["randomization"] = "basic"
        self.assertEqual(wf.highest(c), "L2")
        c["runs"][0]["recovered_steps"] = None
        self.assertIsNone(wf.highest(c))

    def test_one_stop_disqualifies_complete_volume(self):
        c = self.campaign("L3")
        c["runs"].append(
            {
                "id": "stop",
                "outcome": "crash",
                "seed": 888,
                "completed_updates": 0,
                "completed_steps": 0,
                "recovered_steps": None,
            }
        )
        m = wf.metrics(c)
        self.assertEqual((m["stops"], m["steps"], m["attempts"]), (1, 100_000_000, 11))
        self.assertIsNone(m["rate"])
        self.assertIsNone(wf.highest(c))


class StoneSourceTests(unittest.TestCase):
    """Check the specific C10 measurements instead of trusting the summary text."""

    @classmethod
    def setUpClass(cls):
        cls.record = wf.read(C10)
        cls.steps = cls.record["steps"]
        cls.strict = wf.read(PROOF / "strict.json")
        cls.jobs = wf.references(cls.steps["13"]["outputs"]["campaigns"])
        cls.launches = {r["id"]: (c, r) for c in cls.jobs.values() for r in c["runs"]}

    def test_no_dropped_switched_or_invented_gpu_runs(self):
        strict = self.strict
        inputs = wf.read(PROOF / "launches.json")
        self.assertEqual(wf.hash_file(PROOF / "strict.json"), inputs["study_sha256"])
        self.assertEqual(inputs["versions"], strict["versions"])
        completed = {d["key"]: d for d in strict["runs"]}
        rejected = {d["group"]: d for d in strict["failures"]}
        launched = {
            k for k, (job, r) in self.launches.items() if job["backend"] == "gpu"
        }
        self.assertTrue(completed.keys().isdisjoint(rejected))
        self.assertEqual(launched, completed.keys() | rejected.keys())
        self.assertCountEqual(launched, strict["all"]["keys"])
        self.assertCountEqual(launched, [d["id"] for d in inputs["runs"]])
        for src in inputs["runs"]:
            key = src["id"]
            job, r = self.launches[key]
            orig = completed.get(key) or rejected[key]
            self.assertEqual(strict["files"][src["source"]], src["sha256"])
            self.assertEqual(src["source"].split("/")[0], key)
            self.assertEqual(job["preset"], src["preset"])
            self.assertEqual(job["worlds"], src["worlds"])
            self.assertEqual(job["preset"], orig["preset"])
            self.assertEqual(r["seed"], src["seed"])
            self.assertEqual(r["seed"], orig["seed"])
            self.assertTrue(src["device_faults"])
            if key in completed:
                self.assertEqual(src["settings_ref"], job["preset"])
                cfg = inputs["complete_run_settings"][src["settings_ref"]]
                self.assertEqual(cfg["versions"], strict["versions"])
                self.assertEqual(
                    cfg["stages"], ["reset", "unfold", "pick1", "before_drop"] * 8
                )
                self.assertEqual(
                    cfg["settings"]["grouped_pairs"], job["id"] == "gpu-grouped"
                )
                self.assertEqual(r["outcome"], "complete")
                self.assertEqual(r["completed_steps"], src["transitions"])
                self.assertEqual(
                    src["transitions"], job["worlds"] * src["horizon"] * src["updates"]
                )
                self.assertEqual(r["completed_updates"], src["updates"])
                self.assertEqual(src["updates"], len(orig["actor_step_l2"]))
                self.assertGreater(max(orig["actor_step_l2"]), 0)
                self.assertGreater(orig["critic_step_l2"], 0)
            else:
                self.assertIsNone(src["settings_ref"])
                self.assertEqual(r["outcome"], "numerical_stop")
                self.assertEqual(src["error"], orig["error"])
                self.assertIn("0x400000", orig["error"])
                self.assertIsNone(src["transitions"])
                self.assertEqual(r["completed_steps"], 0)
        gpu = [wf.metrics(c) for c in self.jobs.values() if c["backend"] == "gpu"]
        for stat in ("steps", "updates"):
            self.assertEqual(
                sum(j[stat] for j in gpu),
                strict[
                    "completed_transitions" if stat == "steps" else "completed_updates"
                ],
            )

    def test_priors_match_the_actual_preset(self):
        config = runpy.run_path(str(ROOT / "runners/stone/stone/config.py"))
        task = config["Task"].gusset()
        priors = self.steps["06"]["outputs"]["priors"]
        values = {v["id"]: v["value"] for v in priors if v["value"] is not None}
        self.assertEqual(len(values), 19)
        self.assertEqual(sum(p["kind"] == "assumption" for p in priors), 18)
        self.assertEqual(
            [p["id"] for p in priors if p["kind"] == "protocol"], ["dwell"]
        )
        self.assertAlmostEqual(
            (6 * values["width"] - values["tray_x"] + values["board"]) * 1000, 25.44
        )
        for field, value in values.items():
            self.assertEqual(getattr(task, field), value)
        self.assertEqual(len({v["calibration_id"] for v in priors}), 9)
        self.assertFalse(self.steps["08"]["outputs"]["estimates"])
        self.assertEqual(self.steps["08"]["status"], "missing")

    def test_scene_and_actuation_match(self):
        scene = ROOT / "runners/stone/stone/scenes/gusset"
        manifest = wf.read(scene / "models.json")["full"]
        self.assertEqual(manifest["sha256"], wf.hash_file(scene / "full.xml"))
        self.assertEqual(manifest["check"]["actuator_targets"], "hands_only")
        self.assertFalse(manifest["check"]["payload_gravity_compensation"])
        self.assertEqual(manifest["check"]["free_cartons"], 10)
        self.assertEqual(manifest["check"]["free_trays"], 11)
        cpu = wf.read(PROOF / "cpu.json")
        self.assertEqual(
            {t["model"] for t in cpu["trials"] if t["factor"] == 1},
            {manifest["fingerprint"]},
        )
        hybrid = wf.read(PROOF / "hybrid.json")
        self.assertEqual(
            {t["trial"]["scene_sha256"] for t in hybrid["runs"]},
            {manifest["fingerprint"]},
        )

    def test_mixed_recovery_accounting(self):
        mixed = wf.read(PROOF / "hybrid.json")
        self.assertEqual(mixed["strict_sha256"], wf.hash_file(PROOF / "strict.json"))
        ids = {
            r["id"]
            for c in self.jobs.values()
            if c["backend"] == "hybrid"
            for r in c["runs"]
        }
        self.assertEqual(len(ids), len(mixed["runs"]))
        for index, item in enumerate(mixed["runs"], 1):
            src = item["trial"]
            v = item["verification"]
            key = f"mixed{index}"
            self.assertIn(key, ids)
            job, r = self.launches[key]
            self.assertEqual(src["versions"], self.strict["versions"])
            self.assertEqual(src["preset"], job["preset"])
            self.assertEqual(src["worlds"], job["worlds"])
            self.assertEqual(src["seed"], r["seed"])
            self.assertEqual(src["seed"], v["seed"])
            self.assertEqual(src["transitions"], r["completed_steps"])
            self.assertEqual(v["updates"], r["completed_updates"])
            self.assertEqual(v["cpu_periods"], r["recovered_steps"])
            self.assertEqual(
                v["cpu_periods"] + v["pure_gpu_periods"], r["completed_steps"]
            )
            self.assertEqual(len(v["period_checks"]), v["cpu_periods"])
            self.assertTrue(all(z["integrity"] for z in v["period_checks"]))
            self.assertGreater(max(src["actor_step_l2"]), 0)
            self.assertGreater(src["critic_step_l2"], 0)

    def test_configurations_do_not_pool(self):
        expected = {
            "gpu-regular": (12, 4, 153600, None),
            "gpu-grouped": (11, 5, 140800, None),
            "hybrid-regular": (4, 0, 51200, 2),
            "hybrid-grouped": (4, 0, 51200, 1),
        }
        self.assertEqual(set(expected), self.jobs.keys())
        self.assertEqual(self.record["candidate"], "gpu-grouped")
        self.assertEqual(
            self.jobs[self.record["candidate"]]["preset"],
            self.strict["all"]["candidate"],
        )
        for k, c in self.jobs.items():
            m = wf.metrics(c)
            self.assertEqual(
                (m["finished"], m["stops"], m["steps"], m["recovered"]), expected[k]
            )
            self.assertEqual(m["longest"], 12800)
            self.assertIsNone(wf.highest(c))
            self.assertIsNone(wf.grade(c, "L1")["memory"])
            self.assertIsNone(wf.grade(c, "L1")["invalid_used"])
            self.assertTrue(wf.grade(c, "L1")["randomization"])

    def test_optical_limits_and_opening_policy(self):
        optical = wf.read(PROOF.parent / "image-priors.json")
        clips = optical["other_recordings"]
        self.assertEqual(
            (clips["n_episodes"], clips["both_visible"], clips["both_positive"]),
            (97, 38, 38),
        )
        span = optical["held_out_terminal_span"]
        self.assertEqual(span["samples"], 12)
        self.assertLess(span["sim_ratio"], min(span["range"]))
        bench = wf.read(
            ROOT / "runners/stone/stone/reports/gusset41/opening/metrics.json"
        )
        ev = self.steps["13"]["outputs"]["evaluations"]
        self.assertEqual([e["scope"] for e in ev], ["subtask"])
        self.assertTrue(
            set(bench["training_seed_ids"]).isdisjoint(bench["evaluation_seed_ids"])
        )
        self.assertEqual(len(bench["evaluation_seed_ids"]), 64)
        self.assertCountEqual([r["id"] for r in ev[0]["results"]], bench["metrics"])
        for r in ev[0]["results"]:
            a = bench["metrics"][r["id"]]
            self.assertEqual(
                {k: r[k] for k in ("episodes", "success", "invalid")},
                {k: a[k] for k in ("episodes", "success", "invalid")},
            )
            self.assertEqual(
                a["clean_miss"], r["episodes"] - r["success"] - r["invalid"]
            )

    def test_physical_controls_and_invalid_bridges(self):
        cpu = wf.read(PROOF / "cpu.json")
        controls = wf.read(PROOF / "controls.json")
        drives = wf.references(self.steps["11"]["outputs"]["drives"])
        self.assertEqual(cpu["runtime"], "4.1.0")
        self.assertEqual(set(drives), {"success", "paced", "bridge", "tip", "drop"})
        self.assertCountEqual(
            [(e["mode"], e["dt_ms"]) for e in cpu["results"]],
            [(k, dt) for k in drives for dt in (0.125, 0.25, 0.5)],
        )
        for r in cpu["results"]:
            self.assertTrue(r["valid"] and r["mechanism"])
            self.assertEqual(r["planned"], r["steps"])
            self.assertEqual(
                drives[r["mode"]]["target"] == "success", r["outcome"] == "success"
            )
        self.assertEqual(len(controls["pairs"]), 12)
        self.assertTrue(all(a["passed"] and a["valid"] for a in controls["pairs"]))
        for file, expected in (("drives500", [4, 5]), ("drives250", [5, 5])):
            s = wf.read(PROOF / f"{file}.json")
            for preset, n in zip(
                ("sat_edges_ridge", "sat_edges_ridge_grouped"), expected, strict=True
            ):
                rows = [r for r in s["runs"] if r["preset"] == preset]
                self.assertCountEqual([r["mode"] for r in rows], drives.keys())
                self.assertEqual(sum(r["passed"] for r in rows), n)
                for r in rows:
                    if not r["passed"]:
                        self.assertEqual(r["mode"], "bridge")
                        self.assertEqual(round(r["join_mm"], 3), 2.553)
                        self.assertEqual(r["outcome"], "invalid_contact")
        modes = wf.read(PROOF / "pairs.json")["modes"]
        rows = [
            (mode, r)
            for mode, item in modes.items()
            for r in item["schedules"].values()
        ]
        self.assertEqual(
            [sum(r[k] for mode, r in rows) for k in ("attempts", "passed", "invalid")],
            [80, 74, 6],
        )
        self.assertEqual({mode for mode, r in rows if r["invalid"]}, {"bridge"})


if __name__ == "__main__":
    unittest.main()

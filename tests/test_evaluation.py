"""Gallery contract tests. The synthetic cable task is never published."""
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from jsonschema import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import evaluation as ev
from common import parse


def cable():
    return {
        "id": "RJ45", "title": "RJ45 insertion", "task": "Assembly",
        "version": "demo", "rubric_version": ev.RUBRIC["version"], "mode": "public",
        "mechanisms": ["Latch", "Friction"], "solvers": ["Unknown"],
        "scope": "Illustrative insertion fixture", "source": "https://example.org/cable",
        "assessor": "Fixture", "as_of": "2026-12-21", "attribution": "third_party",
        "sources": [{"id": "paper", "kind": "method", "url": "https://example.org/paper",
                     "locator": "Section 2"}],
        "answers": {q: {"status": "pending", "reason": "", "action": "", "evidence_ids": []}
                    for q in ev.QUESTIONS},
    }


class EvaluationTests(unittest.TestCase):
    def test_fixed_denominators(self):
        self.assertEqual(len(ev.QUESTIONS), 56)
        a = cable()["answers"]
        for status, expected, covered in [("pass", [12, 32, 12], 56), ("missing", [0]*3, 0),
                                           ("fail", [0]*3, 56), ("pending", [0]*3, 0)]:
            for item in a.values():
                item["status"] = status
            scores = ev.score(a)
            self.assertEqual([s["passed"] for s in scores["phases"].values()], expected)
            self.assertEqual(scores["covered"], covered)

    def test_public_assessment(self):
        doc = cable()
        doc["answers"]["01.1"].update(status="pass", reason="Task described", evidence_ids=["paper"])
        doc["answers"]["01.2"].update(status="fail", reason="Contradicted", action="Audit",
                                     evidence_ids=["paper"])
        r = ev.assess(doc)
        self.assertEqual(r["scores"]["steps"]["01"]["percent"], 25)
        self.assertEqual(r["scores"]["covered"], 2)
        self.assertEqual(r["scores"]["phases"]["Training Readiness"], {"passed": 0, "total": 12, "percent": 0})
        self.assertIsNone(r["tier"])

    def test_invalid_public(self):
        for edit in [
            lambda d: d["answers"].pop("01.2"), lambda d: d.update(score=100),
            lambda d: d.update(tier="L3"), lambda d: d.update(rubric_version="99"),
            lambda d: d["sources"].append(dict(d["sources"][0], locator="other")),
            lambda d: d.update(source="javascript:alert(1)"),
            lambda d: d["answers"]["01.1"].update(status="pass", reason="X"),
            lambda d: d["answers"]["01.3"].update(status="pass", evidence_ids=["paper"], reason="X"),
            lambda d: d["answers"]["02.1"].update(evidence_ids=["unknown"]),
            lambda d: d["answers"]["03.1"].update(status="missing"),
            lambda d: d["answers"]["08.1"].update(status="waived"),
            lambda d: d.update(mode="reproducible"),
        ]:
            doc = cable()
            edit(doc)
            with self.subTest(edit=edit), self.assertRaises((ValueError, ValidationError)):
                ev.assess(doc)

    def test_stone_bindings_and_gate(self):
        doc = parse("evaluations/C10.json")
        r = ev.assess(doc)
        self.assertEqual(len(r["sources"]), 29)
        self.assertEqual(r["physical"], "inconclusive")
        self.assertIsNone(r["tier"])
        self.assertEqual(r["training"]["stops"], 5)
        self.assertEqual(r["training"]["steps"], 140800)
        self.assertEqual(r["answers"]["13.2"]["status"], "fail")
        self.assertEqual(r["answers"]["13.4"]["status"], "missing")
        self.assertEqual(r["answers"]["08.2"]["status"], "missing")
        for edit in [lambda d: d.update(version="9"), lambda d: d.update(workflow_sha256="0"*64),
                     lambda d: d["answers"]["13.2"].update(status="pass"),
                     lambda d: d["answers"]["08.2"].update(status="pass", evidence_ids=["form"])]:
            bad = deepcopy(doc)
            edit(bad)
            with self.assertRaises(ValueError):
                ev.assess(bad)

    def test_public_only_build(self):
        from build_site import site_files
        with TemporaryDirectory() as folder:
            path = Path(folder) / "RJ45.json"
            path.write_text(json.dumps(cable()))
            files = site_files(Path(folder))
            self.assertIn("case-RJ45.html", files)
            self.assertNotIn("C10", files["index.html"])
            self.assertNotIn("Stone", files["case-RJ45.html"])
            self.assertEqual(len(json.loads(files["gallery.json"])["cases"]), 1)
            path.rename(path.with_name("WRONG.json"))
            with self.assertRaises(ValueError):
                site_files(Path(folder))

    def test_accepted_waiver_still_needs_individual_proof(self):
        data = parse("cases/C10/workflow.json")
        # Synthetic receiving review, restricted to this in-memory fixture.
        data["evidence"].append(dict(data["evidence"][0], id="review", kind="expert_review"))
        sources = ev.workflow.references(data["evidence"])
        for n, proof in [("08", "cpu"), ("14", "native")]:
            step = data["steps"][n]
            step.update(status="waived", evidence_ids=[proof, "review"], reviews=[
                dict(team=step["handoff_to"][0], reviewer="Fixture", date=data["as_of"],
                     verdict="accept", record="review")
            ])
            ev.workflow.validate(data)
            answers = cable()["answers"]
            answers[n + ".2"].update(status="pass", evidence_ids=[proof], reason="Bounded")
            ev.check_proof(answers, sources, data)
            self.assertEqual(ev.score(answers)["steps"][n]["percent"], 25)
            for unsupported in ("review", "protocol"):
                answers[n + ".2"]["evidence_ids"] = [unsupported]
                with self.assertRaises(ValueError):
                    ev.check_proof(answers, sources, data)

    def test_stone_report_matches_ledger(self):
        from build_site import site_files
        from bs4 import BeautifulSoup
        files = site_files()
        item = next(i for i in json.loads(files["gallery.json"])["cases"] if i["id"] == "C10")
        self.assertEqual(item["scores"]["covered"], 41)
        self.assertEqual([s["passed"] for s in item["scores"]["phases"].values()], [9, 20, 9])
        report = BeautifulSoup(files[item["url"]], "html.parser")
        ledger = parse("evaluations/C10.json")["answers"]
        self.assertEqual(len(report.select(".answer")), 56)
        for q, row in ledger.items():
            answer = report.find(id="q-" + q)
            self.assertIn(row["status"], answer.select_one(".state")["class"])
            self.assertIn(row["reason"], answer.get_text())
            self.assertEqual(len(answer.select(".cite")), len(row["evidence_ids"]))
        for n, result in item["scores"]["steps"].items():
            self.assertEqual(report.select_one(f"#score-{n} summary small").text, f"{result['passed']}/4")

    def test_duplicate_question_key(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "RJ45.json"
            path.write_text('{"answers":{"01.1":{}, "01.1":{}}}')
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                list(ev.assessments(Path(folder)))

    def test_policy_scope_and_training_sources(self):
        doc = parse("evaluations/C10.json")
        doc["answers"]["13.2"]["evidence_ids"] = ["hybrid"]
        with self.assertRaisesRegex(ValueError, "wrong campaign"):
            ev.assess(doc)
        data = parse("cases/C10/workflow.json")
        sources = ev.workflow.references(data["evidence"])
        result = data["steps"]["13"]["outputs"]["evaluations"][0]
        row = {"status": "fail", "evidence_ids": ["subtask"]}
        with self.assertRaisesRegex(ValueError, "full-task"):
            ev.check_proof({"13.4": row}, sources, data)
        result["scope"] = "full_task"
        result["results"][0]["success"] = 0
        ev.check_proof({"13.4": row}, sources, data)
        row["status"] = "pass"
        with self.assertRaisesRegex(ValueError, "full-task"):
            ev.check_proof({"13.4": row}, sources, data)

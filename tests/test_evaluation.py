"""Evidence ingestion, recognition and scoring across the two submission routes."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup
from jsonschema import Draft202012Validator, ValidationError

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
        "evidence": [],
    }


def material(**measurements):
    return dict(kind="simulation_result", version="demo", configuration="bench A",
                url="https://example.org/log", locator="Table 2",
                protocol="https://example.org/test#criteria", measurements=measurements)


CLEAN = {"planned": 4, "tested": 4, "violations": 0}


class EvaluationTests(unittest.TestCase):
    def test_empty(self):
        doc = cable()
        for value in [[], None, {}, ["unreadable"], [None], [42]]:
            with self.subTest(value=value):
                doc["evidence"] = value
                r = ev.assess(doc)
                self.assertEqual(len(r["findings"]), 56)
                self.assertEqual({x["status"] for x in r["findings"].values()}, {"none"})
                self.assertEqual(r["scores"]["covered"], 0)
                self.assertEqual([x["total"] for x in r["scores"]["phases"].values()], [12,32,12])
        doc.pop("evidence")
        self.assertEqual(ev.assess(doc)["scores"]["covered"], 0)

    def test_one_file_multiple_metrics_and_failures(self):
        m = material(success_replays=CLEAN, failure_replays=dict(CLEAN, violations=1),
                     interventions=dict(CLEAN, tested=2), random_key=CLEAN)
        doc = dict(cable(), evidence=[m, m, {}, None])
        r = ev.assess(doc)
        self.assertEqual(r["scores"]["steps"]["11"], {"passed":1, "total":4, "percent":25})
        self.assertEqual(r["scores"]["covered"], 2)
        self.assertEqual(r["findings"]["11.3"]["status"], "fail")
        self.assertEqual(r["findings"]["11.4"]["status"], "none")
        self.assertEqual(r["scores"]["phases"]["Training Readiness"]["passed"], 0)
        self.assertTrue(r["diagnostics"])
        self.assertIsNone(r["tier"])

    def test_no_silent_credit(self):
        m = material(success_replays=CLEAN)
        for bad in [dict(m, locator=" "), dict(m, version="old"), dict(m, url="javascript:alert(1)"),
                    dict(m, kind="method"), dict(m, protocol=""), dict(m, configuration=""),
                    dict(m, status="pass"), dict(m, url="https://user@host/a"),
                    *[material(success_replays=x) for x in
                      ({"pass":True}, {"status":"pass"}, CLEAN | {"tested":True}, None, "pass",
                       dict(CLEAN, tested=5), dict(CLEAN, planned=0), dict(CLEAN, violations=-1),
                       dict(CLEAN, violations=5), dict(CLEAN, tested=0), dict(CLEAN, score=100))]]:
            with self.subTest(bad=bad):
                self.assertEqual(ev.assess(dict(cable(), evidence=[bad]))["scores"]["covered"], 0)

    def test_conflict_cannot_hide_failure(self):
        a, b = material(success_replays=CLEAN), material(success_replays=dict(CLEAN, violations=1))
        for rows in [[a,b], [b,a]]:
            result = ev.assess(dict(cable(), evidence=rows))
            self.assertEqual(result["findings"]["11.2"]["status"], "fail")
            self.assertEqual(result["scores"]["covered"], 1)

    def test_threshold_required(self):
        value = dict(samples=3, unit="N", value=5)
        for limits, expected in [({}, "none"), (dict(min=7,max=2),"none"), (dict(min=2,max=5),"pass"),
                                 (dict(min=2,max=4),"fail"), (dict(min=2,max=5,samples=0),"none")]:
            m = material(prototype_response=value | limits)
            self.assertEqual(ev.assess(dict(cable(), evidence=[m]))["findings"]["07.3"]["status"], expected)

    def test_strict_envelope_and_version(self):
        Draft202012Validator.check_schema(ev.schema())
        for extra in [dict(score=100), dict(tier="L3"), dict(answers={}), dict(rubric_version="1.0.0"),
                      dict(source="javascript:alert(1)"), dict(mode="reproducible"), dict(id="../test")]:
            with self.assertRaises((ValueError, ValidationError)):
                ev.assess(cable() | extra)

    def test_public_only_build(self):
        from build_site import site_files
        with TemporaryDirectory() as folder:
            path = Path(folder) / "RJ45.json"
            path.write_text(json.dumps(cable()))
            files = site_files(Path(folder))
            self.assertNotIn("C10", files["index.html"])
            self.assertNotIn("Stone", files["case-RJ45.html"])
            self.assertEqual(len(json.loads(files["gallery.json"])["cases"]), 1)
            self.assertEqual(files["case-RJ45.html"].count("None · 无"), 56)
            self.assertNotIn("data-q=", files["evaluate.html"])
            path.rename(path.with_name("WRONG.json"))
            with self.assertRaises(ValueError):
                site_files(Path(folder))

    def test_duplicate_key(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "RJ45.json"
            path.write_text('{"id":"RJ45","id":"X1"}')
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                list(ev.assessments(Path(folder)))

    def test_stone_binding_and_release(self):
        doc = parse("evaluations/C10.json")
        self.assertNotIn("answers", doc)
        r = ev.assess(doc)
        self.assertEqual(len(r["sources"]), 29)
        self.assertEqual(r["physical"], "inconclusive")
        self.assertIsNone(r["tier"])
        self.assertEqual(r["training"]["stops"], 5)
        self.assertEqual(r["training"]["steps"], 140800)
        for q in ("04.3","09.1","13.2"):
            self.assertEqual(r["findings"][q]["status"], "fail")
        for q in ("01.3","07.3","08.2","08.3","08.4","13.4","14.4"):
            self.assertEqual(r["findings"][q]["status"], "none")
        for q in ("11.2","11.3","11.4","13.1","13.3"):
            self.assertEqual(r["findings"][q]["status"], "pass")
        for extra in [dict(version="9"), dict(workflow_sha256="0"*64), dict(evidence=[])]:
            with self.assertRaises((ValueError, ValidationError)):
                ev.assess(doc | extra)

    def test_stone_report(self):
        from build_site import site_files
        files = site_files()
        item = next(i for i in json.loads(files["gallery.json"])["cases"] if i["id"] == "C10")
        report = BeautifulSoup(files[item["url"]], "html.parser")
        expected = ev.assess(parse("evaluations/C10.json"))
        self.assertEqual(item["scores"], expected["scores"])
        self.assertEqual(len(report.select(".evidence-row")), 56)
        for q, row in expected["findings"].items():
            evidence = report.find(id="q-" + q)
            self.assertIn(row["status"], evidence.select_one(".state")["class"])
            self.assertEqual(len(evidence.select(".cite")), len(row["evidence_ids"]))
        for n, result in item["scores"]["steps"].items():
            self.assertEqual(report.select_one(f"#score-{n} summary small").text, f"{result['passed']}/4")

    def test_all_requirement_rules_are_reachable(self):
        samples = dict(
            audit=CLEAN, range=dict(samples=3,value=0.1,min=0,max=0.2,unit="s"),
            speed=dict(pairs=3,baseline_per_s=30,candidate_per_s=60),
            updates=dict(steps=100000,updates=4,verified_updates=4),
            stability=dict(attempts=4,stops=0,steps=100000,recovered=0,invalid_used=0,memory_growth_mib=0),
            scale=dict(worlds=32,steps=100000,seeds=3),
            policy=dict(scope="full_task",episodes=10,success=9,invalid=1,
                        baseline_success=6,baseline_invalid=2,min_rate=0.8),
        )
        doc = cable()
        for spec in ev.CHECKS.values():
            s = material(**{spec["metric"]:samples[spec["rule"]]})
            s["kind"] = spec["kinds"][0]
            if s["kind"] == "expert_review":
                s.update(reviewer="Fixture operator",reviewed_on=doc["as_of"])
            if spec["metric"] == "release_regression":
                s["physics_url"] = "https://example.org/paired"
            doc["evidence"].append(s)
        Draft202012Validator(ev.schema()).validate(doc)
        result = ev.assess(doc)
        self.assertEqual({f["status"] for f in result["findings"].values()}, {"pass"})
        self.assertEqual(result["scores"]["covered"], 56)
        self.assertIsNone(result["tier"])
        self.assertEqual(result["physical"], "unverified")

    def test_critical_limits_and_roles(self):
        base = dict(attempts=16,stops=0,steps=100000,invalid_used=0,memory_growth_mib=0)
        self.assertIs(ev.judge("stability",dict(base,recovered=100)),False)
        self.assertIs(ev.judge("stability",dict(base,recovered=99)),True)
        self.assertIsNone(ev.judge("stability",dict(attempts=16,stops=0)))
        self.assertIs(ev.judge("stability",dict(attempts=16,stops=5)),False)
        m = dict(scope="subtask",episodes=64,success=59,invalid=5,baseline_success=40,
                 baseline_invalid=20,min_rate=0.8)
        self.assertIsNone(ev.judge("policy",m))
        e = parse("cases/C10/workflow.json")["steps"]["13"]["outputs"]["evaluations"][0]
        self.assertFalse(ev.matches_policy(e,"subtask",m))
        self.assertTrue(ev.matches_policy(dict(e,scope="full_task"),"subtask",m))
        self.assertFalse(ev.matches_policy(dict(e,scope="full_task"),"subtask",dict(m,success=64)))
        for bad in [dict(kind="expert_review"), dict(kind="expert_review", reviewer="X",reviewed_on="2031-01-01")]:
            doc = dict(cable(), evidence=[material(expert_review=CLEAN) | bad])
            self.assertEqual(ev.assess(doc)["scores"]["covered"], 0)

    def test_template_and_example(self):
        sample = parse("schema/evidence-example.json")
        Draft202012Validator(ev.schema()).validate(sample)
        doc = parse("schema/evidence-template.json")
        self.assertEqual(set(doc), set(sample))
        self.assertEqual(doc["evidence"], [])
        actual = ev.assess(sample)
        self.assertEqual([actual["findings"][q]["status"] for q in
                         ["11.2","11.3","11.4"]], ["pass","fail","none"])
        self.assertEqual(actual["scores"]["covered"],2)

    def test_waivers_preserve_denominators_and_require_linked_observations(self):
        data = parse("cases/C10/workflow.json")
        data["evidence"].append(dict(data["evidence"][0], id="review", kind="expert_review"))
        sources = ev.workflow.references(data["evidence"])
        for n, sid in [("08","cpu"), ("14","native")]:
            step = data["steps"][n]
            step.update(status="waived", evidence_ids=[sid, "review"], reviews=[
                dict(team=step["handoff_to"][0], reviewer="Fixture", date=data["as_of"],
                     verdict="accept", record="review")
            ])
            case = ev.workflow.validate(data)["en"]
            q = n + ".2"
            self.assertIs(ev.archive_decision(data,case,sources,[sid],q,CLEAN),True)
            self.assertIsNone(ev.archive_decision(data,case,sources,[sid],q,{}))
            self.assertIsNone(ev.archive_decision(data,case,sources,["review"],q,CLEAN))
            self.assertIsNone(ev.archive_decision(data,case,sources,["protocol"],q,CLEAN))
            self.assertEqual(ev.assess(cable())["scores"]["steps"][n]["total"],4)

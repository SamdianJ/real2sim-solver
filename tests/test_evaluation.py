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
        "comparison_video": "https://example.org/videos/insertion.mp4", "evidence": [],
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

    def test_only_independent_review_requires_signoff(self):
        self.assertEqual([q for q,s in ev.CHECKS.items() if "expert_review" in s["kinds"]], ["01.3"])
        self.assertEqual(ev.CHECKS["01.3"]["kinds"], ["expert_review"])
        records = [
            dict(material(task_boundaries=CLEAN, expert_review=CLEAN,
                          operating_practice=dict(CLEAN, tested=2)), kind="protocol"),
            dict(material(parameter_units=CLEAN, response_observability=dict(CLEAN, violations=1)), kind="method"),
            dict(material(model_scope=CLEAN), kind="expert_review", reviewer="Operator", reviewed_on=cable()["as_of"]),
            dict(material(expert_review=CLEAN), kind="expert_review"),
        ]
        r = ev.assess(dict(cable(), evidence=records))
        self.assertEqual({q for q,f in r["findings"].items() if f["status"] == "pass"}, {"01.1","05.1"})
        self.assertEqual(r["findings"]["02.4"]["status"], "fail")
        self.assertEqual(r["scores"]["covered"], 3)

    def test_engineering_requires_linked_inputs(self):
        data = parse("cases/C10/workflow.json")
        case = ev.workflow.validate(data)["en"]
        sources = ev.workflow.references(data["evidence"])
        def recognized():
            return {metric for _, _, values in ev.engineering_records(data, case, sources) for metric in values}
        expected = {"task_boundaries", "operating_practice", "acceptance_boundaries", "load_paths",
                    "response_observability", "parameter_units", "parameter_confounding"}
        self.assertLessEqual(expected, recognized())
        data["steps"]["02"]["outputs"]["responses"][0]["channels"] = []
        self.assertNotIn("response_observability", recognized())
        data["steps"]["06"]["outputs"]["priors"][0]["evidence_ids"] = []
        self.assertNotIn("parameter_confounding", recognized())
        data["steps"]["01"]["evidence_ids"] = []
        self.assertNotIn("task_boundaries", recognized())
        data["steps"]["01"]["outputs"] = None
        self.assertFalse({"task_boundaries","operating_practice","acceptance_boundaries"} & recognized())

    def test_early_scope_does_not_require_an_implemented_rollout(self):
        data = parse("cases/C10/workflow.json")
        case = ev.workflow.validate(data)["en"]
        sources = ev.workflow.references(data["evidence"])
        data["steps"]["11"]["outputs"] = None
        metrics = {m for _, _, values in ev.engineering_records(data, case, sources) for m in values}
        self.assertLessEqual({"task_boundaries","operating_practice"}, metrics)
        self.assertNotIn("expert_review", metrics)
        for engine in case["engines"]:
            engine["status"] = "planned"
        metrics = {m for _, _, values in ev.engineering_records(data, case, sources) for m in values}
        self.assertLessEqual({"model_scope", "model_limits"}, metrics)
        self.assertNotIn("solver_coverage", metrics)

    def test_signed_record_requires_critical_rule_coverage(self):
        data = parse("cases/C10/workflow.json")
        first = data["steps"]["01"]
        first["reviews"] = [dict(team="ego", reviewer="Operator", record="signed",
                                 date=data["as_of"], verdict="accept")]
        data["evidence"].append(dict(data["evidence"][0], id="signed", kind="expert_review"))
        first["evidence_ids"].append("signed")
        sources = ev.workflow.references(data["evidence"])
        def claims():
            case = ev.workflow.validate(data)["en"]
            return [v for _, _, v in ev.engineering_records(data,case,sources) if "expert_review" in v]
        self.assertFalse(claims())
        for criterion in first["outputs"]["criteria"]:
            if criterion["kind"] != "observed":
                criterion["kind"] = "expert_confirmed"
                criterion["evidence_ids"].append("signed")
        self.assertIs(ev.judge("audit",claims()[0]["expert_review"]),True)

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

    def test_comparison_required_for_new_cases(self):
        validator = Draft202012Validator(ev.schema())
        doc = cable()
        doc.pop("comparison_video")
        self.assertFalse(validator.is_valid(doc))
        with self.assertRaises(ValidationError):
            ev.assess(dict(doc, mechanism_video="https://example.org/mechanism.mp4"))
        archived = parse("evaluations/C10.json")
        self.assertTrue(validator.is_valid(archived))
        archived.pop("comparison_video")
        self.assertFalse(validator.is_valid(archived))
        with self.assertRaises(ValidationError):
            ev.assess(archived)

    def test_gallery_video_contract(self):
        doc = cable()
        for key in ("comparison_video", "mechanism_video"):
            for value in ("", " ", None, 1, "https://example.org/watch?v=a.mp4", "//bad/file.mp4",
                          "http://example.org/a.mp4", "https://user@host/demo.mp4", "javascript:alert(1)",
                          "evidence/../secret.mp4", "evidence/missing.mp4", "assets/mark.svg"):
                with self.subTest(key=key, value=value), self.assertRaises((ValueError, ValidationError)):
                    ev.assess(doc | {key: value})
        with self.assertRaises(ValueError):
            ev.assess(dict(doc, mechanism_video=doc["comparison_video"]))
        both = dict(doc, mechanism_video="https://example.org/latch.webm?version=2")
        self.assertEqual(ev.assess(doc)["scores"], ev.assess(both)["scores"])
        self.assertEqual(ev.assess(both)["scores"]["covered"], 0)
        chapters = [{"start_s": 0, "label": "Align plug"}, {"start_s": 5, "label": "Latch"}]
        self.assertEqual(ev.assess(dict(doc, comparison_chapters=chapters))["scores"], ev.assess(doc)["scores"])
        for invalid in ([], chapters[::-1], [chapters[0], dict(chapters[1], start_s=0)], [{"start_s": -1, "label": "x"}]):
            with self.assertRaises((ValueError, ValidationError)):
                ev.assess(dict(doc, comparison_chapters=invalid))
        with self.assertRaises(ValidationError):
            ev.assess(dict(doc, mechanism_caption="Latch clicks"))

    def test_invalid_local_video_payload(self):
        from unittest.mock import patch
        with TemporaryDirectory() as folder, patch.object(ev, "ROOT", Path(folder)):
            film = Path(folder) / "evidence" / "demo.mp4"
            film.parent.mkdir()
            film.write_text("renaming a text file should not be sufficient")
            with self.assertRaises(ValueError):
                ev.assess(dict(cable(), comparison_video="evidence/demo.mp4"))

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
            for name in ("index.html", "case-RJ45.html"):
                page = BeautifulSoup(files[name], "html.parser")
                self.assertEqual(page.select_one(".case-film video")["src"], cable()["comparison_video"])
                self.assertFalse(page.select("[data-film-mode=mechanism]"))
                self.assertLess(files[name].index('class="case-film'), files[name].index('class="phase-stats'))
            item = dict(cable(), mechanism_video="https://example.org/latch.mp4")
            path.write_text(json.dumps(item))
            files = site_files(Path(folder))
            for name in ("index.html", "case-RJ45.html"):
                page = BeautifulSoup(files[name], "html.parser")
                self.assertEqual(page.select_one('[data-film-panel="mechanism"] video')["src"], item["mechanism_video"])
            self.assertEqual(json.loads(files["gallery.json"])["cases"][0]["comparison_video"], item["comparison_video"])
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
        self.assertEqual(r["diagnostics"], [])
        self.assertEqual(r["scores"]["covered"], 41)
        self.assertEqual([x["passed"] for x in r["scores"]["phases"].values()], [9,20,9])
        self.assertEqual(r["physical"], "inconclusive")
        self.assertIsNone(r["tier"])
        self.assertEqual(r["training"]["stops"], 5)
        self.assertEqual(r["training"]["steps"], 140800)
        for q in ("04.3","09.1","13.2"):
            self.assertEqual(r["findings"][q]["status"], "fail")
        for q in ("01.3","07.3","08.2","08.3","08.4","13.4","14.4"):
            self.assertEqual(r["findings"][q]["status"], "none")
        for q in ("01.1","01.2","01.4","02.1","02.2","02.3","02.4","03.1","03.3",
                  "04.1","04.4","05.1","05.3","05.4","06.1","06.3","07.1","07.2","07.4",
                  "08.1","09.2","10.2","10.3","10.4","11.2","11.3","11.4",
                  "12.1","12.2","12.3","12.4","13.1","13.3","14.1","14.2"):
            self.assertEqual(r["findings"][q]["status"], "pass", q)
        for extra in [dict(version="9"), dict(workflow_sha256="0"*64), dict(evidence=[])]:
            with self.assertRaises((ValueError, ValidationError)):
                ev.assess(doc | extra)

    def test_stone_missing_parameter_or_broken_binding(self):
        from stone_case import observations
        data = parse("cases/C10/workflow.json")
        case = ev.workflow.validate(data)["en"]
        sources = ev.workflow.references(data["evidence"])
        def metrics():
            return {metric for _, _, values in observations(sources, data, case) for metric in values}
        data["steps"]["06"]["outputs"]["priors"][0]["value"] = 10
        self.assertFalse({"prototype_parameters", "prior_sources"} & metrics())
        sources["model"]["sha256"] = "0" * 64
        self.assertFalse({"prototype_geometry", "visual_assets"} & metrics())
        self.assertIn("interventions", metrics())

    def test_observation_access_tracks_the_campaign_not_reset_drift(self):
        from stone_case import observations
        data = parse("cases/C10/workflow.json")
        case = ev.workflow.validate(data)["en"]
        sources = ev.workflow.references(data["evidence"])
        job = ev.workflow.references(data["steps"]["13"]["outputs"]["campaigns"])[data["candidate"]]
        def access():
            return [v["observation_access"] for _, _, v in observations(sources, data, case)
                    if "observation_access" in v]
        self.assertIs(ev.judge("audit", access()[0]), True)
        job["preset"] = "another-build"
        self.assertEqual(access(), [])

    def test_stone_report(self):
        from build_site import site_files
        files = site_files()
        item = next(i for i in json.loads(files["gallery.json"])["cases"] if i["id"] == "C10")
        report = BeautifulSoup(files[item["url"]], "html.parser")
        expected = ev.assess(parse("evaluations/C10.json"))
        self.assertEqual(item["scores"], expected["scores"])
        for page in (report, BeautifulSoup(files["index.html"], "html.parser")):
            film = page.select_one('#film-C10-comparison').find_parent(class_='case-film')
            clips = film.select("video")
            self.assertEqual([v["src"] for v in clips], ["evidence/video/packing.mp4", "evidence/stone/corner.mp4"])
            self.assertEqual([int(b["data-seek"]) for b in film.select("[data-seek]")], [0, 6, 14])
            self.assertTrue(film.select_one('[data-film-panel="mechanism"]').has_attr("hidden"))
        self.assertEqual(len(report.select(".evidence-row")), 56)
        for q, row in expected["findings"].items():
            evidence = report.find(id="q-" + q)
            self.assertIn(row["status"], evidence.select_one(".state")["class"])
            self.assertEqual(len(evidence.select(".cite")), len(row["evidence_ids"]))
        for n, result in item["scores"]["steps"].items():
            self.assertEqual(report.select_one(f"#score-{n} summary small").text, f"{result['passed']}/4")

    def test_gallery_films_stay_with_their_case(self):
        from build_site import site_files
        files = site_files()
        home = BeautifulSoup(files["index.html"], "html.parser")
        items = json.loads(files["gallery.json"])["cases"]
        self.assertEqual(home.select_one(".intro + section")["id"], "gallery")
        picks = home.select("#gallery .case-picker button")
        self.assertEqual(len(picks), len(items))
        self.assertEqual(len(home.select(".entry .case-film")), len(items))
        for pick, item in zip(picks, items, strict=True):
            cid = item["id"]
            with self.subTest(case=cid):
                card = home.find(id=pick["aria-controls"])
                self.assertEqual(card.select_one(".outline")["href"], item["url"])
                self.assertIn(item["task"], pick.get_text())
                if item["thumbnail"]:
                    self.assertEqual(pick.img["src"], item["thumbnail"])
                doc = parse(f"evaluations/{cid}.json")
                expected = [doc[k] for k in ("comparison_video", "mechanism_video") if k in doc]
                times = [b["start_s"] for b in doc.get("comparison_chapters", [])]
                detail = BeautifulSoup(files[item["url"]], "html.parser")
                for page in (home, detail):
                    panel = page.find_all(id=f"film-{cid}-comparison")
                    self.assertEqual(len(panel), 1)
                    film = panel[0].find_parent(class_="case-film")
                    self.assertEqual([v["src"] for v in film.select("video")], expected)
                    self.assertEqual([int(b["data-seek"]) for b in film.select("[data-seek]")], times)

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
        self.assertEqual(actual["scores"]["covered"],3)
        self.assertEqual(actual["findings"]["01.1"]["status"], "pass")
        self.assertEqual(actual["findings"]["01.3"]["status"], "none")

    def test_waiver_acceptance_can_use_a_receiving_team_protocol(self):
        data = parse("cases/C10/workflow.json")
        step = data["steps"]["08"]
        step.update(status="waived", evidence_ids=["cpu","protocol"], reviews=[
            dict(team=step["handoff_to"][0], reviewer="Receiver", date=data["as_of"],
                 verdict="accept", record="protocol")
        ])
        ev.workflow.validate(data)
        step["reviews"][0]["record"] = "form"
        with self.assertRaises(ValueError):
            ev.workflow.validate(data)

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

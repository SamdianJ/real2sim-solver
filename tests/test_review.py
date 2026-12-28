"""Round two is a dated assessment of the exact evidence behind round one."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bs4 import BeautifulSoup
from jsonschema import ValidationError

from test_evaluation import cable, material, CLEAN, ev
from build_site import site_files
from common import encode
import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "evaluations"
        self.folder.mkdir()
        self.doc = cable() | {"evidence": [material(success_replays=CLEAN)]}
        self.path = self.folder / "RJ45.json"
        self.path.write_text(encode(self.doc))
        self.review = review.draft(self.doc, ev.assess(self.doc), "2026-12-22")
        self.review["notes"] = {n: "Verified scope against the fixture protocol." for n in ev.RUBRIC["steps"]}
        self.review["checks"] = dict.fromkeys(ev.CHECKS, "confirm")
        self.change = dict(source="E1", locator="Table 2", reason="Reference lacks the required intermediate events.")

    def publish(self):
        path = self.root / "reviews/RJ45" / (self.review["reviewed_on"] + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(encode(self.review))
        return next(review.cases(self.folder))

    def test_attribution_is_not_review(self):
        item = next(review.cases(self.folder))
        self.assertEqual(item["attribution"], "third_party")
        self.assertIsNone(item["ai_review"])
        self.assertIn("Pending", site_files(self.folder)["case-RJ45.html"])

    def test_two_scores_and_independent_coverage(self):
        self.review["checks"]["11.2"] = self.change
        self.review["checks"]["11.3"] = self.change | {"measurement": CLEAN | {"violations": 2}}
        self.review["checks"]["11.4"] = self.change | {"measurement": CLEAN}
        item = self.publish()
        ai = item["ai_review"]
        self.assertEqual(item["scores"], ev.assess(self.doc)["scores"])
        self.assertEqual(item["scores"]["covered"], 1)
        self.assertEqual(ai["scores"]["covered"], 2)
        self.assertEqual([ai["changes"][q]["status"] for q in ("11.2","11.3","11.4")], ["none","fail","pass"])
        self.assertIsNone(item["tier"])
        files = site_files(self.folder)
        self.assertEqual(json.loads(files["gallery.json"])["cases"][0]["ai_review"], ai)
        page = BeautifulSoup(files["case-RJ45.html"], "html.parser")
        self.assertIn(self.change["reason"], page.find(id="q-11.2").text)
        self.assertEqual(len(page.select(".finding")), 14)

    def test_incomplete_reviews_and_invented_evidence(self):
        for change in ["pass", {"reason":"No evidence"}, self.change | {"source":"E99"},
                       self.change | {"measurement": CLEAN | {"tested":1}}]:
            self.review["checks"]["11.2"] = change
            with self.assertRaises((ValidationError, ValueError)):
                self.publish()
        self.review["checks"].pop("11.2")
        with self.assertRaises(ValidationError):
            self.publish()

    def test_no_signoff_or_manual_scores(self):
        self.review["checks"]["01.3"] = self.change | {"measurement": CLEAN}
        with self.assertRaises(ValueError):
            self.publish()
        self.review["checks"]["01.3"] = "confirm"
        self.review["scores"] = {"covered": 56}
        with self.assertRaises(ValidationError):
            self.publish()
        with self.assertRaises(ValidationError):
            ev.assess(self.doc | {"ai_review": self.review})

    def test_subtask_cannot_be_promoted_to_whole_task(self):
        item = ev.assess(ev.parse("evaluations/C10.json"))
        policy = dict(scope="full_task", episodes=64, success=59, invalid=0,
                      baseline_success=0, baseline_invalid=0, min_rate=0.9)
        self.assertTrue(ev.judge("policy", policy))
        record = self.review | {"version": item["version"], "id": item["id"]}
        record["checks"]["13.4"] = self.change | {"source": "subtask", "measurement": policy}
        with self.assertRaises(ValueError):
            review.evaluate(item, record)

    def test_history_and_evidence_revisions(self):
        self.review["reviewed_on"] = "2026-12-21"
        self.publish()
        self.review["reviewed_on"] = "2026-12-22"
        self.review["checks"]["11.2"] = self.change
        item = self.publish()
        self.assertEqual(len(item["review_history"]), 2)
        self.assertEqual(item["ai_review"]["scores"]["covered"], 0)
        self.path.write_text(encode(self.doc | {"scope":"Updated fixture"}))
        stale = next(review.cases(self.folder))
        self.assertIsNone(stale["ai_review"])
        self.assertEqual(len(stale["review_history"]), 2)

    def test_binding_and_dates(self):
        for key, value in [("id","T02"),("version","v0"),("rubric_version","0"),("reviewed_on","2026-12-20")]:
            old = self.review[key]
            self.review[key] = value
            with self.assertRaises((ValueError, ValidationError)):
                self.publish()
            self.review[key] = old

    def test_unfinished_batch_is_not_a_review(self):
        self.review = review.draft(self.doc, ev.assess(self.doc), "2026-12-22")
        with self.assertRaises(ValidationError):
            self.publish()

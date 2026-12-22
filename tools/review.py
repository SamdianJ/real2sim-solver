"""Prepare and verify weekly Codex reviews without rewriting submitted evidence."""
import argparse
from datetime import date
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from common import ROOT, digest, encode, parse
from evaluation import CHECKS, DATE, RUBRIC, archive_decision, assessments, judge, score
from schema_model import CASE_ID, TEXT
from validation import require
from workflow_model import obj, ref


def schema():
    change = obj(source=TEXT, locator=TEXT, reason=TEXT)
    change["properties"]["measurement"] = {"type": "object", "minProperties": 1}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:real2sim:ai-review:1.0.0",
        "$defs": {"decision": {"oneOf": [{"const": "confirm"}, change]}},
        **obj(id=CASE_ID, version=TEXT, rubric_version=TEXT, reviewer={"const": "Codex AI"},
              reviewed_on=DATE, baseline_sha256={"type": "string", "pattern": "^[a-f0-9]{64}$"},
              notes=obj(**dict.fromkeys(RUBRIC["steps"], TEXT)),
              checks=obj(**dict.fromkeys(CHECKS, ref("decision")))),
    }


VALIDATOR = Draft202012Validator(schema(), format_checker=FormatChecker())


def fingerprint(doc, item):
    content = json.dumps([doc, RUBRIC, item["findings"]], sort_keys=True, allow_nan=False)
    return digest(content.encode())


def draft(doc, item, day):
    return {**{k: doc[k] for k in ("id", "version", "rubric_version")},
            "baseline_sha256": fingerprint(doc, item), "reviewed_on": day, "reviewer": "Codex AI",
            "notes": dict.fromkeys(RUBRIC["steps"], ""), "checks": dict.fromkeys(CHECKS, None)}


def evaluate(item, record):
    require(record["version"] == item["version"] and record["rubric_version"] == RUBRIC["version"],
            "Review version does not match the submitted evidence")
    require(record["reviewed_on"] >= item["as_of"], "Review predates submission")
    changes = {}
    for q, decision in record["checks"].items():
        if decision == "confirm":
            continue
        sid, spec = decision["source"], CHECKS[q]
        require(sid in item["sources"], f"{q}: unknown source {sid}")
        status = "none"
        if "measurement" in decision:
            # AI may extract a missed measurement, never sign for an expert or override a pinned campaign.
            require(q != "01.3" and not (item["mode"] == "reproducible" and q in ("13.1","13.2","13.3")),
                    f"{q}: supply the signed record or training campaign in the submission")
            if item["mode"] == "reproducible":
                folder = ROOT / "cases" / item["id"]
                result = archive_decision(parse(folder / "workflow.json"), parse(folder / "case.en.json"),
                                          item["sources"], [sid], q, decision["measurement"])
            else:
                source = item["sources"][sid]
                require(source["kind"] in spec["kinds"], f"{q}: incompatible source {sid}")
                require(q != "14.4" or source.get("physics_url"), "14.4 needs a paired physics regression")
                result = judge(spec["rule"], decision["measurement"])
            require(result is not None, f"{q}: invalid or inconclusive measurement")
            status = "pass" if result else "fail"
        require(status != item["findings"][q]["status"], f"{q}: use confirm for unchanged checks")
        changes[q] = dict(decision, status=status)
    return {"scores": score(item["findings"] | changes), "changes": changes}


def cases(folder=ROOT / "evaluations"):
    """Only the latest review can apply. Keep older records available for inspection."""
    reviews = folder.parent / "reviews"
    for item in assessments(folder):
        cid = item["id"]
        binding = fingerprint(parse(folder / f"{cid}.json"), item)
        history = []
        item.update(ai_review=None, review_history=history)
        for path in sorted((reviews / cid).glob("*.json")):
            record = parse(path)
            VALIDATOR.validate(record)
            day = record["reviewed_on"]
            require(path.stem == day and record["id"] == cid, f"Review path mismatch: {path}")
            current = record["baseline_sha256"] == binding
            history.append(dict(reviewed_on=day, path=f"reviews/{cid}/{path.name}", matches=current))
        if history and history[-1]["matches"]:
            item["ai_review"] = dict(**history[-1], reviewer=record["reviewer"], **evaluate(item, record))
            item["ai_notes"] = record["notes"]
        yield item


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--date", type=date.fromisoformat, default=date.today())
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--prepare", type=Path, help="Write blank, non-publishable drafts outside reviews/")
    mode.add_argument("--check", action="store_true", help="Require a current review for every case on this date")
    args = cli.parse_args()
    day = args.date.isoformat()
    missing = []
    for item in cases():
        cid, ai = item["id"], item["ai_review"]
        if args.prepare:
            dest = args.prepare.resolve() / cid / f"{day}.json"
            require(not dest.is_relative_to(ROOT / "reviews"), "Keep drafts outside reviews/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            doc = parse(f"evaluations/{cid}.json")
            with dest.open("x", encoding="utf-8") as out:
                out.write(encode(draft(doc, item, day)))
        if not ai or ai["reviewed_on"] != day:
            missing.append(cid)
        print(cid, item["version"], ai["reviewed_on"] if ai else "pending",
              ", ".join(ai["changes"]) if ai else "")
    if args.check:
        require(not missing, f"Missing or stale AI reviews for {day}: {missing}")

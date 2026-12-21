"""Evidence-linked assessments. Neither scores nor release decisions are inputs."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

from common import REPO, ROOT, encode, parse
from schema_model import CASE_ID, TEXT
from validation import require
import workflow
from workflow_model import STEPS, array, enum, obj, ref

RUBRIC = parse("schema/rubric.json")
STATES = RUBRIC["states"]
QUESTIONS = {k: q for row in RUBRIC["steps"].values() for k, q in row["questions"].items()}
KINDS = workflow.schema()["$defs"]["source"]["properties"]["kind"]["enum"]
require(list(QUESTIONS) == [f"{s}.{j}" for s in STEPS for j in range(1, 5)], "rubric IDs")
require([s for phase in RUBRIC["phases"].values() for s in phase] == list(STEPS), "phase order")


def schema():
    key = {"type": "string", "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_.-]*$"}
    url = {"type": "string", "pattern": r"^https://[^\s/@?#\\]+(?:[/?#][^\s\\]*)?$", "format": "uri"}
    answer = obj(status=enum(*STATES), reason={"type": "string"}, action={"type": "string"},
                 evidence_ids=array(key))
    answer["allOf"] = [
        {"if": {"properties": {"status": enum(*states)}}, "then": {"properties": rules}}
        for states, rules in [
            (["pass", "fail"], {"evidence_ids": {"minItems": 1}}),
            (["pass", "fail", "missing"], {"reason": TEXT}),
            (["fail", "missing"], {"action": TEXT}),
        ]
    ]
    record = obj(
        id=CASE_ID, title=TEXT, source=url, version=TEXT, task=TEXT, mechanisms=array(TEXT, 1),
        solvers=array(TEXT, 1), scope=TEXT, assessor=TEXT, as_of={"type": "string", "format": "date"},
        attribution=enum("self", "third_party"), mode=enum("public", "reproducible"),
        rubric_version={"const": RUBRIC["version"]}, answers=obj(**{q: ref("answer") for q in QUESTIONS}),
    )
    record["properties"].update(
        sources=array(obj(id=key, kind=enum(*KINDS), url=url, locator=TEXT), 1),
        workflow_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:real2sim:evaluation:" + RUBRIC["version"], "$defs": {"answer": answer},
        **record,
        "oneOf": [
            {"properties": {"mode": {"const": mode}}, "required": [key], "not": {"required": [other]}}
            for mode, key, other in [("public", "sources", "workflow_sha256"),
                                      ("reproducible", "workflow_sha256", "sources")]
        ],
    }


def score(answers):
    def summary(ids):
        points = sum(STATES[answers[k]["status"]]["points"] for k in ids)
        return {"passed": points, "total": len(ids), "percent": round(100 * points / len(ids), 1)}

    rows = RUBRIC["steps"]
    return {
        "steps": {n: summary(row["questions"]) for n, row in rows.items()},
        "phases": {name: summary([q for n in group for q in rows[n]["questions"]])
                   for name, group in RUBRIC["phases"].items()},
        "covered": sum(STATES[row["status"]]["covered"] for row in answers.values()),
        "total": len(QUESTIONS),
    }


def rollout(data):
    """Use the existing tier predicates, preserving unknowns and failed launches."""
    outputs = data["steps"]["13"]["outputs"] or {}
    job = workflow.references(outputs.get("campaigns", [])).get(data["candidate"])
    if not job:
        return {}, None, None
    grades = workflow.grade(job, data["target"])
    groups = {
        "13.1": ("updates",),
        "13.2": ("interruptions", "recovery", "invalid_used", "memory"),
        "13.3": ("worlds", "steps", "seeds", "randomization"),
    }
    results = {}
    for q, keys in groups.items():
        flags = [grades[k] for k in keys]
        results[q] = "fail" if False in flags else "missing" if None in flags else "pass"
    return results, workflow.metrics(job), workflow.highest(job)


def check_proof(answers, sources, data=None):
    for q, a in answers.items():
        proof = set(a["evidence_ids"])
        require(proof <= sources.keys(), f"{q} unknown source")
        kinds = {sources[k]["kind"] for k in proof}
        if a["status"] not in ("pass", "fail"):
            continue
        required = QUESTIONS[q].get("kind")
        step = q[:2]
        # Only workflow.validate can authorize an alternative route. Each finding
        # still needs its own supporting evidence on the accepted waiver.
        if data and data["steps"][step]["status"] == "waived":
            row = data["steps"][step]
            require(proof <= set(row["evidence_ids"]), f"{q} outside accepted waiver")
            require(kinds & ({"simulation_result", "measurement"} if step == "08" else {"benchmark"}),
                    f"{q} unsupported waiver")
            if step == "08":
                continue
        require(not required or required in kinds, f"{q} needs {required}")
        if not data:
            continue
        outputs = data["steps"][step]["outputs"] or {}
        if q == "13.4":
            trials = [e for e in outputs.get("evaluations", [])
                      if e["scope"] == "full_task" and proof.intersection(e["evidence_ids"])]
            require(trials, "full-task policy evidence required")
            if a["status"] == "pass":
                require(any(any(r["role"] == "baseline" for r in e["results"])
                            and any(r["role"] == "policy" and r["success"] > 0 for r in e["results"])
                            for e in trials), "full-task success and baseline required")
        if a["status"] != "pass":
            continue
        if q == "01.3":
            require(any(r["verdict"] == "accept" and r["record"] in proof
                        for r in data["steps"][step]["reviews"]), "missing expert acceptance")
        if q in ("08.3", "08.4"):
            estimates = outputs.get("estimates", [])
            require(estimates and all(proof.intersection(e["evidence_ids"]) for e in estimates),
                    f"{q} missing estimates")
            if q == "08.4":
                require(all(e["holdout_error"] <= e["max_error"] for e in estimates), "holdout failure")
        if q == "14.4":
            require("simulation_result" in kinds, "physics regression missing")


def assess(doc):
    Draft202012Validator(schema(), format_checker=FormatChecker()).validate(doc)
    answers = doc["answers"]
    result = dict(doc, physical="unverified", tier=None, dimensions={}, training=None,
                  thumbnail=None, waivers={})
    data = None
    if doc["mode"] == "public":
        sources = workflow.references(doc["sources"])
    else:
        cid = doc["id"]
        path = ROOT / "cases" / cid / "workflow.json"
        require(workflow.hash_file(path) == doc["workflow_sha256"], "stale workflow binding")
        data = parse(path)
        case = workflow.validate(data)["en"]
        require(case["id"] == cid and case["version"] == doc["version"], "wrong case binding")
        require(data["as_of"] <= doc["as_of"], "assessment predates evidence")
        sources = {e["id"]: dict(e, url=REPO + "/blob/main/" + e["path"], locator=e["label"]["en"])
                   for e in data["evidence"]}
        result["waivers"] = {n: row["reviews"] for n, row in data["steps"].items()
                             if row["status"] == "waived"}
        computed, metrics, tier = rollout(data)
        for q in ("13.1", "13.2", "13.3"):
            a = answers[q]
            if computed:
                require(a["status"] == computed[q], f"{q} differs from candidate data")
                job = workflow.references(data["steps"]["13"]["outputs"]["campaigns"])[data["candidate"]]
                require(any(sid in job["evidence_ids"] and sources.get(sid, {}).get("kind") == "rl_result"
                            for sid in a["evidence_ids"]), f"{q} wrong campaign")
            else:
                require(a["status"] in ("pending", "missing"), f"{q} no campaign")
        if data["steps"]["08"]["status"] != "waived" and not case["status"]["real_samples"]:
            require(all(answers[q]["status"] in ("pending", "missing")
                        for q in ("08.2", "08.3", "08.4")), "no physical samples")
        result.update(physical=case["status"]["physical_validation"], dimensions=data["dimensions"],
                      training=metrics, tier=tier, candidate=data["candidate"], target=data["target"],
                      evaluations=(data["steps"]["13"]["outputs"] or {}).get("evaluations", []),
                      thumbnail=case["video"]["thumbnail"] if case["video"] else None)
    for link in [doc["source"], *(s["url"] for s in sources.values())]:
        u = urlsplit(link)
        require(u.hostname and u.username is None and u.scheme == "https"
                and (u.port is None or u.port > 0), "invalid source")
    check_proof(answers, sources, data)
    result.update(sources=sources, scores=score(answers))
    return result


def assessments(folder):
    for path in sorted(folder.glob("*.json")):
        doc = parse(path)
        require(path.stem == doc["id"], f"wrong evaluation filename {path}")
        yield assess(doc)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record", type=Path, help="Assessment JSON to validate and score")
    args = cli.parse_args()
    print(encode(assess(parse(args.record.resolve()))["scores"]))

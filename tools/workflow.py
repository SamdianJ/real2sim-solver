"""Scaffold, check and render the optional 14-step companion to a bilingual case."""

import argparse
import hashlib
import json
import math
import re
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from workflow_model import DIMENSIONS, LANGS, LEVELS, STEPS, VERSION, bi, schema

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "schema/workflow.schema.json"


def require(value, detail):
    if not value:
        raise ValueError(detail)


def read(path):
    def unique(items):
        data = dict(items)
        require(len(data) == len(items), f"duplicate JSON key in {path.name}")
        return data

    def reject_number(value):
        raise ValueError(f"nonfinite value {value} in {path.name}")

    return json.loads(
        path.read_text("utf-8"), object_pairs_hook=unique, parse_constant=reject_number
    )


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def hash_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def references(items):
    out = {x["id"]: x for x in items}
    require(len(items) == len(out), "duplicate IDs")
    return out


def editions(cid, root=ROOT):
    require(re.fullmatch("[A-Z][A-Z0-9-]*[0-9]", cid), "case ID")
    pair = {}
    binding = {"id": cid}
    for lang in LANGS:
        path = root / f"cases/{cid}/case.{lang}.json"
        data = read(path)
        require(
            data["id"] == cid and data["language"] == lang, f"wrong case edition {path}"
        )
        require(
            binding.setdefault("version", data["version"]) == data["version"],
            "case versions differ",
        )
        binding[lang] = hash_file(path)
        pair[lang] = data
    return binding, pair


def scaffold(cid, day, root=ROOT):
    binding, _ = editions(cid, root)
    return {
        "workflow_version": VERSION,
        "case": binding,
        "as_of": day,
        "target": "L1",
        "candidate": None,
        "intended_use": bi(
            "待定义使用场景和交付边界。", "Intended use and delivery scope pending."
        ),
        "evidence": [],
        "steps": {
            k: {
                "owner": v["owner"],
                "consult": v["consult"],
                "handoff_to": v["to"],
                "status": "pending",
                "outputs": None,
                "evidence_ids": [],
                "gap": None,
                "next_action": None,
                "reviews": [],
            }
            for k, v in STEPS.items()
        },
        "dimensions": {
            k: {
                "status": "pending",
                "assessment": bi("待评估", "Pending"),
                "evidence_ids": [],
            }
            for k in DIMENSIONS
        },
        "priorities": [],
    }


def metrics(campaign):
    """Count complete runs only. Aborts never disappear from denominators."""
    runs = campaign["runs"]
    completed = [r for r in runs if r["outcome"] == "complete"]
    transitions = sum(r["completed_steps"] for r in completed)
    recovered = [r["recovered_steps"] for r in completed]
    known = len(runs) == len(completed) and transitions and None not in recovered
    return {
        "attempts": len(runs),
        "finished": len(completed),
        "stops": len(runs) - len(completed),
        "seeds": len({r["seed"] for r in completed}),
        "steps": transitions,
        "longest": max((r["completed_steps"] for r in completed), default=0),
        "updates": sum(r["completed_updates"] for r in completed),
        "recovered": sum(recovered) if known else None,
        "rate": sum(recovered) / transitions if known else None,
    }


def grade(campaign, level):
    """Three outcomes per check. None means unknown. A missing check never passes."""
    m = metrics(campaign)
    q = LEVELS[level]
    dr = {"none": 0, "basic": 1, "full": 2}
    invalid = campaign["invalid_used"]
    randomization = campaign["randomization"]
    randomization_ok = True
    if q["randomization"] != "optional":
        randomization_ok = (
            None
            if randomization == "unknown"
            else dr[randomization] >= dr[q["randomization"]]
        )
    return {
        "worlds": campaign["worlds"] >= q["worlds"],
        "steps": m["steps"] >= q["steps"],
        "seeds": m["seeds"] >= q["seeds"],
        "interruptions": m["stops"] == q["interruptions"],
        "recovery": None if m["rate"] is None else m["rate"] < q["recovery_lt"],
        "invalid_used": None if invalid is None else invalid == q["invalid_used"],
        "memory": campaign["memory_stable"],
        "updates": campaign["updates_verified"] if m["updates"] > 0 else False,
        "randomization": randomization_ok,
    }


def qualified(campaign, level):
    return all(flag is True for flag in grade(campaign, level).values())


def highest(campaign):
    return next((k for k in reversed(LEVELS) if qualified(campaign, k)), None)


def check_campaigns(record, items, sources):
    index = references(items)
    require(
        record["candidate"] is None or record["candidate"] in index,
        "unknown delivery candidate",
    )
    seen = set()
    for c in items:
        evidence = c["evidence_ids"]
        require(
            set(evidence) <= sources.keys()
            and any(sources[k]["kind"] == "rl_result" for k in evidence),
            "training claims require RL evidence",
        )
        for r in c["runs"]:
            require(r["id"] not in seen, "duplicate launch")
            seen.add(r["id"])
            if r["outcome"] == "complete":
                require(
                    r["completed_steps"] > 0 and r["completed_updates"] > 0,
                    "empty training run",
                )
                if r["recovered_steps"] is not None:
                    require(
                        r["recovered_steps"] <= r["completed_steps"],
                        "recovery count > steps",
                    )
            else:
                require(
                    not r["completed_steps"]
                    and not r["completed_updates"]
                    and r["recovered_steps"] is None,
                    "never pool partial runs into completed-step totals",
                )
    chosen = index.get(record["candidate"])
    if (
        record["steps"]["13"]["status"] == "met"
        or record["dimensions"]["rl"]["status"] == "met"
    ):
        require(
            chosen and qualified(chosen, record["target"]),
            "unqualified target configuration",
        )


def validate(data, root=ROOT):
    contract = read(root / "schema/workflow.schema.json")
    require(contract == schema(), "workflow schema and implementation differ")
    Draft202012Validator(contract, format_checker=FormatChecker()).validate(data)
    binding, pair = editions(data["case"]["id"], root)
    require(binding == data["case"], "pinned case version or digest changed")
    sources = references(data["evidence"])
    for s in sources.values():
        p = (root / s["path"]).resolve()
        require(
            p.is_relative_to(root.resolve()) and ".." not in Path(s["path"]).parts,
            "evidence path outside repository",
        )
        require(
            p.is_file() and hash_file(p) == s["sha256"],
            "missing or changed evidence " + s["id"],
        )

    def kinds(row):
        refs = set(row["evidence_ids"])
        require(refs <= sources.keys(), f"missing evidence {refs - sources.keys()}")
        return {sources[k]["kind"] for k in refs}

    def outputs(number):
        return data["steps"][number]["outputs"] or {}

    for n, row in data["steps"].items():
        proof = kinds(row)
        role = row["owner"]
        require(
            role not in row["consult"] and role not in row["handoff_to"],
            f"{n} self handoff",
        )
        for lang, case in pair.items():
            for link in STEPS[n]["case_fields"]:
                loc = case
                for key in link.split("."):
                    require(key in loc, f"{n} unknown {lang} case field {link}")
                    loc = loc[key]
        for decision in row["reviews"]:
            kind = sources.get(decision["record"], {}).get("kind")
            receiver_protocol = (
                row["status"] == "waived" and kind == "protocol"
                and decision["record"] in row["evidence_ids"]
                and decision["team"] in row["handoff_to"]
            )
            require(kind == "expert_review" or receiver_protocol, "a method or simulation cannot sign a review")
            require(decision["date"] <= data["as_of"], "future signoff")
        if row["status"] == "waived":
            require(
                proof.intersection({"simulation_result", "measurement"})
                if n == "08"
                else "benchmark" in proof,
                "waiver without relevant evidence",
            )
            require(
                any(
                    r["team"] in row["handoff_to"] and r["verdict"] == "accept"
                    for r in row["reviews"]
                ),
                "waiver requires documented receiver acceptance",
            )
        if row["status"] == "met":
            if n == "01":
                require(
                    any(r["verdict"] == "accept" for r in row["reviews"]),
                    "operating criteria missing review",
                )
            if n == "08":
                require(
                    "measurement" in proof and pair["zh"]["status"]["real_samples"] > 0,
                    "no experimental identification without physical samples",
                )
            if n in {"07", "11"}:
                require(
                    "simulation_result" in proof, "missing simulation results for " + n
                )
            if n == "12":
                require(
                    "code" in proof
                    and proof.intersection({"simulation_result", "rl_result"}),
                    "a tested interface requires both code and results",
                )
            if n == "14":
                require(
                    "benchmark" in proof
                    and "simulation_result" in proof
                    and "rl_result" in proof,
                    "baking requires matched speed, physics and learner checks",
                )

    for dimension, row in data["dimensions"].items():
        proof = kinds(row)
        if row["status"] != "pending":
            require(proof, "assessment without evidence")
        if row["status"] == "met" and dimension == "calibration":
            require(
                "measurement" in proof and pair["zh"]["status"]["real_samples"] > 0,
                "measurement-based calibration unsupported",
            )
        if row["status"] == "met" and dimension == "physics":
            require(
                pair["zh"]["status"]["physical_validation"] == "confirmed"
                and "measurement" in proof,
                "physical confirmation unsupported",
            )

    criteria = references(outputs("01").get("criteria", []))
    for criterion in criteria.values():
        proof = kinds(criterion)
        if criterion["kind"] == "expert_confirmed":
            require(
                "expert_review" in proof
                and any(
                    d["verdict"] == "accept"
                    and d["record"] in criterion["evidence_ids"]
                    for d in data["steps"]["01"]["reviews"]
                ),
                "criterion lacks expert confirmation",
            )
        if data["steps"]["01"]["status"] == "met":
            require(criterion["kind"] != "open", "operating criterion unresolved")
    responses = outputs("02").get("responses", [])
    response_index = references(responses)
    for response in responses:
        kinds(response)
        require(set(response["criterion_ids"]) <= criteria.keys(), "unknown criterion")
    for case in pair.values():
        for category in ["entities", "stages", "calibration", "channels"]:
            valid = {
                i["key" if category == "channels" else "id"] for i in case[category]
            }
            mapped = {k for r in responses for k in r[category]}
            require(mapped <= valid, f"bad {category} reference {mapped - valid}")
            if data["steps"]["02"]["status"] == "met" and category in (
                "stages",
                "calibration",
            ):
                require(mapped == valid, f"uncovered {category} {valid - mapped}")
    budget = outputs("03").get("budget")
    if budget:
        require(
            math.isclose(
                budget["control_hz"] * budget["dt_ms"] * budget["substeps"],
                1000,
                rel_tol=1e-6,
            ),
            "inconsistent physics clock",
        )
        if data["steps"]["03"]["status"] == "met":
            require(
                any(
                    budget[k] is not None
                    for k in ("min_rtf", "min_train_steps_per_s", "deadline_ms")
                ),
                "missing performance budget",
            )
    priors = outputs("06").get("priors", [])
    prior_index = references(priors)
    valid_ids = {r["id"] for r in pair["zh"]["calibration"]}
    used_ids = {r["calibration_id"] for r in priors}
    require(used_ids <= valid_ids, "unknown calibration group")
    if data["steps"]["07"]["status"] == "met":
        require(
            used_ids == valid_ids and responses,
            "prototype missing response or parameter groups",
        )
    if data["steps"]["06"]["status"] == "met":
        require(used_ids == valid_ids, "uncovered calibration groups")
    for prior in priors:
        proof = kinds(prior)
        if prior["kind"] == "measured":
            require("measurement" in proof, "measured prior lacks measurement")
        lo, hi, nominal = prior["lower"], prior["upper"], prior["value"]
        require(nominal is None or math.isfinite(nominal), "invalid nominal value")
        require(
            (lo is None and hi is None)
            or (
                lo is not None
                and hi is not None
                and math.isfinite(lo)
                and math.isfinite(hi)
                and lo <= hi
                and (nominal is None or lo <= nominal <= hi)
                and prior["range_basis"] is not None
            ),
            "invalid or unjustified range",
        )
        if data["steps"]["06"]["status"] == "met":
            require(
                prior["range_basis"] is not None, "no reviewed basis for uncertainty"
            )
    estimates = outputs("08").get("estimates", [])
    if data["steps"]["08"]["status"] == "met":
        require(estimates, "no fitted estimates")
    channels = {r["key"] for r in pair["zh"]["channels"]}
    for est in estimates:
        require("measurement" in kinds(est), "estimate requires measured evidence")
        require(
            est["prior_id"] in prior_index and est["channel"] in channels,
            "unknown estimate parameter or channel",
        )
        require(
            not set(est["fit_ids"]).intersection(est["holdout_ids"]),
            "calibration holdout leakage",
        )
        require(
            est["lower"] <= est["estimate"] <= est["upper"], "estimate outside interval"
        )
        if data["steps"]["08"]["status"] == "met":
            require(
                est["holdout_error"] <= est["max_error"], "holdout error exceeds limit"
            )
    drives = references(outputs("11").get("drives", []))
    for drive in drives.values():
        require("simulation_result" in kinds(drive), "no drive evidence")
        require(
            set(drive["response_ids"]) <= response_index.keys(),
            "unknown drive response",
        )
    if data["steps"]["11"]["status"] == "met":
        require(
            {r["target"] for r in drives.values()} == {"success", "failure"},
            "include success and failure controls",
        )
    evaluations = references(outputs("13").get("evaluations", []))
    for ev in evaluations.values():
        require("rl_result" in kinds(ev), "policy evaluation lacks RL evidence")
        results = references(ev["results"])
        require(
            any(r["role"] == "policy" for r in results.values()),
            "evaluation missing policy",
        )
        for r in results.values():
            require(
                r["success"] + r["invalid"] <= r["episodes"],
                "invalid episode accounting",
            )
    if data["dimensions"]["rl"]["status"] == "met":
        require(
            any(
                ev["scope"] == "full_task"
                and any(r["role"] == "baseline" for r in ev["results"])
                for ev in evaluations.values()
            ),
            "whole-task policy and baseline missing",
        )
    check_campaigns(data, outputs("13").get("campaigns", []), sources)
    return pair


def generate(data, root=ROOT, *, views=False):
    from workflow_report import render, review_page

    pair = validate(data, root)
    path = root / "cases" / data["case"]["id"]
    jobs = (data["steps"]["13"]["outputs"] or {}).get("campaigns", [])
    stats = {
        c["id"]: {
            "counts": metrics(c),
            "highest": highest(c),
            "grade": grade(c, data["target"]),
        }
        for c in jobs
    }
    files = {}
    for lang in LANGS:
        sections = {} if views else None
        files[path / f"ACCEPTANCE.{lang}.md"] = render(
            data, pair[lang], lang, stats, sections
        )
        if views:
            files[path / f"REVIEW.{lang}.html"] = review_page(
                data, pair[lang], lang, sections
            )
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser(
        "init", help="create a pending workflow for an existing bilingual case"
    )
    init.add_argument("case_id")
    init.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    check = sub.add_parser("check", help="check evidence and compare generated reports")
    check.add_argument("case_id", nargs="?")
    sub.add_parser(
        "render", help="regenerate bilingual acceptance reports and team review pages"
    ).add_argument("case_id")
    sub.add_parser("schema", help="regenerate the shared workflow schema")
    args = parser.parse_args()
    contract = schema()
    Draft202012Validator.check_schema(contract)
    if args.command == "schema":
        CONTRACT.write_text(encode(contract), encoding="utf-8")
        return
    require(read(CONTRACT) == contract, "run python tools/workflow.py schema")
    cid = args.case_id
    if cid is not None:
        require(re.fullmatch("[A-Z][A-Z0-9-]*[0-9]", cid), "invalid case ID")
    if args.command == "init":
        doc = scaffold(cid, args.as_of.isoformat())
        validate(doc)
        path = ROOT / f"cases/{cid}/workflow.json"
        with path.open("x", encoding="utf-8") as f:
            f.write(encode(doc))
        print(path.relative_to(ROOT))
        return
    paths = (
        [ROOT / f"cases/{cid}/workflow.json"]
        if cid
        else sorted((ROOT / "cases").glob("*/workflow.json"))
    )
    require(paths, "no workflow records")
    for path in paths:
        data = read(path)
        require(
            data["case"]["id"] == path.parent.name, "record belongs to another case"
        )
        reports = generate(data, views=True)
        for dest, body in reports.items():
            if args.command == "render":
                dest.write_text(body, encoding="utf-8")
            else:
                require(
                    dest.is_file() and dest.read_text("utf-8") == body,
                    f"stale report {dest.name}",
                )
        print(
            f"OK  {path.parent.name} / 14 steps / {len(data['evidence'])} evidence files / 2 reports / 2 review pages"
        )


if __name__ == "__main__":
    main()

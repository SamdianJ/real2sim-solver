"""Turn submitted observations into findings. No submission contains grades."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

from common import REPO, ROOT, encode, parse
from schema_model import CASE_ID, TEXT
from supplements import supplement
from validation import require
import workflow
from workflow_model import LEVELS, STEPS, array, enum, obj, ref

RUBRIC = parse("schema/rubric.json")
STATES = RUBRIC["states"]
CHECKS = {k: v for s in RUBRIC["steps"].values() for k, v in s["requirements"].items()}
METRICS = {v["metric"]: k for k, v in CHECKS.items()}
KINDS = sorted({kind for check in CHECKS.values() for kind in check["kinds"]})
require(list(CHECKS) == [f"{s}.{j}" for s in STEPS for j in range(1, 5)] and len(METRICS) == 56,
        "duplicate or missing evidence rule")
require([s for phase in RUBRIC["phases"].values() for s in phase] == list(STEPS), "phase order")

URL = {"type": "string", "pattern": r"^https://[^\s/@?#\\]+(?:[/?#][^\s\\]*)?$"}
VIDEO = {
    "type": "string",
    "pattern": (r"^(?:https://[^\s/@?#\\]+/[^\s?#\\]+\.(?:[mM][pP]4|[wW][eE][bB][mM])(?:\?[^\s#\\]+)?"
                r"|evidence/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:mp4|webm))$"),
}
DATE = {"type": "string", "format": "date"}
LIMIT = 2**53 - 1
TYPES = {
    "positive": {"type": "integer", "minimum": 1, "maximum": LIMIT},
    "count": {"type": "integer", "minimum": 0, "maximum": LIMIT},
    "number": {"type": "number", "minimum": -LIMIT, "maximum": LIMIT},
    "rate": {"type": "number", "exclusiveMinimum": 0, "maximum": LIMIT},
    "fraction": {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
    "text": TEXT, "full_task": {"const": "full_task"},
}


def measurement_schema(rule):
    fields = RUBRIC["rules"][rule]["fields"]
    contract = obj(**{k: TYPES[t] for k, t in fields.items()})
    if rule == "stability":
        # A measured interruption violates the gate even without a memory trace.
        contract["required"] = ["attempts", "stops"]
    return contract


def schema():
    artifact = obj(kind=enum(*KINDS), configuration=TEXT, version=TEXT, url=URL, locator=TEXT,
                   protocol=URL, measurements={
                       "type": "object", "minProperties": 1, "additionalProperties": False,
                       "properties": {c["metric"]: ref(c["rule"]) for c in CHECKS.values()},
                   })
    artifact["properties"].update(reviewer=TEXT, reviewed_on=DATE, physics_url=URL)
    artifact["allOf"] = [
        {"if": {"properties": {"kind": {"const": "expert_review"}}},
         "then": {"required": ["reviewer", "reviewed_on"]}},
        {"if": {"properties": {"measurements": {"required": ["expert_review"]}}},
         "then": {"properties": {"kind": {"const": "expert_review"}}}},
        {"if": {"properties": {"measurements": {"required": ["release_regression"]}}},
         "then": {"required": ["physics_url"]}},
    ]
    record = obj(
        id=CASE_ID, title=TEXT, source=URL, version=TEXT, task=TEXT, mechanisms=array(TEXT, 1),
        solvers=array(TEXT, 1), scope=TEXT, assessor=TEXT, as_of=DATE,
        attribution=enum("self", "third_party"), mode=enum("public", "reproducible"),
        rubric_version={"const": RUBRIC["version"]}, comparison_video=VIDEO,
    )
    record["properties"].update(
        mechanism_video=VIDEO, comparison_caption=TEXT, mechanism_caption=TEXT,
        comparison_chapters=array(obj(start_s=TYPES["count"], label=TEXT), 1),
        evidence={"type": "array", "items": ref("artifact")},
        workflow_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:real2sim:evaluation:2.2.0",
        "$defs": {"artifact": artifact, **{r: measurement_schema(r) for r in RUBRIC["rules"]}},
        **record,
        "dependentRequired": {"mechanism_caption": ["mechanism_video"]},
        "if": {"properties": {"mode": {"const": "public"}}},
        "then": {"not": {"required": ["workflow_sha256"]}},
        "else": {"required": ["workflow_sha256"], "not": {"required": ["evidence"]}},
    }


def score(findings):
    def summary(ids):
        points = sum(STATES[findings[k]["status"]]["points"] for k in ids)
        return {"passed": points, "total": len(ids), "percent": round(100 * points / len(ids), 1)}

    rows = RUBRIC["steps"]
    return {
        "steps": {n: summary(row["requirements"]) for n, row in rows.items()},
        "phases": {name: summary([q for n in group for q in rows[n]["requirements"]])
                   for name, group in RUBRIC["phases"].items()},
        "covered": sum(STATES[row["status"]]["covered"] for row in findings.values()),
        "total": len(CHECKS),
    }


VALIDATORS = {k: Draft202012Validator(measurement_schema(k)) for k in RUBRIC["rules"]}
LINK = Draft202012Validator(URL)


def https(value):
    if not LINK.is_valid(value):
        return False
    try:
        u = urlsplit(value)
        return bool(u.hostname and u.username is None and u.port != 0)
    except ValueError:
        return False


def judge(rule, m):
    """True and False require decisive observations. None never earns credit."""
    if not VALIDATORS[rule].is_valid(m):
        return None
    limits = LEVELS["L1"]
    if rule == "audit":
        if not m["violations"] <= m["tested"] <= m["planned"]:
            return None
        if m["violations"]:
            return False
        return True if m["tested"] == m["planned"] else None
    if rule == "range" and m["min"] <= m["max"]:
        return m["min"] <= m["value"] <= m["max"]
    if rule == "speed":
        return m["candidate_per_s"] > m["baseline_per_s"]
    if rule == "updates" and m["verified_updates"] <= m["updates"]:
        return m["updates"] > 0 and m["verified_updates"] == m["updates"]
    if rule == "scale":
        return all(m[k] >= limits[k] for k in ("worlds", "steps", "seeds"))
    if rule == "stability":
        if m["stops"] > m["attempts"] or m.get("recovered", 0) > m.get("steps", LIMIT):
            return None
        if m["stops"] or m.get("invalid_used") or m.get("memory_growth_mib", 0) > 0:
            return False
        if "steps" in m and "recovered" in m and m["recovered"] / m["steps"] >= limits["recovery_lt"]:
            return False
        if set(m) == RUBRIC["rules"][rule]["fields"].keys():
            return True
    if rule == "policy":
        if max(m["success"] + m["invalid"], m["baseline_success"] + m["baseline_invalid"]) <= m["episodes"]:
            return m["success"] > m["baseline_success"] and m["success"] / m["episodes"] >= m["min_rate"]
    return None


def public_records(doc, sources, warnings):
    items = doc.get("evidence", [])
    if not isinstance(items, list):
        warnings.append("Expected a list of evidence records.")
        return
    header = schema()["$defs"]["artifact"]
    header.pop("allOf")
    header["properties"]["measurements"] = {"type": "object", "minProperties": 1}
    validator = Draft202012Validator(header, format_checker=FormatChecker())
    for i, item in enumerate(items, 1):
        sid = f"E{i}"
        if (not validator.is_valid(item) or item["version"] != doc["version"]
                or not https(item["url"]) or not https(item["protocol"])
                or ("physics_url" in item and not https(item["physics_url"]))
                or (item["kind"] == "expert_review" and
                    (not item.get("reviewer") or item.get("reviewed_on", "~") > doc["as_of"]))):
            warnings.append(f"{sid} · Unrecognized source, review or version.")
            continue
        sources[sid] = {k: v for k, v in item.items() if k != "measurements"}
        yield [sid], item["configuration"], item["measurements"]


def engineering_records(data, case, sources):
    """Audit links across the pinned case, workflow and evidence register."""
    steps = data["steps"]
    out = {n: step["outputs"] or {} for n, step in steps.items()}

    def audit(q, label, population, linked=()):
        # Broken joins leave a gap. They do not constitute a measured failure.
        n, spec = q[:2], CHECKS[q]
        ids = [k for k in steps[n]["evidence_ids"] if sources[k]["kind"] in spec["kinds"]]
        if not ids or not out[n] or not population or steps[n]["status"] == "waived":
            return
        for row in linked:
            proof = [k for k in row["evidence_ids"] if sources[k]["kind"] != "expert_review"]
            if not proof:
                return
            ids.extend(proof)
        yield list(dict.fromkeys(ids)), label, {
            spec["metric"]: dict(planned=len(population), tested=len(population), violations=0),
        }

    criteria = out["01"].get("criteria", [])
    drives = out["11"].get("drives", [])
    roles = {r["kind"] for r in criteria}
    task = case["task"]
    acceptance = case["acceptance"]
    if criteria and all(task.values()) and acceptance["task"]:
        rules = [r for r in criteria if r["kind"] != "observed"]
        if roles & {"project_rule", "expert_confirmed"}:
            yield from audit("01.1", out["01"]["intent"]["en"], rules, rules)
            if "observed" in roles:
                unresolved = sum(r["kind"] == "open" for r in criteria)
                yield from audit("01.2", f"Observed and required practices separated, {unresolved} open decisions",
                                 criteria, criteria)
        if rules and roles <= {"observed", "expert_confirmed"}:
            signed = [r for r in steps["01"]["reviews"] if r["verdict"] == "accept"]
            ids = [r["record"] for r in signed]
            if all(set(rule["evidence_ids"]).intersection(ids) for rule in rules):
                yield ids, "Signed operating rules", {
                    "expert_review": dict(planned=len(rules), tested=len(rules), violations=0),
                }
        if ({d["target"] for d in drives} == {"success", "failure"}
                and all(r["path"] and r["check"] for r in acceptance["anti_cheat"])):
            yield from audit("01.4", f"{len(drives)} references cover success and failure. Shortcut checks",
                             acceptance["anti_cheat"], drives)

    responses = out["02"].get("responses", [])
    entities, stages = workflow.references(case["entities"]), workflow.references(case["stages"])
    groups = workflow.references(case["calibration"])
    channels = {c["key"]: c for c in case["channels"]}

    def covers(key, index):
        return bool(index) and all(r[key] for r in responses) and {
            k for r in responses for k in r[key]
        } == set(index)

    mechanisms = covers("entities", entities) and covers("stages", stages)
    observable = covers("channels", channels) and all(
        c["proposed_min_hz"] > 0 and c["unit"] and c["instrument"] for c in channels.values()
    )
    if covers("entities", entities) and all(e["material_hypothesis"] for e in entities.values()):
        yield from audit("02.1", out["02"]["materials"]["en"], entities, responses)
    if mechanisms and all(s["interaction_force"] and s["expected_response"] for s in stages.values()):
        yield from audit("02.2", f"Interaction models cover {len(entities)} entities across all stages", stages, responses)
        if covers("criterion_ids", workflow.references(criteria)):
            yield from audit("02.3", "Force paths from task criteria through modeled interactions", responses, responses)
    if observable and all(r["discriminator"]["en"] != r["model"]["en"] for r in responses):
        yield from audit("02.4", f"Discriminating tests linked to {len(channels)} instrumented channels (design only)",
                         responses, responses)

    if mechanisms and out["03"]:
        if case["solver_plan"] and all(p["target"] != p["change"] for p in case["solver_plan"]):
            yield from audit("03.1", out["03"]["fidelity"]["en"], responses, responses)
        if case["physics"]["omissions"] and all(e["unresolved"] for e in entities.values()):
            yield from audit("03.3", case["physics"]["omissions"], entities, responses)

    engines = [r for r in case["engines"] if r["status"] in ("tested_task", "tested_subtask")]
    runs = {e["id"] for e in case["evidence"] if e["kind"] == "simulation_result"}
    if (mechanisms and out["04"] and engines
            and all(e["version"] and e["components"] and runs.intersection(e["evidence_ids"]) for e in engines)):
        yield from audit("04.1", out["04"]["mechanism"]["en"], engines)

    priors = out["06"].get("priors", [])
    grouped = {p["calibration_id"] for p in priors} == set(groups)
    if covers("calibration", groups) and out["05"]:
        if all(g["parameter"] and g["unit"] and g["response"] for g in groups.values()):
            yield from audit("05.1", "Parameter and unit inventory mapped to target responses", groups, responses)
        if observable and all(g["additional_test"] and g["reject_if"] for g in groups.values()):
            yield from audit("05.4", out["05"]["design"]["en"], groups, responses)
        if grouped and all(p["confounded_with"]["en"] != p["nominal"]["en"] for p in priors):
            yield from audit("05.3", out["05"]["identifiability"]["en"], priors, priors)
    if grouped and all(p["kind"] != "unidentified" and p["value"] is not None for p in priors):
        yield from audit("06.1", "Nominal inputs traced to assumptions or source records", priors, priors)
        if all(p["range_basis"] and p["lower"] is not None and p["upper"] is not None for p in priors):
            yield from audit("06.2", "Bounded inputs with range bases and confounding factors", priors, priors)


def archived_records(data, case, sources, warnings):
    yield from engineering_records(data, case, sources)
    # A generic archive can supply measurement JSON directly in the hashed register.
    for sid, src in sources.items():
        if not src["path"].endswith(".json") or src["kind"] not in KINDS:
            continue
        try:
            record = parse(src["path"])
        except (ValueError, UnicodeError):
            warnings.append(f"{sid} · Unreadable JSON.")
            continue
        if not isinstance(record, dict) or "measurements" not in record:
            continue
        protocol = record.get("protocol_id")
        if (not isinstance(protocol, str) or sources.get(protocol, {}).get("kind") != "protocol"
                or record.get("version") != case["version"]
                or not Draft202012Validator(TEXT).is_valid(record.get("configuration"))
                or not isinstance(record["measurements"], dict)):
            warnings.append(f"{sid} · Unrecognized archive record.")
            continue
        evidence_ids = [sid, protocol]
        physics = record.get("physics_id")
        if isinstance(physics, str) and sources.get(physics, {}).get("kind") == "simulation_result":
            try:
                paired = parse(sources[physics]["path"])
            except ValueError:
                paired = None
            if (isinstance(paired, dict) and paired.get("version") == record["version"]
                    and paired.get("configuration") == record["configuration"]
                    and paired.get("protocol_id") == protocol):
                evidence_ids.append(physics)
        yield evidence_ids, record["configuration"], record["measurements"]
    extra = supplement(case["id"], case["batch"])
    if extra:
        yield from extra.observations(sources, data, case)


def candidate_findings(data, result):
    outputs = data["steps"]["13"]["outputs"] or {}
    job = workflow.references(outputs.get("campaigns", [])).get(data["candidate"])
    if not job:
        return
    grades = workflow.grade(job, data["target"])
    stats = workflow.metrics(job)
    result.update(training=stats, tier=workflow.highest(job))
    groups = {
        "13.1": (("updates",), f"{stats['updates']} updates in {stats['finished']} completed runs."),
        "13.2": (("interruptions","recovery","invalid_used","memory"),
                 f"{stats['stops']} unexpected stops in {stats['attempts']} launches."),
        "13.3": (("worlds","steps","seeds","randomization"),
                 f"{job['worlds']} worlds, {stats['steps']:,} completed steps, {stats['seeds']} seeds."),
    }
    for q, (keys, reason) in groups.items():
        flags = [grades[k] for k in keys]
        result["findings"][q] = {
            "status": "fail" if False in flags else "none" if None in flags else "pass",
            "reason": f"{job['id']} · {data['target']} · {reason}", "evidence_ids": job["evidence_ids"],
        }


def matches_policy(evaluation, sid, m):
    if (evaluation["scope"] != "full_task" or sid not in evaluation["evidence_ids"]
            or not isinstance(m, dict)):
        return False
    expected = set()
    for row in evaluation["results"]:
        prefix = "baseline_" if row["role"] == "baseline" else ""
        if (row["episodes"] == m.get("episodes") and row["success"] == m.get(prefix + "success")
                and row["invalid"] == m.get(prefix + "invalid")):
            expected.add(row["role"])
    return {"policy", "baseline"} <= expected


def archive_decision(data, case, sources, ids, q, measurement):
    step = data["steps"][q[:2]]
    outputs = step["outputs"] or {}
    spec = CHECKS[q]
    source = ids[0]
    kind = sources[source]["kind"]
    value = judge(spec["rule"], measurement)
    if value is None:
        return None
    if step["status"] == "waived":
        # workflow.validate already checked the receiving team's acceptance.
        allowed = {"measurement", "simulation_result"} if q[:2] == "08" else {"benchmark"}
        if source not in step["evidence_ids"]:
            return None
        if q != "14.4":
            return value if kind in allowed else None
    if kind not in spec["kinds"]:
        return None
    if kind == "expert_review":
        reviews = [r for r in step["reviews"] if r["record"] == source]
        if not reviews or (value and any(r["verdict"] != "accept" for r in step["reviews"])):
            return None
        if value and any(c["kind"] == "open" for c in outputs.get("criteria", [])):
            return None
    if q in ("08.2", "08.3", "08.4"):
        if not case["status"]["real_samples"]:
            return None
        estimates = outputs.get("estimates", [])
        if q != "08.2" and (not estimates or any(source not in e["evidence_ids"] for e in estimates)):
            return None
        if q == "08.4" and any(e["holdout_error"] > e["max_error"] for e in estimates):
            return False
    if q == "13.4" and not any(matches_policy(e, source, measurement) for e in outputs.get("evaluations", [])):
        return None
    if q == "14.4" and not any(sources[k]["kind"] == "simulation_result" for k in ids):
        return None
    return value


def assess(doc):
    # The submission schema describes clean files. Isolate unreadable evidence so
    # one broken measurement never prevents scoring other records in this case.
    meta = dict(doc)
    if meta.get("mode") == "public":
        meta.pop("evidence", None)
    Draft202012Validator(schema(), format_checker=FormatChecker()).validate(meta)
    require(https(meta["source"]), "invalid project URL")
    for key in ("comparison_video", "mechanism_video"):
        if key not in meta:
            continue
        video = meta[key]
        if video.startswith("https://"):
            require(https(video), f"invalid {key} URL")
        else:
            path = (ROOT / video).resolve()
            require(path.is_relative_to(ROOT / "evidence") and path.is_file(), f"missing {key} file: {video}")
            with path.open("rb") as stream:
                header = stream.read(12)
            valid = header[4:8] == b"ftyp" if video.endswith(".mp4") else header.startswith(b"\x1aE\xdf\xa3")
            require(valid, f"invalid {key} container: {video}")
    if "mechanism_video" in meta:
        require(meta.get("comparison_video") != meta["mechanism_video"], "use a separate mechanism video")
    starts = [c["start_s"] for c in meta.get("comparison_chapters", [])]
    require(starts == sorted(set(starts)), "chapter starts must increase")
    sources, warnings = {}, []
    findings = {q: {"status": "none", "reason": "", "evidence_ids": []} for q in CHECKS}
    result = dict(meta, physical="unverified", tier=None, dimensions={}, training=None, thumbnail=None,
                  waivers={}, sources=sources, diagnostics=warnings, findings=findings)
    data = None
    if doc["mode"] == "public":
        records = public_records(doc, sources, warnings)
    else:
        cid = doc["id"]
        path = ROOT / "cases" / cid / "workflow.json"
        require(workflow.hash_file(path) == doc["workflow_sha256"], "stale workflow binding")
        data = parse(path)
        case = workflow.validate(data)["en"]
        require(case["id"] == cid and case["version"] == doc["version"], "wrong case binding")
        require(data["as_of"] <= doc["as_of"], "assessment predates evidence")
        sources.update({e["id"]: dict(e, url=REPO + "/blob/main/" + e["path"], locator=e["label"]["en"])
                        for e in data["evidence"]})
        result["waivers"] = {n: row["reviews"] for n, row in data["steps"].items()
                             if row["status"] == "waived"}
        result.update(physical=case["status"]["physical_validation"], dimensions=data["dimensions"],
                      candidate=data["candidate"], target=data["target"],
                      evaluations=(data["steps"]["13"]["outputs"] or {}).get("evaluations", []),
                      thumbnail=case["video"]["thumbnail"] if case["video"] else None)
        candidate_findings(data, result)
        records = archived_records(data, case, sources, warnings)

    for ids, config, values in records:
        for metric, m in values.items():
            q = METRICS.get(metric)
            if not q:
                warnings.append(f"{ids[0]} · Unknown metric {metric}.")
                continue
            spec = CHECKS[q]
            if data and spec["rule"] in ("updates", "stability", "scale"):
                continue  # Only the pinned campaign can supply engineering training counts.
            kind = sources[ids[0]]["kind"]
            if data:
                value = archive_decision(data, case, sources, ids, q, m)
            elif kind not in spec["kinds"] or (q == "14.4" and not https(sources[ids[0]].get("physics_url"))):
                value = None
            else:
                value = judge(spec["rule"], m)
            if value is None:
                warnings.append(f"{ids[0]} · {metric} lacks compatible evidence or complete limits.")
                continue
            row = findings[q]
            reason = ", ".join(f"{key.replace('_',' ')} = {v}" for key, v in m.items())
            row["reason"] += f"{config} · {reason}. "
            row["evidence_ids"] = list(dict.fromkeys(row["evidence_ids"] + ids))
            row["status"] = "fail" if not value or row["status"] == "fail" else "pass"
    if data:
        for q, row in findings.items():
            gap = data["steps"][q[:2]]["gap"]
            if row["status"] == "none" and gap:
                row["reason"] = "Workflow gap · " + gap["en"]
    result["scores"] = score(findings)
    return result


def assessments(folder):
    for path in sorted(folder.glob("*.json")):
        doc = parse(path)
        require(path.stem == doc["id"], f"wrong evaluation filename {path}")
        yield assess(doc)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record", type=Path, help="Evidence bundle to inspect and score")
    args = cli.parse_args()
    result = assess(parse(args.record.resolve()))
    print(encode({k: result[k] for k in ("scores", "findings", "diagnostics")}))

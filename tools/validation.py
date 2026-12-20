"""Semantic checks supplement JSON Schema. All checks work without a GPU."""

import csv
from functools import lru_cache
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from jsonschema import Draft202012Validator as Validator

from common import ROOT, LANGS, encode, digest
from schema_model import make_schema, case_schema, IDENTITY, VIDEO, INVARIANTS


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_url(url, prefix=ROOT):
    parsed = urlsplit(url)
    if parsed.scheme:
        require(
            parsed.scheme == "https" and parsed.hostname and not parsed.username, url
        )
        return
    p = prefix / unquote(parsed.path)
    require(
        p.resolve().is_relative_to(ROOT.resolve()) and p.is_file(),
        f"Missing local file {p}",
    )
    # On Windows, check case as well. Project Pages serves case-sensitive paths.
    for name in Path(unquote(parsed.path)).parts:
        if name != "..":
            require(name in child_names(prefix), f"Incorrect path case {url}")
        prefix = (prefix / name).resolve()


@lru_cache(maxsize=None)
def child_names(parent):
    return {p.name for p in parent.iterdir()}


def unique(rows, key, message):
    values = [x[key] for x in rows]
    require(len(set(values)) == len(values), f"Duplicate {key} in {message}")


def pair_check(cid, pair):
    require(set(pair) == set(LANGS), f"{cid} requires zh and en")
    zh, en = pair["zh"], pair["en"]
    for lang, c in pair.items():
        Validator(make_schema(lang)).validate(c)
        require(c["id"] == cid, f"Case ID does not match folder {cid}")
        require(
            not re.search(r"\b(?:TODO|TBD|FIXME)\b|待填写|待补充示例", encode(c)),
            f"Unfinished fields in {cid}",
        )
        prose = encode(
            [
                c[k]
                for k in (
                    "title",
                    "task",
                    "entities",
                    "physics",
                    "stages",
                    "calibration",
                    "acceptance",
                    "decision",
                )
            ]
        )
        require(
            bool(re.search("[\u3400-\u9fff]", prose)) == (lang == "zh"),
            f"Wrong language in {cid}/{lang}",
        )
        if lang == "en":
            require(
                not re.search("[\u3400-\u9fff]", encode(c)),
                f"Chinese prose in English record {cid}",
            )
        for key in INVARIANTS:
            unique(c[key], "key" if key == "channels" else "id", f"{cid}/{key}")
        starts = []
        for stage in c["stages"]:
            window = stage["window_s"]
            if window is not None:
                require(window[0] < window[1], f"{cid} invalid stage window")
                starts.append(window[0])
        require(starts == sorted(starts), f"{cid} unordered stages")
        evidence = {x["id"]: x["kind"] for x in c["evidence"]}
        for x in c["evidence"] + c["protocols"]:
            check_url(x["href"])
        if c["video"]:
            for name in ("source", "clock", "thumbnail"):
                check_url(c["video"][name])
            movie = c["video"]["source"]
            if not movie.startswith("https://"):
                require(
                    digest((ROOT / movie).read_bytes()) == c["video"]["sha256"],
                    f"{cid} video SHA-256 differs",
                )
        for e in c["engines"]:
            refs = set(e["evidence_ids"])
            require(
                refs.issubset(evidence) and len(refs) == len(e["evidence_ids"]),
                f"{cid} bad evidence reference",
            )
            if e["status"] != "planned":
                require(refs, f"{cid} missing engine evidence")
                kinds = {evidence[x] for x in refs}
                need = (
                    {"simulation_source", "simulation_result"}
                    if e["status"] == "source_task"
                    else {"simulation_result", "physical_measurement", "rl_result"}
                )
                require(kinds & need, f"{cid} insufficient evidence type for {e['id']}")
        s = c["status"]
        if s["physical_validation"] != "inconclusive" or s["real_samples"]:
            require(
                "physical_measurement" in evidence.values() and s["real_samples"] > 0,
                f"{cid} missing physical data",
            )
        if s["rl"] == "tested":
            require("rl_result" in evidence.values(), f"{cid} missing RL evaluation")
        if s["simulation_trials"]:
            require(
                "simulation_result" in evidence.values(),
                f"{cid} missing simulation results",
            )
    for k in IDENTITY:
        require(zh[k] == en[k], f"{cid} inconsistent {k}")
    for k, keys in INVARIANTS.items():
        require(len(zh[k]) == len(en[k]), f"{cid} mismatch in {k}")
        for a, b in zip(zh[k], en[k]):
            for field in keys:
                require(a[field] == b[field], f"{cid} inconsistent {k}.{field}")
    require(bool(zh["video"]) == bool(en["video"]), f"{cid} video presence")
    if zh["video"]:
        for field in VIDEO:
            require(
                zh["video"][field] == en["video"][field],
                f"{cid} inconsistent video.{field}",
            )
    require(
        zh["decision"]["priority"] == en["decision"]["priority"],
        f"{cid} priority mismatch",
    )
    for group in ("solver_plan", "acceptance.anti_cheat"):
        a, b = zh, en
        for part in group.split("."):
            a, b = a[part], b[part]
        require(len(a) == len(b), f"{cid} unequal number of {group}")
    for lang, c in pair.items():
        frozen = case_schema(c)
        Validator.check_schema(frozen)
        Validator(frozen).validate(c)


def csv_rows(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as csv_file:
        yield from csv.DictReader(csv_file)


def validate(pairs):
    for lang in LANGS:
        Validator.check_schema(make_schema(lang))
    for cid, pair in pairs.items():
        pair_check(cid, pair)
    unique([c["zh"] for c in pairs.values()], "source_id", "repository")

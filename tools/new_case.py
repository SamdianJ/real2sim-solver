"""Scaffold editable case records. Never copy scientific claims from another case."""
import argparse
import re

from common import ROOT, LANGS, encode
from schema_model import CASE_ID, ID, make_schema


def skeleton(schema, field):
    if "$ref" in field:
        return skeleton(schema, schema["$defs"][field["$ref"].split("/")[-1]])
    if "const" in field:
        return field["const"]
    if "enum" in field:
        return field["enum"][0]
    if "anyOf" in field or isinstance(field.get("type"), list):
        return None
    kind = field["type"]
    if kind == "object":
        return {k:skeleton(schema, v) for k,v in field["properties"].items()}
    if kind == "array":
        return [skeleton(schema, field["items"]) for _ in range(field.get("minItems", 1))]
    if kind in ("integer", "number"):
        return 0
    return "TODO"


def scaffold(cid, scenario, source, batch, lang):
    schema = make_schema(lang)
    record = skeleton(schema, schema)
    record.update(id=cid, source_id=source, batch=batch, scenario=scenario, version="1.0.0")
    for k, prefix in (("entities","ent"),("stages","stage"),("calibration","cal")):
        record[k][0]["id"] = prefix+"-01"
    record["channels"][0].update(key="signal_01", proposed_min_hz=0)
    record["engines"][0].update(id="engine-01",status="planned",revision=None,evidence_ids=[])
    record["evidence"][0].update(id="reference-01",kind="method_reference",href=f"cases/{cid}/source.md")
    record["solver_plan"] = [{k:"TODO" for k in schema["$defs"]["solver_change"]["properties"]}]
    return record


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_id")
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--batch", default="community")
    args = parser.parse_args()
    if not re.fullmatch(CASE_ID["pattern"], args.case_id) or not all(
            re.fullmatch(ID["pattern"], slug) for slug in (args.scenario, args.batch)):
        parser.error("Expected a case ID like C10 and lowercase hyphenated slugs")
    target = ROOT / "cases" / args.case_id
    if target.exists():
        parser.error("Case already exists. Existing records are never overwritten.")
    target.mkdir()
    for lang in LANGS:
        obj = scaffold(args.case_id, args.scenario, args.source_id, args.batch, lang)
        (target/f"case.{lang}.json").write_bytes(encode(obj).encode())
    print(f"Edit both {target.name} records, add evidence, then run python tools/build.py.")

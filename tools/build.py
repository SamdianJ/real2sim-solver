"""Build the bilingual catalog, technical reports and subtitles with no network access."""

import argparse
import csv
from io import StringIO

from common import ROOT, LANGS, cases, playable, digest, encode
from film import subtitles, timeline
from reports import report
from schema_model import make_schema, case_schema
from validation import validate


def csv_document(rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    for row in rows:
        writer.writerow(
            [
                (
                    "'" + x
                    if isinstance(x, str) and x.startswith(("=", "+", "-", "@"))
                    else x
                )
                for x in row
            ]
        )
    return "\ufeff" + stream.getvalue()


def outputs(pairs):
    out = {}
    catalog = {"version": "1.0.0", "languages": list(LANGS), "schemas": {}, "cases": []}
    for lang in LANGS:
        s = f"schema/case.{lang}.schema.json"
        catalog["schemas"][lang] = s
        out[s] = encode(make_schema(lang))
        out[f"schema/records.{lang}.json"] = encode(
            [pair[lang] for pair in pairs.values()]
        )
    for cid, pair in pairs.items():
        c = pair["en"]
        item = {
            key: c[key]
            for key in ("id", "source_id", "batch", "scenario", "version", "status")
        }
        item["engines"] = [
            {
                k: e[k]
                for k in ("id", "engine", "version", "revision", "components", "status")
            }
            for e in c["engines"]
        ]
        item["editions"] = {}
        for lang, case in pair.items():
            data = f"cases/{cid}/case.{lang}.json"
            schema = f"cases/{cid}/case.{lang}.schema.json"
            md = f"cases/{cid}/REPORT.{lang}.md"
            out[schema] = encode(case_schema(case))
            out[md] = report(case)
            if playable(case["video"]):
                out[f"evidence/video/{cid}.{lang}.vtt"] = subtitles(timeline(case))
            fields = [
                "key",
                "label",
                "unit",
                "instrument",
                "proposed_min_hz",
                "definition",
            ]
            signals = f"cases/{cid}/signals.{lang}.csv"
            out[signals] = csv_document(
                [fields] + [[s[k] for k in fields] for s in case["channels"]]
            )
            item["editions"][lang] = {
                "title": case["title"],
                "record": data,
                "schema": schema,
                "report": md,
                "signals": signals,
                "viewer": f"cases/{cid}/REVIEW.{lang}.html",
                "sha256": {
                    p: digest(out[p].encode() if p in out else (ROOT / p).read_bytes())
                    for p in (data, schema, md, signals)
                },
            }
        item["observations"] = f"cases/{cid}/observations.csv"
        out[item["observations"]] = csv_document(
            [
                [
                    "trial_id",
                    "specimen_id",
                    "condition",
                    "split",
                    "source_kind",
                    "signal",
                    "unit",
                    "time_s",
                    "value",
                    "sigma",
                    "valid",
                    "instrument_id",
                    "calibration_ref",
                    "sync_uncertainty_s",
                ],
                *[
                    [
                        "",
                        "",
                        "",
                        "",
                        "",
                        x["key"],
                        x["unit"],
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                    ]
                    for x in c["channels"]
                ],
            ]
        )
        catalog["cases"].append(item)
    out["schema/catalog.json"] = encode(catalog)
    return out


def compare(out, write=False):
    changed = []
    for path, content in out.items():
        p = ROOT / path
        data = content.encode("utf8")
        if p.exists() and p.read_bytes() == data:
            continue
        changed.append(path)
        if write:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
    if not write and changed:
        raise ValueError("Run python tools/build.py to refresh " + ", ".join(changed))
    return len(changed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--check", action="store_true", help="Fail on stale files without writing"
    )
    settings = cli.parse_args()
    pairs = cases()
    validate(pairs)
    built = outputs(pairs)
    n = compare(built, not settings.check)
    print(f"{len(pairs)} cases, {len(built)} artifacts, {n} updated")

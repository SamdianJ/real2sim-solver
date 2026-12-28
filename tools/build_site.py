"""Generate static Pages files for any mix of public reviews and complete cases."""
import argparse

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from build import compare
from common import ROOT, REPO, encode, parse
from evaluation import KINDS, RUBRIC, schema
import review
from supplements import supplement
from validation import require
from workflow_model import DIMENSIONS, LEVELS, STATES, STEPS, TEAMS

TEAM_NAMES = {
    **{t: x["zh"] for t, x in TEAMS.items()},
    "calibration": "Calibration",
    "modeling": "建模",
    "task_rl": "Task / RL",
}
# Short labels fit the nodes. The detail drawer uses the unabridged handoff contract.
LABELS = {
    "01": "任务与工艺",
    "02": "关键物理响应",
    "03": "模型与预算",
    "04": "求解器能力",
    "05": "参数可辨识性",
    "06": "先验与 UQ",
    "07": "物理原型",
    "08": "实验与后验",
    "09": "场景与资产",
    "10": "本体与任务",
    "11": "参考与反例",
    "12": "RL 环境封装",
    "13": "Rollout 验收",
    "14": "场景优化",
}
LANES = [
    ("A", "任务定义", "EGO", ["01", "02", "03"]),
    ("B", "仿真任务", "SIMULATION", ["04", "05", "06", "07"]),
    ("B", "仿真任务", "SIMULATION", ["08", "09", "10", "11"]),
    ("C", "训练环境", "RL ENV", ["12", "13", "14"]),
]


def public_template():
    return {
        "rubric_version": RUBRIC["version"], "mode": "public", "id": "", "title": "",
        "source": "", "version": "", "task": "", "mechanisms": [], "solvers": [],
        "comparison_video": "", "scope": "", "assessor": "", "attribution": "self", "as_of": "", "evidence": [],
    }


def site_files(folder=ROOT / "evaluations"):
    env = Environment(loader=FileSystemLoader(ROOT / "web"), undefined=StrictUndefined,
                      autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.policies["json.dumps_kwargs"] = {"sort_keys": False}
    env.globals.update(
        repo=REPO, blob=REPO + "/blob/main/", teams=TEAM_NAMES, steps=STEPS,
        labels=LABELS, lanes=LANES, levels=LEVELS, states=STATES, dimensions=DIMENSIONS,
        rubric=RUBRIC, kinds=KINDS,
    )

    def render(name, **context):
        return env.get_template(name).render(**context) + "\n"

    example = dict(public_template(), id="T01", title="Illustrative slider test", task="Sliding",
                   scope="Synthetic example only", source="https://example.org/slider",
                   comparison_video="https://example.org/slider/real-vs-sim.mp4",
                   version="demo", as_of="2026-12-21", assessor="Example lab",
                   mechanisms=["Friction"], solvers=["Unknown"], evidence=[{
                       "kind": "protocol", "configuration": "Slider fixture", "version": "demo",
                       "url": "https://example.org/slider/spec", "locator": "Table 1, rows A–D",
                       "protocol": "https://example.org/plan#task-scope",
                       "measurements": {"task_boundaries": {"planned": 4, "tested": 4, "violations": 0}},
                   }, {
                       "kind": "simulation_result", "configuration": "CPU, 1 ms", "version": "demo",
                       "url": "https://example.org/log", "locator": "Table 1",
                       "protocol": "https://example.org/plan#limits",
                       "measurements": {
                           "success_replays": {"planned": 10, "tested": 10, "violations": 0},
                           "failure_replays": {"planned": 10, "tested": 10, "violations": 2},
                           "interventions": {"planned": 10, "tested": 3, "violations": 0},
                       },
                   }])
    records = []
    redirects = {}
    files = {
        "schema/evaluation.schema.json": encode(schema()),
        "schema/review.schema.json": encode(review.schema()),
        "assets/workflow.svg": render("flow.svg.jinja", inline=False),
        "schema/evidence-template.json": encode(public_template()),
        "schema/evidence-example.json": encode(example),
        "evaluate.html": render("evaluate.jinja", page="evaluate", template=public_template(),
                                example=example, contract=schema()),
    }
    for item in review.cases(folder):
        cid = item["id"]
        url = f"case-{cid}.html"
        extra = None
        if item["mode"] == "reproducible":
            batch = parse(f"cases/{cid}/case.en.json")["batch"]
            extra = supplement(cid, batch)
        if extra:
            item["thumbnail"] = extra.HERO
            for anchor in extra.ANCHORS:
                require(anchor not in redirects, f"duplicate legacy hash {anchor}")
                redirects[anchor] = url
        preview = f"assets/gallery/{cid}.webp"
        if (ROOT / preview).is_file():
            item["thumbnail"] = preview
        item["url"] = url
        item["tier_label"] = item["tier"] or (
            item["target"] + " not qualified" if item["training"] else "Unverified"
        )
        item["evidence_types"] = sorted({s["kind"] for s in item["sources"].values()})
        files[url] = render("detail.jinja", page="case", item=item, extra=extra,
                            **(extra.exhibit() if extra else {}))
        records.append({k: v for k, v in item.items() if k not in ("sources", "findings", "diagnostics", "ai_notes")})
    files["gallery.json"] = encode({"rubric_version": RUBRIC["version"], "cases": records})
    filters = {}
    for key in ["task", "mechanisms", "solvers", "evidence_types", "tier_label"]:
        for item in records:
            v = item[key]
            filters.setdefault(key, set()).update(v if isinstance(v, list) else [v])
    files["index.html"] = render("home.jinja", page="home", records=records,
                                 redirects=redirects, filters=filters)
    return files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    changed = compare(site_files(), not args.check)
    print(f"Gallery and assessment pages · {changed} changed")

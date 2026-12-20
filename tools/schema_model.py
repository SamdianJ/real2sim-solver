"""Generate two language editions of the case format from one definition."""

from copy import deepcopy

TEXT = {"type": "string", "minLength": 1, "pattern": r"\S"}
ID = {"type": "string", "pattern": "^[a-z][a-z0-9-]*$"}
CASE_ID = {"type": "string", "pattern": "^[A-Z][A-Z0-9-]*[0-9]$"}
SHA = {"type": ["string", "null"], "pattern": "^(?:[a-f0-9]{40}|[a-f0-9]{64})$"}
HREF = {"type": "string", "pattern": "^(?:https://|[A-Za-z0-9][A-Za-z0-9._-]*/)[^\\s]+$"}
COUNT = {"type": "integer", "minimum": 0}
WINDOW = {"type": ["array", "null"], "items": {"type": "number", "minimum": 0}, "minItems": 2, "maxItems": 2}


def enum(*values):
    return {"enum": list(values)}


def array(item, minimum=1):
    return {"type": "array", "minItems": minimum, "items": item}


def ref(name):
    return {"$ref": "#/$defs/" + name}


def fields(*names):
    return dict.fromkeys(names, TEXT)


def record(description, properties):
    return {"description": description, "type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


DEFINITIONS = {
    "channel": (("拟采信号的标识、单位、仪器、建议采样率和带方向的定义。", "Signal key, units, sensor, proposed sampling rate and signed definition."),
                {**fields("key", "label", "unit", "instrument", "definition"), "proposed_min_hz": {"type": "number", "exclusiveMinimum": 0}}),
    "protocol": (("关联试验协议、求解器和原配置摘要。", "Protocol, solver and original configuration hash."),
                 {"id": TEXT, "solver": TEXT, "href": HREF, "sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"}}),
    "task": (("任务目标、初始状态、驱动与约束。", "Task goal, initial state, actuation, and constraints."),
             fields("description", "initial", "boundary")),
    "entity": (("实体及状态、模型归类、建模和物理属性。", "Entity and state, model class, and modeling and physical information."),
               {"id": ID, "class": enum("rigid", "articulated", "deformable_1d", "shell_2d", "tet_3d", "fluid"),
                **fields("name", "state", "standardization", "geometry_evidence", "material_hypothesis", "unresolved")}),
    "physics": (("关键动作、受力、响应、建模方式与省略项。", "Actions, forces, response, modeling method, and omissions."),
                fields("behavior", "proposed_model", "omissions")),
    "stage": (("阶段、源时钟窗口、动作、交互力和读数。", "Stage, source clock window, action, interaction force, and readout."),
              {"id": ID, "window_s": WINDOW, **fields("phase", "command", "interaction_force", "expected_response", "readout")}),
    "calibration": (("参数、单位、先验、响应、视频约束、补测与拒绝条件。", "Parameter, unit, prior, response, video constraints, additional excitation, and rejection."),
                    {"id": ID, **fields("parameter", "unit", "prior_source", "response", "video_constraint", "additional_test", "reject_if")}),
    "physical_assessment": (("验证、确认、不确定性量化与单列动力学。", "Verification, validation, uncertainty quantification, and separate dynamics checks."),
                            fields("verification", "validation", "uncertainty_quantification", "dynamics")),
    "anti_cheat": (("潜在捷径与独立检验。", "Potential shortcut and its independent check."), fields("path", "check")),
    "mechanisms": (("成功、失败与反事实对照。", "Success, failure, and counterfactual controls."), fields("success", "failure", "counterfactual")),
    "rl": (("强化学习设计与证据状态。", "Reinforcement learning design and evidence status."),
           fields("observation", "action", "reward_constraints", "evaluation", "status")),
    "acceptance": (("任务、物理、防作弊、标定依据、机理与 RL。", "Task, physics, anti-cheating, calibration basis, mechanisms, and RL."),
                   {"task": TEXT, "physics": ref("physical_assessment"), "anti_cheat": array(ref("anti_cheat")),
                    "calibration": TEXT, "mechanisms": ref("mechanisms"), "rl": ref("rl")}),
    "solver_change": (("配置、适配或内核改造及其回归。", "Configuration, adapter, or kernel change and its regression check."),
                      fields("layer", "target", "change", "regression")),
    "engine": (("引擎版本、组件、证据级别、覆盖范围与本地改动。", "Engine version, components, evidence level, coverage, and local changes."),
               {"id": ID, "engine": TEXT, "version": TEXT, "revision": SHA,
                "status": enum("source_task", "tested_task", "tested_subtask", "diagnostic", "planned"),
                "components": array(TEXT), "evidence_ids": array(ID, 0), **fields("scope", "result", "local_changes")}),
    "evidence": (("证据链接和类别。", "Evidence link and classification."),
                 {"id": ID, "kind": enum("simulation_source", "simulation_result", "method_reference", "code", "physical_measurement", "expert_review", "rl_result"),
                  "href": HREF, **fields("label", "note")}),
    "video": (("视频来源、时钟与关键帧。", "Source video, clock, and keyframes."),
              {"kind": enum("archived_simulation", "physical_recording"), "source": HREF,
               "sha256": {"type":"string", "pattern":"^[a-f0-9]{64}$"},
               "duration_s": {"type": "number", "exclusiveMinimum": 0}, "fps": {"type": "number", "exclusiveMinimum": 0},
               "release_item": {"type": ["integer", "null"], "minimum": 1}, "clock": HREF, "thumbnail": HREF, "clock_scope": TEXT, "projection_scope": TEXT}),
    "status": (("实物确认、策略验证及试算数量。", "Physical validation, policy evaluation, and simulation counts."),
               {"physical_validation": enum("inconclusive", "confirmed", "rejected"), "rl": enum("not_tested", "tested"),
                "real_samples": COUNT, "simulation_trials": COUNT}),
    "decision": (("迁移建议、局部证据和首个补测。", "Migration recommendation, simulation witness, and first additional measurement."),
                 {"priority": enum("early_migration", "targeted_validation", "split_and_integrate"), **fields("native", "blocker", "witness", "first_test")}),
}


def make_schema(lang):
    index = ("zh", "en").index(lang)
    properties = {
        "id": CASE_ID, "source_id": TEXT, "version": {"type": "string", "pattern": "^[0-9]+[.][0-9]+[.][0-9]+$"},
        "language": {"const": lang}, "batch": ID, "scenario": ID, "title": TEXT,
        "task": ref("task"), "entities": array(ref("entity")), "physics": ref("physics"),
        "stages": array(ref("stage")), "calibration": array(ref("calibration")), "acceptance": ref("acceptance"),
        "channels": array(ref("channel")), "protocols": array(ref("protocol"), 0),
        "solver_plan": array(ref("solver_change"), 0), "engines": array(ref("engine")), "evidence": array(ref("evidence")),
        "video": {"anyOf": [ref("video"), {"type": "null"}]}, "status": ref("status"), "decision": ref("decision"),
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"urn:real2sim:schema:1:{lang}",
        "title": ("real2sim 案例 Schema", "real2sim case schema")[index],
        **record(("real2sim 案例的中文结构化记录。", "English edition of a structured real2sim case record.")[index], properties),
        "$defs": {k: record(desc[index], props) for k, (desc, props) in DEFINITIONS.items()},
    }


# These values carry meaning across translations. Keep their order and units
# in the per-case schemas, leaving each edition free to refine the prose.
INVARIANTS = {
    "entities": ("id", "class"),
    "stages": ("id", "window_s"),
    "calibration": ("id", "unit"),
    "channels": ("key", "unit", "proposed_min_hz"),
    "protocols": ("id", "solver", "href", "sha256"),
    "engines": ("id", "engine", "version", "revision", "status", "components", "evidence_ids"),
    "evidence": ("id", "kind", "href"),
}
IDENTITY = ("id", "source_id", "version", "batch", "scenario", "status")
VIDEO = ("kind", "source", "sha256", "duration_s", "fps", "release_item", "clock", "thumbnail")


def case_schema(case):
    lang = case["language"]
    s = deepcopy(make_schema(lang))
    s["$id"] = f'urn:real2sim:case:{case["id"]}:{case["version"]}:{lang}'
    s["title"] = f'{case["id"]} · {case["title"]} · Schema'
    p = s["properties"]
    for key in IDENTITY:
        p[key] = {**p[key], "const": case[key]}
    for key, keys in INVARIANTS.items():
        items = p[key].pop("items")
        p[key].update(minItems=len(case[key]), maxItems=len(case[key]), items=False)
        if case[key]:
            p[key]["prefixItems"] = [
                {**items, "properties": {k: {"const": row[k]} for k in keys}} for row in case[key]
            ]
    if case["video"] is None:
        p["video"] = {"type": "null"}
    else:
        p["video"] = {**ref("video"), "properties": {k: {"const": case["video"][k]} for k in VIDEO}}
    p["decision"]["properties"] = {"priority": {"const": case["decision"]["priority"]}}
    return s

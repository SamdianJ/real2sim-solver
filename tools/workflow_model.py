"""Review contract for a scene. The six-part case stays the source for task physics."""

LANGS = ("zh", "en")
VERSION = "1.0.0"


def bi(zh, en):
    return {"zh": zh, "en": en}


TEAMS = {
    "ego": bi("Ego", "Ego"),
    "solver": bi("Solver", "Solver"),
    "calibration": bi("标定", "Calibration"),
    "modeling": bi("建模", "Modeling"),
    "task_rl": bi("Task/RL", "Task/RL"),
    "rollout": bi("Rollout", "Rollout"),
}
STATES = {
    "met": bi("限定范围达成", "Met in scope"),
    "partial": bi("部分达成", "Partial"),
    "missing": bi("缺关键证据", "Evidence missing"),
    "failed": bi("实测未过", "Failed"),
    "pending": bi("待评估", "Pending"),
    "waived": bi("有据豁免", "Waived with evidence"),
}
# The numbers are the project's engineering targets, not industry standards.
LEVELS = {
    "L1": {
        "worlds": 32,
        "steps": 100_000,
        "seeds": 3,
        "recovery_lt": 1e-3,
        "randomization": "optional",
    },
    "L2": {
        "worlds": 128,
        "steps": 10_000_000,
        "seeds": 5,
        "recovery_lt": 1e-5,
        "randomization": "basic",
    },
    "L3": {
        "worlds": 1024,
        "steps": 100_000_000,
        "seeds": 10,
        "recovery_lt": 1e-6,
        "randomization": "full",
    },
}
for limits in LEVELS.values():
    limits.update(
        interruptions=0, invalid_used=0, memory_stable=True, updates_verified=True
    )


# Dependencies identify the evidence consumed. Return paths are for rework and
# do not impose an endless dependency cycle. Named fields carry task-specific data.
def stage(title, owner, consult, to, needs, back, binds, gate, **outputs):
    return {
        "title": title,
        "owner": owner,
        "consult": consult.split(),
        "to": to.split(),
        "needs": needs.split(),
        "return_to": back.split(),
        "case_fields": binds.split(),
        "gate": gate,
        "outputs": outputs,
    }


STEPS = {
    "01": stage(
        bi("Ego 与行业任务分析", "Ego and operating practice"),
        "ego",
        "task_rl calibration",
        "solver task_rl calibration",
        "",
        "01",
        "task stages video acceptance.task",
        bi(
            "能区分目的、工艺约束与个人习惯，关键分歧有责任人和证据。",
            "Separate intent, process constraints and personal preferences. Assign unresolved decisions.",
        ),
        source=bi("来源、时钟与可观测性", "Source, clock and visibility"),
        practice=bi(
            "行业依据、专家意见与分歧", "Practice, expert input and disagreements"
        ),
        intent=bi(
            "目标、等价路径与禁止行为", "Goal, alternatives and prohibited actions"
        ),
        criteria=bi(
            "可核查要求与待决事项", "Checkable requirements and open decisions"
        ),
    ),
    "02": stage(
        bi("关键物理响应", "Critical physical responses"),
        "solver",
        "ego calibration modeling",
        "calibration modeling task_rl",
        "01",
        "01 02",
        "entities physics.behavior stages channels",
        bi(
            "每种关键响应均有施力、传力、独立读数和可推翻的假设。",
            "Trace each response to a load path, an independent readout and a falsifiable hypothesis.",
        ),
        materials=bi("材料、本构与耦合边界", "Constitutive behavior and coupling"),
        responses=bi("响应与场景字段的关联", "Response links"),
    ),
    "03": stage(
        bi("模型选择、时间预算与验证计划", "Model, budget and validation design"),
        "solver",
        "calibration task_rl rollout",
        "calibration modeling rollout",
        "01 02",
        "01 02 03",
        "physics acceptance.physics decision",
        bi(
            "模型、排除项、时间预算、拒绝条件与独立验证计划同时明确。",
            "Specify model, omissions, time budgets, rejection tests and independent validation.",
        ),
        fidelity=bi("备选模型、取舍和失效边界", "Alternatives, trade-offs and limits"),
        budget=bi("计算预算", "Compute budget"),
        tests=bi(
            "数值验证、实物确认、UQ 与动力学",
            "Verification, validation, UQ and dynamics",
        ),
    ),
    "04": stage(
        bi("求解器能力与改造", "Solver capability and changes"),
        "solver",
        "calibration rollout",
        "modeling task_rl rollout",
        "02 03",
        "02 03 04",
        "engines solver_plan protocols",
        bi(
            "区分原生能力、模型扩展与性能优化，每种改动通过同条件回归。",
            "Separate native capability, model extensions and acceleration. Retest each change under matched conditions.",
        ),
        mechanism=bi("原生能力及缺失机理", "Native coverage and missing behavior"),
        acceleration=bi("实现路径与性能对照", "Implementation and performance control"),
        fallback=bi("越界检测、降级和回归", "Detection, fallback and regression"),
    ),
    "05": stage(
        bi("参数与可辨识性", "Parameters and identifiability"),
        "calibration",
        "solver ego",
        "solver modeling",
        "02 03 04",
        "02 03 05",
        "calibration channels",
        bi(
            "区分物性、几何、驱动和数值量，声明参数混淆、可行域与最小补测。",
            "Separate material, geometry, drive and numerical quantities. Identify confounding, bounds and minimum tests.",
        ),
        identifiability=bi(
            "可辨识量与混淆项", "Identifiable quantities and confounders"
        ),
        design=bi("激励、读数与拒绝准则", "Excitation, readouts and rejection"),
    ),
    "06": stage(
        bi("先验与不确定性", "Priors and uncertainty"),
        "calibration",
        "ego solver modeling",
        "solver modeling task_rl",
        "05",
        "02 05 06",
        "calibration acceptance.physics.uncertainty_quantification",
        bi(
            "值、单位和来源可追溯，范围有依据，或已证明未知项不改变目标结论。",
            "Trace values and units to sources. Justify bounds or demonstrate that remaining unknowns do not change the conclusion.",
        ),
        priors=bi("参数组、区间与依据", "Parameter groups, intervals and grounds"),
        propagation=bi("联合变化与结论敏感性", "Joint variation and sensitivity"),
    ),
    "07": stage(
        bi("物理原型 Template", "Physical prototype"),
        "solver",
        "modeling calibration task_rl",
        "calibration modeling task_rl",
        "03 04 05 06",
        "02 03 04 05 06",
        "physics.proposed_model stages calibration channels",
        bi(
            "关键机制能被激励、测量、独立复跑和反证，原型的必需参数均可配置。",
            "Excite, measure, replay and challenge the critical mechanisms. Expose the parameters needed to run the prototype.",
        ),
        fixture=bi(
            "必要几何、配置与自由度", "Minimum geometry, configuration and freedoms"
        ),
        controls=bi(
            "单机制试验、负对照与输出", "Mechanism tests, negative controls and outputs"
        ),
    ),
    "08": stage(
        bi("后验与实验辨识", "Experimental identification and update"),
        "calibration",
        "ego solver",
        "solver modeling task_rl",
        "05 06 07",
        "02 03 05 06 07",
        "calibration channels acceptance.calibration status.real_samples",
        bi(
            "同一组参数解释拟合及独立留出响应。豁免需证明先验不确定性不影响用途。",
            "Evaluate the fitted model on independent conditions. A waiver needs evidence that prior uncertainty is immaterial for the intended use.",
        ),
        experiment=bi(
            "样件、仪器、激励和划分", "Specimens, instruments, excitation and split"
        ),
        posterior=bi(
            "拟合结果、区间与留出残差", "Fit, intervals and holdout residuals"
        ),
        estimates=bi("实物参数与留出检验", "Physical estimates and holdout tests"),
        decision=bi("补测或豁免的依据", "Reason to measure or waive"),
    ),
    "09": stage(
        bi("资产与场景精建", "Production assets and scene"),
        "modeling",
        "ego solver calibration",
        "solver task_rl",
        "01 07 08",
        "02 03 07 08 09",
        "entities physics.omissions",
        bi(
            "渲染、碰撞和惯量几何分别有依据，换资产后关键响应和负对照仍达标。",
            "Trace render, collision and inertial geometry separately. Retest responses and controls after asset substitution.",
        ),
        assets=bi(
            "图纸、坐标、尺寸与材料", "Drawings, frames, dimensions and materials"
        ),
        parity=bi("代理几何和替换前后响应", "Proxies and asset substitution"),
    ),
    "10": stage(
        bi("机器人与任务实例", "Robot and task instance"),
        "task_rl",
        "ego modeling solver",
        "rollout calibration",
        "01 03 09",
        "01 03 09 10",
        "task.initial task.boundary acceptance.task acceptance.anti_cheat",
        bi(
            "本体能够执行允许的操作。成功、真实失败、超时和数值异常可独立判别。",
            "The embodiment can execute allowed actions. Distinguish success, physical failure, timeout and numerical faults.",
        ),
        embodiment=bi(
            "本体、可达性、驱动和传感", "Embodiment, reach, actuation and sensing"
        ),
        predicates=bi(
            "独立判据、工况分布及防作弊",
            "Independent predicates, conditions and anti-cheat",
        ),
    ),
    "11": stage(
        bi("参考轨迹与失败对照", "Reference drives and failure controls"),
        "task_rl",
        "ego solver",
        "rollout calibration",
        "07 09 10",
        "01 02 07 08 09 10",
        "stages acceptance.mechanisms protocols",
        bi(
            "从规定初态仅施加允许动作，完整复现成功及指定失败。单变量干预能检验原因。",
            "Replay permitted actions from the specified start, including the target failures. Test causes with matched interventions.",
        ),
        references=bi("参考、对齐与完整复跑", "References, alignment and replay"),
        failures=bi(
            "失败触发、反事实与无效轨迹",
            "Failure triggers, interventions and invalid trials",
        ),
        drives=bi("逐轨迹的触发与对照", "Trigger and control for each drive"),
    ),
    "12": stage(
        bi("RL 环境封装", "RL environment interface"),
        "task_rl",
        "solver rollout",
        "rollout",
        "03 10 11",
        "03 10 11 12",
        "acceptance.rl",
        bi(
            "接口、奖励、重置、故障隔离与特权信息边界经测试，目标等级有对应测试方案。",
            "Test interfaces, rewards, resets, fault handling and privileged information. Define a test plan for the target tier.",
        ),
        interface=bi("观测、动作与奖励", "Observation, action and reward"),
        resets=bi("重置、故障隔离与训练路径", "Resets, isolation and training path"),
    ),
    "13": stage(
        bi("Rollout 与策略验收", "Rollout and policy evaluation"),
        "rollout",
        "task_rl solver calibration",
        "task_rl solver modeling",
        "10 11 12",
        "03 04 08 09 10 11 12",
        "acceptance.rl status.rl acceptance.mechanisms",
        bi(
            "同一交付配置满足声明等级。四项 RL 结论按任务范围独立报告。",
            "Qualify one delivery configuration. Report all four RL dimensions with explicit task scopes.",
        ),
        trainability=bi("可训练性", "Trainability"),
        stability=bi("稳定性", "Stability"),
        scalability=bi("可扩展性", "Scalability"),
        learnability=bi("可学习性", "Learnability"),
        evaluations=bi("独立策略评估", "Independent policy evaluations"),
        campaigns=bi("逐配置训练记录", "Training by configuration"),
    ),
    "14": stage(
        bi("场景优化与烘焙", "Scene optimization and baking"),
        "solver",
        "modeling task_rl rollout",
        "rollout task_rl",
        "03 09 13",
        "03 04 07 09 10 11 12 13",
        "engines solver_plan protocols acceptance.physics",
        bi(
            "冻结优化前后配置，在同一预算下复测物理、失败分布、策略和性能。达标可有据跳过。",
            "Freeze both builds and retest physics, failures, policy and speed together. Document a waiver if already within budget.",
        ),
        profile=bi("瓶颈、优化项和计时", "Bottlenecks, changes and timing"),
        invariants=bi("烘焙边界和失效条件", "Baking scope and invalidation"),
        regression=bi("同条件回归与发布范围", "Matched regression and release scope"),
    ),
}


def obj(**properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def ref(name):
    return {"$ref": "#/$defs/" + name}


def array(item, count=0):
    return {"type": "array", "items": item, "minItems": count, "uniqueItems": True}


def nullable(item):
    return {"anyOf": [item, {"type": "null"}]}


def enum(*items):
    return {"enum": list(items)}


def schema():
    text = {"type": "string", "minLength": 1, "pattern": r"\S"}
    team = enum(*TEAMS)
    key = {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9._-]*$"}
    ids = array(key, 1)
    integer = {"type": "integer", "minimum": 0}
    positive = {"type": "integer", "minimum": 1}
    real = {"type": "number"}
    pos_real = {"type": "number", "exclusiveMinimum": 0}
    boolean = {"type": "boolean"}
    note = ref("text")
    date = {"type": "string", "format": "date"}
    sha = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    status = enum(*STATES)
    defs = {
        "text": obj(zh=text, en=text),
        "source": obj(
            id=key,
            kind=enum(
                "case",
                "optical_summary",
                "protocol",
                "asset",
                "code",
                "simulation_result",
                "rl_result",
                "measurement",
                "expert_review",
                "method",
                "benchmark",
            ),
            label=note,
            path={"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_./-]*$"},
            sha256=sha,
        ),
        "case": obj(
            id={"type": "string", "pattern": "^[A-Z][A-Z0-9-]*[0-9]$"},
            version=text,
            zh=sha,
            en=sha,
        ),
        "signoff": obj(
            team=team,
            reviewer=text,
            date=date,
            verdict=enum("accept", "revise", "reject"),
            record=key,
        ),
        "criterion": obj(
            id=key,
            kind=enum("observed", "project_rule", "expert_confirmed", "open"),
            claim=note,
            check=note,
            owner=team,
            evidence_ids=ids,
        ),
        "response": obj(
            id=key,
            name=note,
            criterion_ids=ids,
            entities=ids,
            stages=ids,
            calibration=ids,
            channels=ids,
            force_path=note,
            model=note,
            discriminator=note,
            evidence_ids=ids,
        ),
        "budget": obj(
            control_hz=pos_real,
            dt_ms=pos_real,
            substeps=positive,
            hardware=text,
            min_rtf=nullable(pos_real),
            min_train_steps_per_s=nullable(pos_real),
            max_memory_mib=nullable(pos_real),
            deadline_ms=nullable(pos_real),
            min_on_time_pct=nullable({"type": "number", "minimum": 0, "maximum": 100}),
            scope=note,
        ),
        "prior": obj(
            id=key,
            calibration_id=key,
            kind=enum(
                "assumption",
                "drawing",
                "measured",
                "inferred",
                "protocol",
                "unidentified",
            ),
            nominal=note,
            value=nullable(real),
            unit=text,
            lower=nullable(real),
            upper=nullable(real),
            range_basis=nullable(note),
            confounded_with=note,
            evidence_ids=ids,
        ),
        "estimate": obj(
            prior_id=key,
            fit_ids=ids,
            holdout_ids=ids,
            estimate=real,
            lower=real,
            upper=real,
            basis=note,
            channel=key,
            metric=note,
            error_unit=text,
            holdout_error={"type": "number", "minimum": 0},
            max_error={"type": "number", "minimum": 0},
            evidence_ids=ids,
        ),
        "drive": obj(
            id=key,
            response_ids=ids,
            target=enum("success", "failure"),
            trigger=note,
            intervention=note,
            evidence_ids=ids,
        ),
        "evaluation": obj(
            id=key,
            scope=enum("subtask", "full_task"),
            task=note,
            split=note,
            results=array(
                obj(
                    id=key,
                    role=enum("policy", "baseline"),
                    episodes=positive,
                    success=integer,
                    invalid=integer,
                ),
                1,
            ),
            evidence_ids=ids,
        ),
        "run": obj(
            id=key,
            seed=integer,
            outcome=enum("complete", "numerical_stop", "crash", "other_stop"),
            completed_steps=integer,
            completed_updates=integer,
            recovered_steps=nullable(integer),
        ),
        "campaign": obj(
            id=key,
            preset=text,
            backend=enum("cpu", "gpu", "hybrid"),
            build=text,
            scope=note,
            worlds=positive,
            randomization=enum("unknown", "none", "basic", "full"),
            invalid_used=nullable(integer),
            memory_stable=nullable(boolean),
            updates_verified=nullable(boolean),
            runs=array(ref("run"), 1),
            evidence_ids=ids,
            audit=note,
        ),
        "dimension": obj(
            status=enum(*(s for s in STATES if s != "waived")),
            assessment=note,
            evidence_ids=array(key),
        ),
    }
    overrides = {
        "criteria": array(ref("criterion"), 1),
        "budget": ref("budget"),
        "responses": array(ref("response"), 1),
        "priors": array(ref("prior"), 1),
        "estimates": array(ref("estimate")),
        "drives": array(ref("drive"), 1),
        "campaigns": array(ref("campaign")),
        "evaluations": array(ref("evaluation")),
    }
    steps = {}
    for number, spec in STEPS.items():
        outputs = obj(**{k: overrides.get(k, note) for k in spec["outputs"]})
        step = obj(
            owner=team,
            consult=array(team),
            handoff_to=array(team, 1),
            status=status,
            outputs=nullable(outputs),
            evidence_ids=array(key),
            gap=nullable(note),
            next_action=nullable(note),
            reviews=array(ref("signoff")),
        )
        step["allOf"] = [
            {
                "if": {
                    "properties": {"status": enum("met", "partial", "failed", "waived")}
                },
                "then": {
                    "properties": {
                        "outputs": {"type": "object"},
                        "evidence_ids": {"minItems": 1},
                    }
                },
            },
            {
                "if": {"properties": {"status": enum("partial", "missing", "failed")}},
                "then": {"properties": {"gap": note, "next_action": note}},
            },
        ]
        if number not in {"08", "14"}:
            step["properties"]["status"] = enum(*(s for s in STATES if s != "waived"))
        steps[number] = {
            "title": spec["title"]["zh"] + " / " + spec["title"]["en"],
            "x-handoff": spec,
            **step,
        }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:real2sim:workflow:" + VERSION,
        "title": "Real2Sim · Ego → Simulation task → RL environment",
        "description": "Paired with immutable case editions. Run tools/workflow.py check for references, evidence, gates and reports.",
        "x-levels": LEVELS,
        "x-teams": TEAMS,
        "x-status": STATES,
        "$defs": defs,
        **obj(
            workflow_version={"const": VERSION},
            case=ref("case"),
            as_of=date,
            target=enum(*LEVELS),
            candidate=nullable(key),
            intended_use=note,
            evidence=array(ref("source")),
            steps=obj(**steps),
            dimensions=obj(**{k: ref("dimension") for k in DIMENSIONS}),
            priorities=array(obj(step=enum(*STEPS), action=note, exit_test=note)),
        ),
    }


DIMENSIONS = {
    "task": bi("任务可行性", "Task feasibility"),
    "physics": bi("物理与动力学", "Physics and dynamics"),
    "anti_cheat": bi("防作弊", "Anti-cheat"),
    "calibration": bi("标定", "Calibration"),
    "mechanisms": bi("成功与失败机理", "Success and failure mechanisms"),
    "rl": bi("RL 有效性", "RL effectiveness"),
}

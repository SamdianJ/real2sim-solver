"""Render review findings from one workflow instance in either catalog language."""

from collections import Counter, defaultdict
from html import escape
from itertools import pairwise
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup
from workflow_model import DIMENSIONS, LEVELS, STATES, STEPS, TEAMS, bi

REASONS = {
    "worlds": bi("并行数", "worlds"),
    "steps": bi("环境步数", "steps"),
    "seeds": bi("完成种子数", "completed seeds"),
    "interruptions": bi("中止", "stops"),
    "recovery": bi("恢复率", "recovery rate"),
    "invalid_used": bi("无效数据入训", "invalid data used"),
    "memory": bi("显存趋势", "memory trend"),
    "updates": bi("有效更新", "updates"),
    "randomization": bi("随机化", "randomization"),
}

STRUCTURED = {
    "budget",
    "criteria",
    "responses",
    "priors",
    "estimates",
    "drives",
    "campaigns",
    "evaluations",
}


def table(columns, rows):
    def line(cells):
        return (
            "| "
            + " | ".join(
                str(v).replace("|", "&#124;").replace("\n", " ") for v in cells
            )
            + " |"
        )

    return "\n".join(
        [line(columns), line(["---"] * len(columns)), *(line(row) for row in rows)]
    )


def render(data, case, lang, campaign_stats, panels=None):
    zh = lang == "zh"

    def t(c, e):
        return c if zh else e

    def loc(v):
        return escape(v[lang], quote=False) if v else "—"

    def state(r):
        return loc(STATES[r["status"]])

    def who(k):
        return loc(TEAMS[k])

    def teams(roles):
        return t("、", ", ").join(map(who, roles))

    def code(s):
        return "`" + s.replace("`", "") + "`"

    rows = data["steps"]
    output = []
    add = output.append
    marks = []

    def mark(key):
        marks.append((key, len(output)))

    sources = {v["id"]: (i, v) for i, v in enumerate(data["evidence"], 1)}

    def refs(items):
        return (
            " ".join(
                f"[E{sources[k][0]:02d}](../../{sources[k][1]['path']})" for k in items
            )
            or "—"
        )

    def title(n):
        return n + " " + loc(STEPS[n]["title"])

    def step_link(n):
        return f"[{title(n)}](#step-{n})"

    def numbers(keys):
        return t("、", ", ").join(f"[{n}](#step-{n})" for n in keys)

    def heading(c, e):
        add("## " + t(c, e))

    def fields(n):
        return rows[n]["outputs"] or {}

    def term(k):
        return loc(REASONS[k])

    other = t("en", "zh")
    add(
        f"# {data['case']['id']} · "
        + case["title"]
        + t(" · 场景验收", " · Scene review")
    )
    add(
        f"{data['as_of']} · "
        + t("案例", "Case")
        + f" v{data['case']['version']} · "
        + t("流程", "Workflow")
        + f" v{data['workflow_version']} · "
        + f"[{t('English', '中文')}](ACCEPTANCE.{other}.md) · [{t('六章技术报告', 'Case report')}](REPORT.{lang}.md) · "
        + f"[{t('团队评审页', 'Team review')}](REVIEW.{lang}.html) · "
        + f"[{t('验收记录', 'Review data')}](workflow.json) · [{t('流程说明', 'Workflow')}](../../docs/WORKFLOW.{lang}.md)"
    )
    add("**" + t("用途", "Intended use") + "**　" + loc(data["intended_use"]))
    candidate = data["candidate"]
    target = data["target"]
    result = campaign_stats.get(candidate, {})
    evaluation = result.get("grade", {})
    conclusion = (
        t("达到目标的量化条件", "Quantitative target met")
        if evaluation and all(v is True for v in evaluation.values())
        else t("未通过", "Failed")
        if any(v is False for v in evaluation.values())
        else t("待证", "Pending")
    )
    phys = case["status"]["physical_validation"]
    phys_zh = {
        "inconclusive": "未定",
        "confirmed": "已确认",
        "rejected": "已拒绝",
        "not_tested": "未测试",
    }.get(phys, phys)
    counts = Counter(r["status"] for r in rows.values())
    signed = sum(bool(r["reviews"]) for r in rows.values())
    add(
        f"**{t('交付候选', 'Candidate')} {candidate or '—'} · {target} {conclusion}**　"
        + t(
            f"实物确认{phys_zh}，可核验实物样本 {case['status']['real_samples']}。有评审记录的步骤 {signed}/14。",
            f"Physical validation {phys}. Auditable hardware samples {case['status']['real_samples']}. Steps with documented reviews {signed}/14.",
        )
    )
    add(
        " · ".join(f"{loc(STATES[k])} {counts[k]}" for k in STATES if counts[k])
        + t(
            "。各步按声明范围判断，不按数量折算总分。工程复核与正式签核分别记录。",
            ". Scope limits apply to each finding. Counts do not yield an aggregate score. Recorded signoffs are separate.",
        )
    )
    mark("decision")
    add(
        table(
            t(
                ["验收维度", "结论", "证据支持的范围", "依据"],
                ["Dimension", "Verdict", "Scope", "Sources"],
            ),
            [
                (
                    loc(DIMENSIONS[k]),
                    state(d),
                    loc(d["assessment"]),
                    refs(d["evidence_ids"]),
                )
                for k, d in data["dimensions"].items()
            ],
        )
    )
    if data["priorities"]:
        heading("按优先级补齐", "Prioritized decisions")
        add(
            table(
                t(
                    ["步骤与主责", "下一步", "关闭条件"],
                    ["Owner and step", "Next action", "Closure test"],
                ),
                [
                    (
                        step_link(k) + " · " + who(rows[k]["owner"]),
                        loc(p["action"]),
                        loc(p["exit_test"]),
                    )
                    for p in data["priorities"]
                    for k in [p["step"]]
                ],
            )
        )
    mark("index")
    heading("十四步交付状态", "Fourteen handoffs")
    add(
        table(
            t(
                ["步骤", "主责 → 接收", "结论", "尚缺的证据或范围", "记录"],
                ["Step", "Owner → receiver", "Finding", "Gap or scope", "Records"],
            ),
            [
                (
                    step_link(n),
                    who(row["owner"]) + " → " + teams(row["handoff_to"]),
                    state(row),
                    loc(row["gap"])
                    if row["gap"]
                    else loc(
                        next(
                            (
                                fields(n)[k]
                                for k in STEPS[n]["outputs"]
                                if k in fields(n) and k not in STRUCTURED
                            ),
                            None,
                        )
                    ),
                    refs(row["evidence_ids"]),
                )
                for n, row in rows.items()
            ],
        )
    )
    mark("training")
    heading("训练等级与测试范围", "Training tiers and test scope")
    add(
        t(
            "一行对应一个固定配置。只统计完整场次的环境步与更新，中断场次保留在分母。缺数值用横线表示。回放、策略训练和实物确认分别计数。",
            "Each row is a frozen configuration. Steps and updates cover complete launches. Stopped trials remain in the denominator. A dash indicates unknown. Keep replay, training and physical validation separate.",
        )
    )
    if not campaign_stats:
        add(t("暂无逐配置训练数据。", "No per-configuration training data."))
    else:

        def rollouts():
            for campaign in fields("13")["campaigns"]:
                k = campaign["id"]
                s = campaign_stats[k]
                m = s["counts"]
                rate = (
                    "—"
                    if m["rate"] is None
                    else f"{m['recovered']} / {m['steps']:,} ({m['rate']:.3g})"
                )
                yield (
                    code(k),
                    campaign["worlds"],
                    f"{m['finished']}/{m['attempts']}",
                    m["stops"],
                    m["seeds"],
                    f"{m['steps']:,}",
                    f"{m['longest']:,}",
                    m["updates"],
                    rate,
                    s["highest"] or t("未获级", "Unrated"),
                )

        add(
            table(
                t(
                    [
                        "配置",
                        "并行",
                        "完成/启动",
                        "中止",
                        "完成种子",
                        "环境步",
                        "最长完整单场",
                        "更新",
                        "恢复步占比",
                        "最高等级",
                    ],
                    [
                        "Path",
                        "Worlds",
                        "Done/all",
                        "Stops",
                        "Seeds",
                        "Steps",
                        "Longest full run",
                        "Updates",
                        "Recovered share",
                        "Tier",
                    ],
                ),
                rollouts(),
            )
        )

        def audit_rows():
            for path in fields("13")["campaigns"]:
                g = campaign_stats[path["id"]]["grade"]

                def names(v, g=g):
                    return (
                        t("、", ", ").join(term(k) for k, a in g.items() if a is v)
                        or "—"
                    )

                yield (
                    code(path["id"]),
                    code(path["preset"]),
                    names(False),
                    names(None),
                    refs(path["evidence_ids"]),
                )

        add(
            table(
                t(
                    ["配置", "预设", f"{target} 未满足", "未证实", "依据"],
                    [
                        "Path",
                        "Preset",
                        f"{target} unmet",
                        "Not established",
                        "Evidence",
                    ],
                ),
                audit_rows(),
            )
        )
        by_audit = defaultdict(list)
        for c in fields("13")["campaigns"]:
            by_audit[(c["build"], loc(c["scope"]), loc(c["audit"]))].append(c["id"])
        for (build, scope, audit), paths in by_audit.items():
            add(
                "**"
                + " / ".join(paths)
                + "** · "
                + escape(build)
                + "　"
                + scope
                + " "
                + audit
            )
    add(
        table(
            t(
                ["工程目标", "并行数 ≥", "环境步 ≥", "种子 ≥", "恢复率 <", "随机化"],
                [
                    "Engineering tier",
                    "Worlds ≥",
                    "Steps ≥",
                    "Seeds ≥",
                    "Recovery <",
                    "Randomization",
                ],
            ),
            [
                (
                    k,
                    q["worlds"],
                    f"{q['steps']:,}",
                    q["seeds"],
                    f"{q['recovery_lt']:.0e}",
                    t(
                        {"optional": "可选", "basic": "基础", "full": "完整"}[
                            q["randomization"]
                        ],
                        q["randomization"],
                    ),
                )
                for k, q in LEVELS.items()
            ],
        )
    )
    add(
        t(
            "共同条件为无非预期中止、无无效转移入训、显存无持续增长、更新有效。等级只描述工程运行，另查独立策略表现与任务物理。",
            "All tiers require zero unexpected interruptions, zero invalid training transitions, stable memory and verified updates. Policy performance and physical validity are separate decisions.",
        )
    )

    if fields("13").get("evaluations"):
        heading("独立策略评估", "Independent policy tests")
        labels = {"policy": t("策略", "Policy"), "baseline": t("基线", "Baseline")}
        for ev in fields("13")["evaluations"]:
            kind = (
                t("全任务", "Full task")
                if ev["scope"] == "full_task"
                else t("子任务", "Subtask")
            )
            add(
                f"**{kind}** · {loc(ev['task'])}　{loc(ev['split'])} "
                + refs(ev["evidence_ids"])
            )
            add(
                table(
                    t(
                        ["组别", "方法编号", "成功/总数", "有效未成功", "无效"],
                        ["Arm", "Method ID", "Success/all", "Valid miss", "Invalid"],
                    ),
                    [
                        (
                            labels[r["role"]],
                            code(r["id"]),
                            f"{r['success']}/{r['episodes']}",
                            r["episodes"] - r["success"] - r["invalid"],
                            r["invalid"],
                        )
                        for r in ev["results"]
                    ],
                )
            )
    mark("physical")
    if fields("01"):
        heading("从真实要求到验收判据", "From operating requirements to criteria")
        kinds = {
            "observed": t("视频观察", "Observed"),
            "project_rule": t("项目判据", "Project rule"),
            "expert_confirmed": t("专家确认", "Expert confirmed"),
            "open": t("待决", "Open"),
        }
        add(
            table(
                t(
                    ["编号", "性质与负责人", "要求或问题", "检查方式"],
                    ["ID", "Kind and owner", "Claim or question", "Check"],
                ),
                [
                    (
                        code(c["id"]),
                        kinds[c["kind"]] + " · " + who(c["owner"]),
                        loc(c["claim"]),
                        loc(c["check"]) + " " + refs(c["evidence_ids"]),
                    )
                    for c in fields("01")["criteria"]
                ],
            )
        )
    if fields("02"):
        heading(
            "从物理响应追到参数和测量", "From mechanism to parameters and measurements"
        )

        def join_names(category, keys):
            label = {
                "entities": "name",
                "stages": "phase",
                "calibration": "parameter",
                "channels": "label",
            }[category]
            by_id = {p.get("id", p.get("key")): p[label] for p in case[category]}
            return t("、", ", ").join(by_id[k] for k in keys)

        add(
            table(
                t(
                    ["响应与阶段", "传力与模型", "参数组与信号", "可推翻假设的试验"],
                    [
                        "Response and phase",
                        "Load and model",
                        "Parameters and signals",
                        "Discriminating test",
                    ],
                ),
                [
                    (
                        f"**{loc(v['name'])}** "
                        + code(v["id"])
                        + "<br>"
                        + join_names("stages", v["stages"])
                        + "<br>"
                        + t("要求 ", "Criteria ")
                        + " ".join(map(code, v["criterion_ids"])),
                        loc(v["force_path"]) + " " + loc(v["model"]),
                        join_names("calibration", v["calibration"])
                        + "<br>"
                        + " ".join(map(code, v["channels"])),
                        loc(v["discriminator"]) + " " + refs(v["evidence_ids"]),
                    )
                    for v in fields("02")["responses"]
                ],
            )
        )
        add(
            f"[{t('通道、单位和采样建议', 'Channels, units and proposed rates')}](signals.{lang}.csv) · [{t('观测表', 'Observation sheet')}](observations.csv)"
        )
    if fields("06"):
        kinds = {
            "assumption": t("假设", "Assumed"),
            "drawing": t("图纸", "Drawing"),
            "measured": t("实测", "Measured"),
            "inferred": t("推断", "Inferred"),
            "protocol": t("判据", "Protocol"),
            "unidentified": t("待辨识", "Unknown"),
        }
        heading("先验与待辨识量", "Priors and unresolved parameters")
        add(
            t(
                "范围空缺表示缺可信上下界。判据、图像代理量和材料参数的含义不同。",
                "A missing range means no credible bounds were supplied. Distinguish scoring rules, image proxies and material parameters.",
            )
        )
        add(
            table(
                t(
                    [
                        "标定组 / 参数",
                        "类型",
                        "含义",
                        "名义值与单位",
                        "范围与依据",
                        "混淆项",
                    ],
                    [
                        "Group / parameter",
                        "Kind",
                        "Meaning",
                        "Nominal and unit",
                        "Bounds and grounds",
                        "Confounders",
                    ],
                ),
                [
                    (
                        code(p["calibration_id"]) + " / " + code(p["id"]),
                        kinds[p["kind"]],
                        loc(p["nominal"]),
                        (f"{p['value']:g}" if p["value"] is not None else "—")
                        + (" " + escape(p["unit"]) if p["unit"] != "1" else ""),
                        (
                            f"{p['lower']}–{p['upper']} "
                            if p["lower"] is not None
                            else ""
                        )
                        + loc(p["range_basis"]),
                        loc(p["confounded_with"]) + " " + refs(p["evidence_ids"]),
                    )
                    for p in fields("06")["priors"]
                ],
            )
        )

    if fields("08").get("estimates"):
        heading("后验与留出误差", "Estimates and holdout errors")
        units = {p["id"]: p["unit"] for p in fields("06")["priors"]}
        add(
            table(
                t(
                    ["参数", "拟合/留出组数", "估计和区间", "指标与上限", "依据"],
                    [
                        "Parameter",
                        "Fit/holdout groups",
                        "Estimate and interval",
                        "Metric and limit",
                        "Basis",
                    ],
                ),
                [
                    (
                        code(e["prior_id"]),
                        f"{len(e['fit_ids'])}/{len(e['holdout_ids'])}",
                        f"{e['estimate']} [{e['lower']}, {e['upper']}] {units[e['prior_id']]}",
                        f"{code(e['channel'])} {loc(e['metric'])} {e['holdout_error']} / {e['max_error']} {e['error_unit']}",
                        loc(e["basis"]) + " " + refs(e["evidence_ids"]),
                    )
                    for e in fields("08")["estimates"]
                ],
            )
        )
    if fields("11"):
        heading("参考动作与失败首因", "Reference commands and initial failures")
        add(
            table(
                t(
                    ["轨迹", "预期", "涉及响应", "触发及结果", "复核和干预"],
                    [
                        "Drive",
                        "Target",
                        "Responses",
                        "Trigger and result",
                        "Control or intervention",
                    ],
                ),
                [
                    (
                        code(d["id"]),
                        t("成功", "Success")
                        if d["target"] == "success"
                        else t("失败", "Failure"),
                        " ".join(map(code, d["response_ids"])),
                        loc(d["trigger"]),
                        loc(d["intervention"]) + " " + refs(d["evidence_ids"]),
                    )
                    for d in fields("11")["drives"]
                ],
            )
        )
    mark("details")
    heading("各步依据与退回路径", "Evidence and rework by step")
    for n, spec in STEPS.items():
        r = rows[n]
        mark("heading-" + n)
        add(f'<a id="step-{n}"></a>')
        add("### " + title(n) + " · " + state(r))
        mark("step-" + n)
        add(
            t("主责 ", "Owner ")
            + who(r["owner"])
            + " · "
            + t("协作 ", "Contributors ")
            + (teams(r["consult"]) or "—")
            + " · "
            + t("交给 ", "Recipients ")
            + teams(r["handoff_to"])
        )
        add("**" + t("放行条件", "Acceptance criterion") + "**　" + loc(spec["gate"]))
        for key, value in fields(n).items():
            if key in STRUCTURED - {"budget"}:
                continue
            if key == "budget":
                units = {
                    "control_hz": "Hz",
                    "dt_ms": "ms",
                    "substeps": "substeps",
                    "min_rtf": "RTF",
                    "min_train_steps_per_s": "steps/s",
                    "max_memory_mib": "MiB",
                    "deadline_ms": "ms",
                    "min_on_time_pct": "%",
                }
                line = " · ".join(
                    code(k)
                    + " "
                    + (f"{value[k]} {unit}" if value[k] is not None else "—")
                    for k, unit in units.items()
                )
                add(escape(value["hardware"]) + " · " + line)
                add(loc(value["scope"]))
                continue
            add("**" + loc(spec["outputs"][key]) + "**　" + loc(value))
        if r["gap"]:
            add("**" + t("缺口", "Gap") + "**　" + loc(r["gap"]))
        if r["next_action"]:
            add("**" + t("下一步", "Next action") + "**　" + loc(r["next_action"]))
        add(
            t("输入步骤 ", "Inputs ")
            + (numbers(spec["needs"]) or "Ego")
            + " · "
            + t("必要时退回 ", "Revisit ")
            + numbers(spec["return_to"])
            + " · "
            + t("证据 ", "Evidence ")
            + refs(r["evidence_ids"])
        )
        for review in r["reviews"]:
            add(
                t("评审 ", "Review ")
                + who(review["team"])
                + " · "
                + escape(review["reviewer"])
                + " · "
                + review["date"]
                + " · "
                + review["verdict"]
                + " · "
                + refs([review["record"]])
            )
    mark("sources")
    heading("证据索引", "Evidence index")
    add(
        t(
            "完整文件哈希和双语案例版本见验收记录。实验摘要只支持表内范围，复跑所需的原始输入和权重以各协议的可用性为准。",
            "The review data pins full hashes and both case editions. Extracts support only the stated findings. Availability of raw captures and weights depends on each protocol.",
        )
    )
    if sources:
        add(
            table(
                t(
                    ["编号", "来源", "类别", "SHA-256 前 12 位"],
                    ["ID", "Source", "Type", "SHA-256 prefix"],
                ),
                [
                    (
                        f"E{i:02d}",
                        f"[{loc(s['label'])}](../../{s['path']})",
                        code(s["kind"]),
                        code(s["sha256"][:12]),
                    )
                    for i, s in sources.values()
                ],
            )
        )
    if panels is not None:
        marks.append(("end", len(output)))
        for (key, start), (_, stop) in pairwise(marks):
            panels[key] = "\n\n".join(output[start:stop])
        panels["conclusion"] = conclusion
        panels["physical_validation"] = t(phys_zh, phys)
        panels["signed"] = signed
    return "\n\n".join(output) + "\n"


def review_page(data, case, lang, panels):
    """Use the same report sections for a self-contained offline team review."""
    root = Path(__file__).resolve().parents[1]
    env = Environment(
        loader=FileSystemLoader(root / "web"),
        undefined=StrictUndefined,
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )

    # Replace the guide's document header with the local review navigation.
    guide = (
        (root / f"docs/WORKFLOW.{lang}.md")
        .read_text(encoding="utf-8")
        .split("\n\n", 2)[2]
    )
    panels["guide"] = guide.replace("](../", "](../../")

    def rich(key):
        return Markup(
            markdown.markdown(panels[key], extensions=["tables", "fenced_code"])
        )

    template = env.get_template("workflow.jinja")
    return (
        template.render(
            data=data,
            case=case,
            lang=lang,
            zh=lang == "zh",
            panels=panels,
            steps=STEPS,
            teams=TEAMS,
            states=STATES,
            rich=rich,
            counts=Counter(s["status"] for s in data["steps"].values()),
            owners=Counter(s["owner"] for s in data["steps"].values()),
        )
        + "\n"
    )

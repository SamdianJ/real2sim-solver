"""One rendering of the six case sections for GitHub and the website."""
from html import escape

from common import CLASSES, ENGINES, PRIORITY, playable, translator


def plain(value):
    return (escape(str(value), quote=False).replace("|", "&#124;").replace("*", "&#42;")
            .replace("\n", " ").replace("`", "&#96;").replace("[", "&#91;").replace("]", "&#93;"))


def code(value):
    return f"`{plain(value)}`"


def table(headers, rows):
    def line(row):
        return "| " + " | ".join(str(v) for v in row) + " |"
    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)])


def join(*pieces):
    return "\n\n".join(x for x in pieces if x)


def labelled(label, text):
    return f"**{label}**　{plain(text)}"


def link(label, url):
    return f"[{plain(label)}]({url})"


def number(n):
    return "—" if n is None else f"{n:.7g}"


def case_sections(c, *, web=False):
    """Yield a stable URL suffix, localized title and Markdown for each section."""
    cid, lang = c["id"], c["language"]
    t = translator(lang)
    folder = "" if web else "../../"
    def source(label, url):
        return link(label, url if url.startswith("https://") else folder + url)
    task, d = c["task"], c["decision"]
    from supplements import supplement
    extra = supplement(c["id"], c["batch"])
    s = c["status"]
    safety = t(
        f"实物确认 {s['physical_validation']}，实物样本 {s['real_samples']}，RL {s['rl']}。",
        f"Physical validation {s['physical_validation']}, real samples {s['real_samples']}, RL {s['rl']}."
    )
    yield "summary", t("结论与适用范围", "Finding and scope"), join(
        *(extra.intro(t, source, lang) if extra else []),
        f"**{t(*PRIORITY[d['priority']])}**　{plain(d['native'])}",
        labelled(t("关键证据", "Key evidence"), d["witness"]),
        labelled(t("当前限制", "Current limitation"), d["blocker"]),
        labelled(t("首个补测", "First measurement"), d["first_test"]),
        "> " + safety,
    )
    video = c["video"]
    picture = ""
    if video:
        text = t("原仿真关键帧", "Archived simulation keyframes") if video["kind"] == "archived_simulation" else t("实物关键帧", "Physical recording")
        picture = join("!" + source(text, video["thumbnail"]),
                       " · ".join([source(t("原片", "Video source"), video["source"]),
                                   source(t("帧时钟表", "Frame clock"), video["clock"]),
                                   f'{video["duration_s"]:g} s', f'{video["fps"]:g} fps',
                                   t("原仓库可能需要权限", "Source access may be restricted") if video["source"].startswith("https://") else t("仓库内成片", "Included video")]),
                       plain(video["clock_scope"]))
        if playable(video):
            picture += "\n\n" + " · ".join([
                source(t("中文阶段字幕","Chinese stage subtitles"), f"evidence/video/{cid}.zh.vtt"),
                source(t("英文阶段字幕","English stage subtitles"), f"evidence/video/{cid}.en.vtt"),
            ])
    yield "1", t("1 任务", "1 Task"), join(
        plain(task["description"]), labelled(t("初态", "Initial conditions"), task["initial"]),
        labelled(t("边界与驱动", "Boundary and actuation"), task["boundary"]), picture)
    yield "2", t("2 实体和状态", "2 Entities and state"), table(
        t(["实体与状态", "归类", "标准件、图纸、材料和未知量"], ["Entity and state", "Class", "Standardization, drawings, material and unknowns"]),
        ((f'**{plain(x["name"])}**<br>{plain(x["state"])}', t(*CLASSES[x["class"]]),
          "<br>".join([labelled(t("建模", "Model"), x["standardization"] + " " + x["geometry_evidence"]),
                       labelled(t("物理", "Physics"), x["material_hypothesis"]),
                       labelled(t("待查", "Open"), x["unresolved"])])) for x in c["entities"]))
    physics = c["physics"]
    plan = table(t(["层级", "位置", "拟修改内容", "回归要求"], ["Layer", "Target", "Proposed change", "Regression check"]),
                 ([plain(x[k]) for k in ("layer", "target", "change", "regression")] for x in c["solver_plan"])) if c["solver_plan"] else ""
    yield "3", t("3 物理过程与响应", "3 Physics and response"), join(
        labelled(t("动作、受力与响应", "Action, loads and response"), physics["behavior"]),
        labelled(t("建模方式", "Model"), physics["proposed_model"]),
        labelled(t("范围外的影响", "Omitted effects"), physics["omissions"]),
        "### " + t("求解器改造建议", "Proposed solver work") if plan else "", plan)
    def time(x):
        return "–".join(f"{v:g}" for v in x) + " s" if x else t("事件触发", "Event-based")
    yield "4", t("4 交互阶段与力", "4 Interaction stages and forces"), table(
        t(["阶段与源时钟", "动作", "交互力", "预期响应与读数"], ["Stage and source clock", "Command", "Interaction force", "Expected response and readout"]),
        ((f'**{plain(x["phase"])}**<br>{time(x["window_s"])}', plain(x["command"]), plain(x["interaction_force"]),
          plain(x["expected_response"]) + "<br>" + plain(x["readout"])) for x in c["stages"]))
    yield "5", t("5 标定与拒绝条件", "5 Calibration and rejection"), join(
        table(t(["参数与单位", "先验与待解释响应", "视频约束", "补充激励", "拒绝条件"],
                ["Parameter and units", "Prior and response", "Video constraint", "Additional excitation", "Reject if"]),
              ((f'**{plain(x["parameter"])}**<br>{plain(x["unit"])}',
                plain(x["prior_source"]) + "<br>" + plain(x["response"]), plain(x["video_constraint"]),
                plain(x["additional_test"]), plain(x["reject_if"])) for x in c["calibration"])),
        "### " + t("建议采集信号", "Proposed acquisition channels"),
        t("下限用于规划采集。现场需依据传感器带宽、抗混叠和同步试验确定实际采样率。",
          "Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks."),
        table(t(["信号", "单位", "建议最低 Hz", "仪器", "方向与计算口径"],
                ["Signal", "Unit", "Min Hz", "Instrument", "Sign and definition"]),
              ((plain(x["label"])+"<br>"+code(x["key"]), plain(x["unit"]), x["proposed_min_hz"],
                plain(x["instrument"]), plain(x["definition"])) for x in c["channels"])))
    a = c["acceptance"]
    yield "6", t("6 任务验收", "6 Acceptance criteria"), join(
        "### 6.1 " + t("任务可行性", "Task feasibility"), plain(a["task"]),
        "### 6.2 " + t("物理 VVUQ 与动力学", "Physical VVUQ and dynamics"),
        table(t(["维度", "检验方法"], ["Dimension", "Check"]),
              [(t("验证 · Verification", "Verification"), plain(a["physics"]["verification"])),
               (t("确认 · Validation", "Validation"), plain(a["physics"]["validation"])),
               (t("不确定性量化 · Uncertainty Quantification", "Uncertainty Quantification"), plain(a["physics"]["uncertainty_quantification"])),
               (t("动力学", "Dynamics"), plain(a["physics"]["dynamics"]))]),
        "### 6.3 " + t("防作弊", "Shortcut detection"),
        table(t(["潜在捷径", "独立复核"], ["Potential shortcut", "Independent check"]),
              ((plain(x["path"]), plain(x["check"])) for x in a["anti_cheat"])),
        "### 6.4 " + t("标定依据与专家复核", "Calibration basis and expert review"), plain(a["calibration"]),
        "### 6.5 " + t("成功和失败机理", "Success and failure mechanisms"),
        *(labelled(t(zh, en), a["mechanisms"][key]) for key, zh, en in [
            ("success", "成功", "Success"), ("failure", "失败", "Failure"), ("counterfactual", "反事实", "Counterfactual")]),
        "### 6.6 " + t("强化学习有效性", "RL effectiveness"),
        *(labelled(t(zh, en), a["rl"][key]) for key, zh, en in [
            ("status", "状态", "Status"), ("observation", "观测", "Observations"), ("action", "动作", "Actions"),
            ("reward_constraints", "奖励与硬约束", "Reward and constraints"), ("evaluation", "评估", "Evaluation")]))
    evidence = {e["id"]:e for e in c["evidence"]}
    def engine_row(e):
        refs = " · ".join(source(evidence[i]["label"], evidence[i]["href"]) for i in e["evidence_ids"])
        return (f'**{plain(e["engine"])}** {plain(e["version"])}<br>' + " · ".join(plain(comp) for comp in e["components"]),
                t(*ENGINES[e["status"]]) + "<br>" + plain(e["scope"]),
                plain(e["result"]), plain(e["local_changes"]), refs or "—")
    yield "engines", t("引擎适配与已做改动", "Engine coverage and implemented changes"), join(
        table(t(["引擎与组件", "证据级别与范围", "结果", "本地处理和限制", "证据"],
                ["Engine and components", "Evidence and scope", "Outcome", "Local changes and limits", "Sources"]),
              (engine_row(x) for x in c["engines"])),
        t("各引擎的驱动、自由度、控制组和判据有差异。请在同一协议内比较。", "Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol."))
    if extra:
        yield from extra.report_sections(c, t, source, evidence)
    protocols = " · ".join(source(x["id"], x["href"]) for x in c["protocols"])
    yield "references", t("协议与证据索引", "Protocols and evidence"), join(
        protocols,
        table(t(["证据", "说明"], ["Evidence", "Scope"]),
              ((source(e["label"], e["href"]), plain(e["note"])) for e in c["evidence"])),
        t("实测或专家核准须另存证据。方法资料只用于设计试验。", "Physical measurements and expert approval require separate records. Method references inform test design."))


def report(case):
    lang, cid = case["language"], case["id"]
    t = translator(lang)
    header = f'# {cid} · {plain(case["title"])}'
    label = t("技术报告", "Technical report")
    links = " · ".join([label + " v" + case["version"], link(t("English", "中文"), t("REPORT.en.md", "REPORT.zh.md")),
                        link("JSON Schema", f"case.{lang}.schema.json"),
                        link(t("结构化记录", "Case record"), f"case.{lang}.json"),
                        link(t("案例目录", "Catalog"), "../../" + t("README.zh.md", "README.md"))])
    return join(header, links, *(join("## "+title, body) for _, title, body in case_sections(case))) + "\n"

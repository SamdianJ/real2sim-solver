"""One rendering of the six case sections for GitHub and the website."""
from html import escape

from common import CLASSES, ENGINES, PRIORITY, parse, playable, translator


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
    s = c["status"]
    safety = t(
        f"实物确认 {s['physical_validation']}，实物样本 {s['real_samples']}，RL {s['rl']}。",
        f"Physical validation {s['physical_validation']}, real samples {s['real_samples']}, RL {s['rl']}."
    )
    yield "summary", t("结论与适用范围", "Finding and scope"), join(
        (t("当前训练环境使用 MuJoCo 4.1.0。原始影片和参数扫描保留 3.17.0 时钟。性能与误差见",
           "The current runner uses MuJoCo 4.1.0. The archived films and sweeps retain the 3.17.0 clock. See the ") +
         source(t("4.1 迁移与 Newton / MJWarp GPU 报告", "4.1 migration and Newton / MJWarp GPU report"),
                "runners/stone/" + t("GPU.zh.md", "GPU.md")) + t("。", "."))
        if cid == "C10" and c["batch"] == "stone" else "",
        (t("归档运行包默认使用 sat_bidir。补充实验的 sat_edges_ridge_grouped 使用另一份实现，详见",
           "The archived runner defaults to sat_bidir. The sat_edges_ridge_grouped experiments used a separate build. See the ") +
         link(t("跨团队验收报告", "cross-team assessment"), f"ACCEPTANCE.{lang}.md") + t("。", "."))
        if cid == "C10" and c["batch"] == "stone" else "",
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
    if cid == "C10" and c["batch"] == "stone":
        protocol = parse(c["protocols"][0]["href"])
        current = parse(c["protocols"][1]["href"])
        measurements = parse(evidence["cuda41"]["href"])
        cpu = {r["mode"]: r for r in current["references"] if r["engine"]=="mujoco-41"}
        benchmark = current["benchmark"]
        latest = measurements["validation"][benchmark["validation_group"]]
        gpu = {r["mode"]: r for r in current["references"]
               if r["engine"] == "newton-" + benchmark["training_preset"].replace("_", "-")}
        aligned = sum(
            [(e["event"], e["time_s"], e["box"]) for e in cpu[m]["events"]] ==
            [(e["event"], e["time_s"], e["box"]) for e in gpu[m]["events"]]
            for m in ("tip", "bridge", "drop"))
        dropped = latest["drop"]["against_cpu"]
        off_table = latest["drop"]["events"][0]["off_table_s"]
        def paired(r):
            name = r["mode"]
            result = measurements
            for key in r["key"]:
                result = result[key]
            event = r["events"][0] if r["events"] else None
            label = event["event"] + f' · {event["time_s"]:.2f} s' if event else t("六盒稳定", "Six stable")
            err = result["against_cpu"]
            return (code(name), r["steps"], source(label, cpu[name]["manifest"]),
                    str(cpu[name]["packed"])+" / "+str(r["packed"]),
                    f'{err["position_rms_mm"]:.3f}', f'{err["max_position_mm"]:.3f}',
                    f'{result["momentum"]["peak_component_N"]*1000:.3f}')
        clips = parse(evidence["media"]["href"])["clips"]
        metrics = parse(evidence["rl"]["href"])["metrics"]
        guide = "runners/stone/" + t("README.zh.md", "README.md")
        def clip_links(name):
            row = clips[name]
            return " · ".join(source(label, row[key]) for key, label in (
                ("source", "MP4"), ("thumbnail", t("关键帧", "Still")), ("clock", "CSV")))
        def trial(x):
            label = x["id"]
            status = x["gym_outcome"] + (" · " + t("截断", "cut") if x["demonstration_cut"] else "")
            return (code(label), x["steps"], number(x["duration_s"]), x["packed"],
                    source(x["outcome"], x["result"]), status,
                    source(f'{x["peak_balance_residual_N"]*1000:.3f}', x["balance"]))
        corner = clips["corner"]["simulations"]
        old, new = (corner[key]["crossings"]["40"][3] for key in ("old", "new"))
        def numerical_checks():
            systems = measurements.get("live_systems", [])
            if not systems:
                return ""
            return join(
                "### " + t("约束方程的独立复算", "Independent constraint reconstruction"),
                t("在八种实际任务初态运行一个控制周期，记录每次线搜索后的停止判据，并在末个积分子步及观测边界提取真实方向。CPU 双精度按原始约束行重新计算质量项、椭圆摩擦锥反力、广义约束力和 Hessian。重建不读取分块消元计划。跳过分解必须由步长、改善量或梯度独立支持。另报告完整线性系统的范数向后误差。",
                  "From eight task starts, record every stopping decision in one control period and extract actual directions at the last integration and observation boundary. A float64 reconstruction uses original constraint rows to rebuild inertial terms, elliptic-cone reactions, generalized constraint forces and Hessians, without reading the elimination plan. Skipped factorizations require an independent step, improvement or gradient test. Normwise backward error also checks each complete linear system."),
                table(t(["配置", "迭代", "省去分解", "方向样本", "约束行", "滑动锥块", "向后误差"],
                        ["Preset", "Iterations", "Skipped factorizations", "Directions", "Rows", "Sliding cones", "Backward error"]),
                      ((code(x["preset"]), *[x["metrics"][k] for k in
                        ("iterations", "skipped", "checked", "constraint_rows", "sliding_blocks")],
                        f'{x["metrics"]["max_backward_error"]:.3g}') for x in systems)),
                t("该检查验证所采样的方程和实现。纸板材料、折痕与真机腕力尚无实测标定，不能由数值残差推出实物正确性。",
                  "These checks verify the sampled equations and implementation. Paperboard, crease and real wrist loads remain unmeasured, so small numerical residuals cannot establish physical fidelity."))
        def contact_checks():
            checks = measurements.get("depth_checks", [])
            if not checks:
                return ""
            def rows():
                for check in checks:
                    poses = [m for c in check["cases"] for m in c["measurements"]]
                    original = [m for m in poses if m["target_um"] is None]
                    deep = [m for m in poses if (m["target_um"] or 0) < -1600]
                    def penetration(m, field):
                        return -min(r[3] for r in m[field])
                    err = max(abs(penetration(m, "result") + m["sat_gap_m"])
                              for m in poses if m["result"])
                    yield (code(check["preset"]), len(poses),
                           f'{1e3 * max(penetration(m, "native") for m in original):.4f}',
                           f'{1e6 * max(-m["sat_gap_m"] for m in original):.4f}',
                           f'{1e6 * err:.5f}',
                           str(sum(m["native"] == m["result"] for m in deep)) + "/" + str(len(deep)))
            rejects = measurements.get("rejected_learning", [])
            return join(
                "### " + t("纸盒接触的深度复核", "Carton contact depth checks"),
                t("重放三次插盒异常的积分前姿态。原生 EPA 给出毫米级穿透，CPU MuJoCo 和独立双精度分离轴计算得到微米级压入。沿法线平移纸盒，检查分离、轻触和深度压入。最后一列统计超过 1.6 mm 的真穿透中，全部接触行保持不变的姿态数。",
                  "Three frozen pre-integration poses reproduced millimeter-scale penetration in native EPA. CPU MuJoCo and an independent double-precision separating-axis calculation found micrometer-scale overlap. Translations along the normal test separation, shallow and deep overlap. The last column counts genuine penetrations beyond 1.6 mm with every contact row unchanged."),
                table(t(["配置", "姿态", "原生最大 mm", "几何最大 µm", "修正后最大误差 µm", "超限原样保留"],
                        ["Preset", "Poses", "Peak native mm", "Peak geometric µm", "Max error µm", "Over-limit unchanged"]), rows()),
                source(t("冻结输入", "Frozen inputs"), "runners/stone/stone/reports/gusset41/ccd/depth/cases.json") + " · " +
                source(t("复算代码", "Replay code"), "runners/stone/stone/gpu/verify_depth.py") + " · " +
                source(t("接触求解", "Contact solver"), "runners/stone/stone/gpu/mesh_depth.py"),
                t("对三个姿态施加同一组平移和旋转扰动。对原生深度超过 128 µm 的结果逐一做完整分离轴检查，再与两轴初筛比对。严格组要求压入超过 1 µm。sat 允许更小的压入，要求独立投影和第二次 EPA 求解均确认重叠，深度和位移误差都不超过压入量的 10% 且不超过 1 µm。两台设备共享同一组几何输入。这些样本只检验局部数值表现。",
                  "CPU and CUDA share the same translation and rotation perturbations around three poses. Compare the old two-axis screen with an exhaustive axis check for native depths over 128 µm. The strict control requires more than 1 µm of overlap. The sat preset also accepts shallower overlap when independent projection and a second EPA solve both confirm it. Depth and displacement errors must each stay within 10% of overlap and 1 µm. These samples test local numerical behavior."),
                table(t(["设备", "查询", "深度矛盾", "初筛遗漏", "其中 ≤1 µm 的矛盾", "严格组拒绝", "sat 拒绝", "未修正深接触最大误差 µm"],
                        ["Device", "Queries", "Contradictions", "Missed by first screen", "Contradictions ≤1 µm", "Strict rejections", "sat rejections", "Max unchanged deep error µm"]),
                      ((code(run["device"]), f'{v["queries"]:,}', v["contradictions"], v.get("screen",{}).get("missed","—"), v["submicron"],
                        v["checked"]["rejected"], v["precise"]["rejected"], f'{v["max_untouched_error_m"]*1e6:.4f}')
                       for run in measurements.get("mesh_sweeps", []) for v in [run["result"]])),
                "### " + t("被拒绝的训练批次", "Rejected training rollouts"),
                t("错误在更新参数前拦截。早期日志没有保存姿态，后续同种子的重试只能验证同类问题。记录数表示重置前保存的完整控制窗。表内更新从 1 编号，步和世界从 0 编号。",
                  "The learner blocked these batches before updating parameters. Earlier logs lack poses. Retrying the same seed tests a class of errors. Captures count entire control windows saved before automatic reset. Updates start at 1, steps and worlds at 0."),
                table(t(["试验", "配置", "种子", "更新", "步 / 世界", "错误位", "记录数"],
                        ["Trial", "Preset", "Seed", "Update", "Step / world", "Error bits", "Captures"]),
                      ((code(x["group"]), code(x["preset"]), x["seed"], f["update"],
                        "—" if f["step"] is None else f'{f["step"]} / {f["world"]}',
                        "—" if not f["flags"] else code(hex(f["flags"])), len(x["records"]))
                       for x in rejects for f in [x["failure"]])),
                t("用重置前记录复现拒绝，在相同姿态重新搜索，并沿法线向两侧平移纸盒。子步从 0 开始编号。负值表示压入。拒绝会中止多点裁剪，因此单点记录和原生裁剪后的最深接触可能不同。法向点积以独立分离轴为基准，接近 −1 表示反向。复算只验证这一局部过程。",
                  "Reproduce each rejection at the saved pre-integration pose, retry the search and translate a carton in both directions. Ticks start at zero. Negative gaps indicate overlap. Rejection interrupts clipping, so the recorded witness can differ from the deepest native clipped contact. A normal dot product near −1 indicates reversal relative to the independent separating axis. This replay tests the local event only."),
                table(t(["试验 / 子步","接触对","拒绝时 µm","原生裁剪后 µm","CPU µm","分离轴 µm","重算配置","重算裁剪后 µm","法向点积 · 拒绝时 → 重算","微移数"],
                        ["Trial / tick","Pair","Rejected µm","Native clipped µm","CPU µm","SAT µm","Preset","Retried clipped µm","Normal dot · rejected → retried","Offsets"]),
                      ((code(f'{src["group"]} / {src["tick"]}'),code(" × ".join(r["names"])),f'{src["depth_m"]*1e6:.4f}',
                        f'{min(v[3] for v in start["native"])*1e6:.4f}',
                        f'{start["cpu_gap_m"]*1e6:.4f}',f'{start["sat_gap_m"]*1e6:.4f}', code(r["preset"]),
                        f'{min(v[3] for v in start["result"])*1e6:.4f}',
                        (f'{start["rejected_dot"]:.6f}' if "rejected_dot" in start else "—") + f' → {start["min_dot"]:.6f}', len(r["measurements"])-1)
                       for r in measurements.get("fault_replays",[]) for src,start in [(r["source"],r["measurements"][0])])),
                source(t("同姿态复核","Frozen rejection replay"), "runners/stone/stone/gpu/verify_faults.py"))
        def performance_checks():
            batches = [x for x in measurements["batched"] if x["group"] == current["benchmark"]["batched_group"]]
            ablations = measurements.get("ablation", [])
            if not batches and not ablations:
                return ""
            def rows(items):
                for x in items:
                    yield (code(x["group"] + "/" + str(x["repeat"])), code(x["preset"]),
                           f'{x["passed_worlds"]}/{x["worlds"]}',
                           f'{x["transitions_per_second"]:.2f}',
                           f'{x["position_rms_mm"]:.4f}', f'{x["wrist_force_rms_N"]:.4f}',
                           f'{x["wrist_force_max_N"]:.3f}',
                           t("是", "Yes") if x["shared_gpu"] is False else t("否或未知", "No or unknown"))
            comparisons = [*measurements.get("solver_pairs", []),
                           *[p for p in measurements["batch_pairs"] if p["group"] == current["benchmark"]["batched_group"]]]
            return join(
                "### " + t("保持接触处理的性能对照", "Performance with matched contact handling"),
                t("单世界正反序对照只切换约束雅可比、Hessian 组装和线性求解。64 世界对照只切换线程与队列调度。每轮保留全部世界的结果，均记录 80 个子步的接触完整性、逐盒交接历史和腕力。两个实验组的记录量不同，分别比较。吞吐包括未成功的转移。",
                  "The reversed-order single-world comparison switches only constraint Jacobians, Hessian assembly and direction solves. The 64-world comparison switches thread and queue scheduling. All outcomes remain visible, with contact checks over 80 substeps, per-carton handoff history and wrist signals. Compare each experimental group separately because logging differs. Throughput includes unsuccessful transitions."),
                table(t(["轮次", "配置", "任务通过", "转移/s", "位置 RMS mm", "腕力 RMS N", "腕力峰差 N", "独占"],
                        ["Run", "Preset", "Task passed", "Transitions/s", "Position RMS mm", "Wrist RMS N", "Peak wrist difference N", "Exclusive"]),
                      rows(ablations + batches)),
                table(t(["组", "对照", "候选", "合格倍率", "拒绝项"],
                        ["Group", "Control", "Candidate", "Qualified ratio", "Rejections"]),
                      ((code(p["group"]), code(p["baseline"]), code(p["candidate"]),
                        "—" if p["speedup"] is None else f'{p["speedup"]:.3f}×',
                        ", ".join(p["rejected_by"]) or t("通过", "Passed")) for p in comparisons)),
                t("batch3 第四轮的一个世界在末步丢失持续支撑，尽管位置接近且此前已合格六盒。第五轮检测到其他进程使用显卡。这组不报告合格倍率。最大腕力差超过 10 N，位置 RMS 和成功数不足以验证力反馈保真度。128 世界插盒短窗也保留一次自动重置，新增逐子步诊断用于追踪同类问题。单世界吞吐接近平均实时，个别周期仍超过 40 ms。",
                  "One world in batch3 run four lost continuous support on the last step despite close poses and a previous six-carton score. Run five detected another GPU process. This group has no qualified ratio. Peak wrist differences exceed 10 N, so position RMS and successes alone cannot validate force feedback. A 128-world insertion window also retains an automatic reset, with new substep diagnostics to investigate related events. Single-world throughput approaches average real time, while individual cycles still exceed 40 ms."))
        yield "results", t("轨迹、对照与策略评估", "Rollouts, controls and policy evaluation"), join(
            "### " + t("4.1 双精度与 CUDA 对照", "4.1 double precision and CUDA"),
            t(f"五条指令在 CPU 与 GPU 各积分一次。两端使用相同的 25 Hz 动作，每个周期刷新 80 次碰撞。三种失效中有 {aligned} 种的事件、纸盒与时刻完全一致。位置差按托盘和十个商品盒刚体原点统计。最后一列为 GPU 自由树线动量残差最大分量换算的力。",
              f"Each of five command streams ran on CPU and CUDA. Both use 25 Hz actions with 80 collision updates per cycle. Event, carton and timestamp matched for {aligned} of the three failure modes. Position differences cover the tray and ten carton origins. The final column gives the maximum axis-equivalent force residual from free-tree linear momentum on CUDA."),
            table(t(["轨迹", "步数", "事件", "合格 CPU / GPU", "RMS / mm", "最大 / mm", "残差 / mN"],
                    ["Trace", "Steps", "Event", "Accepted CPU / GPU", "RMS / mm", "Max / mm", "Residual / mN"]),
                  (paired(r) for r in current["references"] if r["engine"]=="newton-" + current["benchmark"]["training_preset"].replace("_", "-"))),
            t(f"跌落轨迹多保持一次伺服目标，在 {off_table:.2f} s 越桌终止。最大位置差为 {dropped['max_position_mm']:.2f} mm，出现在 {dropped['max_position_time_s']:.2f} s 的 {dropped['max_position_object']}。同帧出现失效无法证明接触力和位姿完全一致。负例的核验通过指复现指定失效。倾倒和搭桥保留恢复机会。冻结开盘策略在 4.1 CPU 成功 59/64，固定与随机动作分别为 40/64、6/64。",
              f"The drop replay holds the servo targets for one extra cycle and ends off table at {off_table:.2f} s. The largest position difference was {dropped['max_position_mm']:.2f} mm for {dropped['max_position_object']} at {dropped['max_position_time_s']:.2f} s. Matched event timing does not guarantee equal poses or forces. A negative check passes by reproducing the intended event. Tip and bridge keep recovery possible. The frozen opening policy scored 59/64 on 4.1 CPU, versus 40/64 fixed and 6/64 random."),
            source(t("设备计分、吞吐与退化接触复核", "CUDA scoring, performance and degenerate contacts"),
                   "runners/stone/" + t("GPU.zh.md", "GPU.md")),
            source(t("九段同步视频", "Nine synchronized excerpts"), current["clock"]["comparison"]["source"]) + " · " +
            source(t("逐帧时间和误差", "Per-frame time and error"), current["clock"]["comparison"]["frame_map"]),
            t("左侧为 CPU，右侧为 CUDA。逐帧表将剪辑时间对应到原始动作步。画面标注托底与十只盒子中最大的中心位置差。",
              "CPU is on the left and CUDA on the right. The frame map links edited playback to original action steps. Labels show the largest center distance over the base panel and ten cartons."),
            contact_checks(),
            numerical_checks(),
            performance_checks(),
            "### " + t("25 Hz 控制按期率", "Meeting 25 Hz control deadlines"),
            t("固定每 40 ms 放行一个动作，完成设备计分和同步后取时。每轮均需执行全部动作，前面步骤积压的时间计入迟到。此处独立测量控制期限，排除策略推理和渲染。",
              "Release one action every 40 ms and timestamp completion after scoring and GPU synchronization. Execute every action. Count the backlog from earlier steps. These separate deadline trials exclude policy inference and rendering."),
            table(t(["轮次", "任务通过", "按期步数", "按期率", "执行 P95 ms", "连续超时峰值", "最大迟到 ms"],
                    ["Run", "Task passed", "On time", "On-time rate", "Active P95 ms", "Longest late streak", "Max late ms"]),
                  ((code(x["group"] + "/" + str(x["repeat"])), t("是","Yes") if x["passed"] else t("否","No"),
                    f'{v["on_time"]}/{v["steps"]}', f'{v["on_time_pct"]:.2f}%', f'{v["active_p95_ms"]:.2f}',
                    v["longest_late_streak"],f'{v["max_late_ms"]:.2f}')
                   for x in measurements.get("realtime", []) for v in [x["deadlines"]])),
            "### " + t("3.17 原始轨迹与影片", "3.17 reference drives and films"),
            t("五条参考共享模型和初态。最后一列为独立 XML 重算的单轴等效力残差峰值。点击事件和残差查看原记录。",
              "The five references share a model and initial state. The last column shows peak per-axis equivalent force residuals from independent XML integration. Events and residuals link to the records."),
            table(t(["轨迹", "步数", "时长 / s", "合格盒数", "事件", "Gym 末态", "残差 / mN"],
                    ["Trace", "Steps", "Time / s", "Accepted", "Event", "Gym status", "Residual / mN"]),
                  map(trial, protocol["references"])),
            "### " + t("斜折翼如何改变展开顺序", "How gussets change the opening sequence"),
            t(f"匹配短端约 40° 的时刻，旧四板模型的长边为 {old:.1f}°，带斜折翼的模型为 {new:.1f}°。两版腕动作不同，画面只比较响应。左右源时钟分别保存在 CSV 中。",
              f"At a short-end angle near 40°, the long wall is at {old:.1f}° with four panels and {new:.1f}° with gussets. Wrist commands differ, so compare responses only. The CSV retains both source clocks."),
            "!" + source(t("短端折角匹配的角部特写", "Corner at matched end angle"), clips["corner"]["thumbnail"]),
            clip_links("corner"),
            "### " + t("只改腕动作的对照", "Intervening on wrist commands"),
            t("左为原轨，右为对照。每帧推进一个 40 ms 控制窗，按 10 fps 慢放。掉落原轨在越桌后定格，右侧再运行 2 s。CSV 标出定格帧。",
              "The original runs on the left and the control on the right. Each frame advances 40 ms at 10 fps playback. The drop freezes at off-table termination while its control continues for 2 s. Held frames are flagged in the CSV."),
            table(t(["原轨", "动作修改", "仿真对照与读数"], ["Trace", "Command edit", "Simulation and readings"]),
                  ((source(name, f"evidence/stone/{name}-controls.json"), code(protocol["controls"][name]), clip_links(name))
                   for name in ("tip", "bridge", "drop"))),
            "### " + t("3.17 双腕撑开子任务", "3.17 two-handed opening subtask"),
            table(t(["策略", "成功", "越界", "其他失败", "平均回报"], ["Policy", "Success", "Invalid", "Other misses", "Mean return"]),
                  ((label, f'{m["success"]}/{m["episodes"]}', m["invalid"], m["clean_miss"], f'{m["mean_return"]:.3f}')
                   for key, label in [("policy", t("拟合 Q 迭代", "Fitted Q iteration")), ("blind", t("固定动作", "Fixed pair")), ("random", t("随机动作", "Random"))]
                   for m in [metrics[key]])),
            t("脚本接近后只学习深度和跟随弧长。开盘验收要求松手后空盘持续自立至少 0.5 s。六盒主片由参考控制器生成。",
              "After a scripted approach the policy learns depth and arc length. The empty tray must remain open for at least 0.5 s after release. The six-carton film uses a reference controller."))
        yield "reproduce", t("从初态复现", "Reproduce from reset"), join(
            source(t("安装、训练与复现指南", "Setup, training and replay"), guide) + " · " +
            source(t("五次复跑与四组动作干预", "Five reruns and four interventions"), evidence["reruns"]["href"]),
            t("4.1 使用 Python 3.12。下列命令从仓库根目录开始，先核验存档，再在 CUDA 上执行完整视频时序动作。",
              "Use Python 3.12 for 4.1. From the repository root, verify the archive and run the full video-paced sequence on CUDA."),
            f"```shell\ncd runners/stone\npython -m pip install -r requirements-gpu.txt\npython -m stone.gpu.evidence check\npython -m stone.gpu.bench run --preset {benchmark['training_preset']} --modes paced --out ./gpu41\n```",
            t("复算原 3.17 记录时使用独立的 Python 3.14 环境，从仓库根目录运行。每次复算指定新输出目录。只回放腕动作，不读入物体状态。",
              "To reproduce 3.17 use a separate Python 3.14 environment at the repository root. Choose a fresh directory for each replay. Supply only wrist commands during integration."),
            "```shell\ncd runners/stone\npython -m pip install -r requirements-3.17.txt\n" +
            "\n".join(protocol["reproduction"][:3]) + "\n```",
            plain(video["projection_scope"]))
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

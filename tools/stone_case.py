"""Stone-only film, clocks, optical comparison and engineering report sections."""
from collections import Counter
from pathlib import PurePosixPath
from xml.etree import ElementTree

import workflow
from common import ROOT, parse
from film import timeline
from validation import csv_rows, require

ID, BATCH = "C10", "stone"
TEMPLATE = "stone.jinja"
MANIFEST = "evidence/stone/files.json"
ANCHORS = ("stone", "comparison", "trajectories", "results", "gaps", "versions",
           "replays", "campaign", "schema-example", "solver", "angle", "joint-film",
           "big", "pose-time", "angle-value", "angle-desc", "old-angle", "new-angle", "match")
VIEWS = {
    "01": "stone", "02": "comparison", "03": "solver", "04": "results", "05": "schema-example",
    "06": "schema-example", "07": "comparison", "08": "comparison", "09": "versions",
    "10": "trajectories", "11": "trajectories", "12": "campaign", "13": "results", "14": "results",
}
HERO = "assets/insert.webp"

POSES = [
    ("fold", "折平", "双腕接近短端", "两腕接近内折的纸托短端"),
    ("lift", "撑开", "长边先起", "两腕推向短端，长边通过橙色角片先翻起"),
    ("hold", "卸载", "空托自持", "指垫离开纸板，四壁保持直立"),
    ("insert", "斜插", "末盒入缝", "左腕拨出空隙，右腕夹住第六盒"),
    ("pack", "整理", "两侧扶正", "两腕在装满的纸托外整理纸盒"),
    ("release", "撤手", "检查支撑", "撤手后六盒留在托内，画面仅保留纸托和六盒"),
]
CHAPTERS = [
    (
        "任务",
        "task",
        "怎样才算完成？",
        "抽出顶托，独立撑开，完成六次载荷交接，再撤手检查。允许改变腕部路径。",
        "01 10 11",
    ),
    (
        "实体与状态",
        "entities",
        "哪些部分需要独立运动？",
        "纸托整体自由移动。四壁、角片和接缝各自承担传力，长边能弯，盒侧能压缩。",
        "02 07 09",
    ),
    (
        "物理过程与响应",
        "physics",
        "短端受推，为什么长边先起？",
        "假设斜折角片在两壁间传力。固定短端角度检查长边，再撤手检查回弹。若强制同步翻起，就无法检验这条假设。",
        "02 03 04 07",
    ),
    (
        "交互过程",
        "stages",
        "谁在什么时刻承重？",
        "记录指垫夹持、提离、转运与落底。盒子失触后，盘沿、桌面或另一只腕都可能接管支撑。",
        "01 02 11",
    ),
    (
        "标定",
        "calibration",
        "哪些参数能用视频确定？",
        "色带消退给出先后与时差。角片、折痕和接缝可能产生相似折角，需要加载和卸载力矩把它们区分开。",
        "05 06 07 08",
    ),
    (
        "验收",
        "acceptance",
        "交付范围到哪里？",
        "分别评价任务可行性、物理、防作弊、标定、成功与失败机理、RL 有效性。限定配置和用途，保留失败分母。",
        "03 10 11 12 13 14",
    ),
]
CLIPS = {
    "success": (
        "完整参考",
        "六次交接，最后撤手",
        "从叠放的折托开始。先让空托自立，再放五盒，拨开空隙，斜插末盒。",
        "只输入腕爪动作。跟踪每盒从指垫到托底的承重变化。白色机械臂为示意。",
    ),
    "tip": (
        "越沿倾倒",
        "横向推入后失触",
        "盒体失去夹持，左侧出现二次支撑，盒体绕支点倾覆。",
        "去掉水平运动分量，再看倾覆是否消失。",
    ),
    "bridge": (
        "横搭",
        "托沿和桌面共同承重",
        "浅夹后盒体没有完全提离，横在桌面与盘沿之间。",
        "从同一初态改成直提。接缝数值超限的试次单列无效。",
    ),
    "drop": (
        "高位掉落",
        "腕部转出时丢失夹持",
        "盒子离开指垫，随后越过桌沿。触地和损伤超出模拟范围。",
        "夹距保持一致，取消俯转，重新检查失触。",
    ),
    "gpu": (
        "CPU / GPU",
        "相同腕爪指令，逐帧核对",
        "左侧为 MuJoCo CPU，右侧为 Newton / MJWarp。检查展开、插入与三种失败。",
        "这是运行包的 sat_bidir 对照。下方的分组加速与训练数据来自后续实验。",
    ),
}


def observations(sources, data, case):
    """Normalize the legacy archive after workflow validation pinned every source."""
    def load(key):
        return parse(sources[key]["path"])

    def audit(planned, outcomes):
        return dict(planned=planned, tested=len(outcomes), violations=outcomes.count(False))

    cpu = load("cpu")
    files = parse(MANIFEST)["files"]

    def pinned(path):
        return path in files and workflow.hash_file(ROOT / path) == files[path]

    outputs = {n: row["outputs"] or {} for n, row in data["steps"].items()}
    protocol = load("protocol")
    inputs, clock, env = protocol["inputs"], protocol["clock"], protocol["environment"]
    refs = {r["mode"]: r for r in protocol["references"] if r["engine"] == "mujoco-41"}
    geometry = load("geometry")["full"]
    fixture = geometry["check"]
    scene = inputs["scene"]
    bound = (protocol["version"] == case["version"] and scene == sources["model"]["path"]
             and inputs["xml_sha256"] == sources["model"]["sha256"] == geometry["sha256"]
             and inputs["fingerprint"] == geometry["fingerprint"])
    if bound:
        yield ["geometry", "model", "protocol"], "Free trays, free cartons, contact surfaces and hand-only drives", {
            "prototype_geometry": audit(4, [fixture["free_trays"] == 11, fixture["free_cartons"] == 10,
                                            fixture["contact_surfaces_checked"] == 150,
                                            fixture["actuator_targets"] == "hands_only" and geometry["nmocap"] == 0]),
        }
        xml = ElementTree.parse(ROOT / scene)
        meshes = {"assets/" + m.attrib["file"] for m in xml.findall("asset/mesh[@file]")}
        assets = load("body")
        # Archive keys use forward slashes on every host.
        folder = PurePosixPath(sources["body"]["path"]).parent
        if meshes and meshes == {k for k in assets if k.endswith(".stl")}:
            checks = [assets[k]["source"].startswith("https://") and bool(assets[k]["git_blob"])
                      and pinned(str(folder / k)) and files[str(folder / k)] == assets[k]["sha256"] for k in meshes]
            yield ["body", "model"], "2F-85 mesh files matched to model references and upstream digests", {
                "visual_assets": audit(len(meshes), checks),
            }
        priors = outputs["06"].get("priors", [])
        # The loss event is an inferred outcome, never a simulation input.
        parameters = [p for p in priors if p["id"] != "loss_event"]
        if (pinned(inputs["config"]) and len(parameters) == 19
                and {p["calibration_id"] for p in priors} == {g["id"] for g in case["calibration"]}
                and all("config" in p["evidence_ids"] and p["value"] is not None and p["kind"] != "unidentified"
                        for p in parameters)):
            config = parse(inputs["config"])
            if all(config.get(p["id"]) == p["value"] for p in parameters):
                checks = [bool(p["nominal"]["en"] and p["unit"]) for p in parameters]
                yield ["config", "model", "protocol"], "Declared numeric inputs matched to the scene configuration, excluding the loss event", {
                    "prior_sources": audit(19, checks),
                }
                opt = xml.find("option").attrib
                if (all(opt[k] == env[k] for k in ("solver", "integrator", "cone"))
                        and float(opt["timestep"]) == clock["step_s"] and inputs["initial_qpos_sha256"]
                        and all(t["initial_qpos_sha256"] == inputs["initial_qpos_sha256"] for t in cpu["trials"])):
                    yield ["model", "config", "protocol", "cpu"], "Configured inputs, solver settings and common reset", {
                        "prototype_parameters": audit(19, checks),
                    }

    sweeps = load("legacy")["perturbations"]
    runs = [r for group in sweeps.values() for r in group.values()]
    if (set(sweeps) == {"closed_0.01", "open_0.01", "stress_0.08"}
            and all(set(g) == {"success", "tip", "bridge", "drop"} for g in sweeps.values())
            and all(r["n"] == sum(r["outcomes"].values()) == r["matches"] + r["valid_other"] + r["rejected"]
                    for r in runs)):
        rejected = sum(r["rejected"] for r in runs)
        changed = sum(r["valid_other"] for r in runs)
        yield ["legacy"], f"3.17 sensitivity sweep · {changed} changed, {rejected} rejected. Checks trial accounting only", {
            "sensitivity_sweep": audit(12, [r["n"] == 8 for r in runs]),
        }

    form = list(csv_rows(sources["form"]["path"]))
    if (outputs["08"] and outputs["05"] and "form" in data["steps"]["08"]["evidence_ids"]
            and all(g["additional_test"] and g["reject_if"] for g in case["calibration"])
            and form and {"specimen_id", "condition", "split", "instrument_id", "sigma"} <= form[0].keys()
            and {(r["signal"], r["unit"]) for r in form} == {(c["key"], c["unit"]) for c in case["channels"]}):
        yield ["form"], outputs["08"]["experiment"]["en"] + " Channel plan only", {
            "experiment_design": audit(len(case["channels"]), [bool(c["instrument"]) for c in case["channels"]]),
        }

    native = load("native")
    benchmark = protocol["benchmark"]
    baseline = native["baseline"]
    budget = outputs["03"].get("budget", {})
    for candidate in native["candidates"]:
        if (candidate["name"] != native["selected"] or native["selected"] != benchmark["native_preset"]
                or native["objective"] != benchmark["objective"] or native["gpu"] != budget.get("hardware")
                or len(baseline) != len(candidate["runs"])):
            continue
        paired = ("seed", "scenario", "versions", "action_sha256", "initial_sha256", "scene_sha256", "steps", "gpu")
        checks = []
        for a, b in zip(baseline, candidate["runs"]):
            if not all(a[k] == b[k] for k in paired) or a["scene_sha256"] != inputs["fingerprint"]:
                break
            checks.append(b["rtf"] > a["rtf"] and all(
                r["valid"] and r["event_match"] and r["termination_match"] and r["passed"]
                and r["reduction"] == "off" and r["dt_ms"] == budget["dt_ms"] for r in (a, b)))
        else:
            n = native["repeats"] * len(native["seeds"])
            yield ["native", "protocol"], "Native contacts · paired speed, events and termination, fixed time step", {
                "acceleration_regression": audit(n, checks),
            }
            if outputs["14"] and benchmark["objective"]["preserve_timestep"] and not benchmark["objective"]["allow_contact_reduction"]:
                yield ["native", "protocol"], outputs["14"]["invariants"]["en"] + " Native comparison only", {
                    "baking_limits": audit(n, [r["dt_ms"] == budget["dt_ms"] and r["reduction"] == "off"
                                               for r in candidate["runs"]]),
                }

    clocks = [r["deadlines"] for r in load("sat")["clock"] if r["valid"]]
    if clocks and budget.get("deadline_ms") and all(d["period_ns"] == budget["deadline_ms"] * 1e6 for d in clocks):
        yield ["sat", "protocol"], "40 ms control budget · phase timing coverage, including late steps", {
            "cost_profile": audit(2, [all(sum(p[k] for p in d["phases"].values()) == d[k]
                                          for k in ("steps", "on_time")) for d in clocks]),
        }

    for name, run in load("precision")["summary"].items():
        if run["poses"] and run["before"] and run["restarts"] and run["controls"]:
            checks = [run["after"] == run["new_guards"] == 0,
                      run["controls_passed"] == run["controls"], run["restarted"] == run["restarts"]]
            yield ["precision"], name, {"solver_extensions": audit(3, checks)}

    gpu = [s for mode in load("pairs")["modes"].values() for s in mode["schedules"].values()]
    yield ["pairs"], "GPU paired interventions", {
        "numerical_validity": dict(planned=80, tested=sum(s["attempts"] for s in gpu),
                                   violations=sum(s["invalid"] for s in gpu)),
    }
    span = load("optical")["held_out_terminal_span"]
    yield ["optical"], "Held-out top-to-rim span, optical diagnostic only", {
        "geometry_alignment": dict(samples=span["samples"], unit="ratio", value=span["sim_ratio"],
                                   min=span["range"][0], max=span["range"][1]),
    }
    grid = {(mode, dt) for mode in refs for dt in (0.5, 0.25, 0.125)}
    if (len(grid) == 15 and all(len(rows) == len(grid) and {(r["mode"], r["dt_ms"]) for r in rows} == grid
                                for rows in (cpu["trials"], cpu["results"]))):
        checks = [t["initial_qpos_sha256"] == inputs["initial_qpos_sha256"]
                  and refs[t["mode"]]["commands_sha256"] == t["actions_sha256"] and not t["external_force"]
                  and t["executed"] == t["planned"] == refs[t["mode"]]["steps"] for t in cpu["trials"]]
        positive, negative = [], []
        for r in cpu["results"]:
            ref = refs[r["mode"]]
            valid = (r["valid"] and r["mechanism"] and r["outcome"] == ref["outcome"]
                     and r["packed"] == ref["packed"] and r["steps"] == ref["steps"])
            if ref["outcome"] == "success":
                positive.append(valid)
            else:
                negative.append(valid and bool(r["events"]) and all(
                    r["events"][0][k] == ref["events"][0][k] for k in ("event", "box")))
        yield ["cpu", "protocol"], "MuJoCo 4.1 CPU · three time steps", {
            "reset_drive": audit(15, checks),
            "success_replays": audit(6, positive),
            "failure_replays": audit(9, negative),
        }
        if sources["scoring"]["path"] in protocol["gates"]["source"]:
            yield ["cpu", "protocol", "scoring"], "Packing, release and distinct failure events", {
                "task_predicates": audit(15, positive + negative),
            }

    controls = load("controls")
    pairs = []
    seen = set()
    for pair in controls["pairs"]:
        mode = pair["mode"]
        key = (mode, pair["dt_ms"])
        if key not in grid or key in seen or mode not in protocol["controls"]:
            continue
        seen.add(key)
        trials = [t for t in controls["trials"] if t["mode"] == mode and t["dt_ms"] == pair["dt_ms"]]
        if len(trials) != 2 or [t["treatment"] for t in trials] != ["original", protocol["controls"][mode]]:
            continue
        a, b = trials
        if (a["initial_sha256"] == b["initial_sha256"] and a["action_sha256"] != b["action_sha256"]
                and all(not t["external_force"] and t["steps"] == t["planned"] for t in trials)):
            pairs.append(pair["valid"] and pair["observed"] == [t["observation"]["witnessed"] for t in trials]
                         == [True, False])
    yield ["controls", "protocol"], "CPU matched starts with a single action edit", {
        "prototype_controls": audit(12, pairs), "interventions": audit(12, pairs),
    }

    api, rewards = [], []
    for ref in refs.values():
        if not pinned(ref["gym"]):
            continue
        run = parse(ref["gym"])
        if (run["env"] != env["gym_id"] or run["mujoco"] != env["mujoco"]
                or run["gymnasium"] != env["gymnasium"] or run["commands_sha256"] != ref["commands_sha256"]):
            continue
        api.append(run["mode"] == ref["mode"] and run["steps"] == ref["steps"]
                   and run["exact_sensor_and_reward_float32"])
        rewards.append(run["exact_sensor_and_reward_float32"]
                       and all(run[k] == ref[k] for k in ("terminated", "truncated", "demonstration_cut"))
                       and all(run["info"][k] == ref[k] for k in ("outcome", "packed")))
    yield ["cpu", "protocol", "starts"], "MuJoCo 4.1 Gym · sensor, reward and end flags against five references", {
        "environment_api": audit(5, api), "reward_termination": audit(5, rewards),
    }
    if bound and geometry["nu"] == 14 and protocol["units"] and protocol["axes"] and inputs["controls"]:
        yield ["protocol", "model", "tensor", "cpu"], f"14 actions at {clock['control_hz']} Hz · Gym sensor checks", {
            "control_interface": audit(5, api),
        }

    for name, run in load("diagnostics")["schedules"].items():
        m = run["mixed"]
        if m["worlds"] > 1 and m["reset_counts"].get("invalid_contact"):
            yield ["diagnostics"], name, {
                "fault_isolation": audit(2, [m["matched_reset"], m["matched_termination"]]),
            }
            if bound and m["reset_counts"].get("off_table") and m["reset_counts"].get("success"):
                yield ["diagnostics", "geometry", "cpu", "protocol"], name + " · invalid contact vs off-table loss and success", {
                    "shortcut_controls": audit(4, [fixture["actuator_targets"] == "hands_only",
                                                   not fixture["payload_gravity_compensation"],
                                                   not any(t["external_force"] for t in cpu["trials"]),
                                                   m["matched_termination"]]),
                }

    job = workflow.references(outputs["13"].get("campaigns", [])).get(data["candidate"])
    launches = load("launches")
    if (job and launches["study_sha256"] == sources["strict"]["sha256"]
            and outputs["12"] and {"launches", "strict"} <= set(job["evidence_ids"])
            and job["preset"] in launches["complete_run_settings"] and env["cuda_training"] == "stone.gpu.tensor.TensorEnv"):
        runs = [r for r in launches["runs"] if r["preset"] == job["preset"]]
        tensor = sources["tensor"]["path"]
        gpu_dir = PurePosixPath(tensor).parent
        engine, learner = str(gpu_dir / "engine.py"), str(gpu_dir / "learn.py")
        if (all(pinned(path) for path in (engine, tensor, learner))
                and {r["id"] for r in runs} == {r["id"] for r in job["runs"]}
                and all(r["worlds"] == job["worlds"] for r in runs)):
            # Check the archived interface and policy call, without executing the submitted code.
            sensors, api, policy = [(ROOT / path).read_text(encoding="utf-8") for path in (engine, tensor, learner)]
            if ("self.obs = wp.empty((count, 54)" in sensors and "self.qadr, self.vadr, self.obs" in sensors
                    and "return self.engine.obs, k.reward, k.terminated, k.truncated, self.info" in api
                    and "obs = wp.empty((updates * horizon, n, 54)" in policy
                    and "[seed, j, std, obs[j], weights[epoch], noise, actions]" in policy):
                label = f"{data['target']} · {job['preset']} · 54 policy inputs, diagnostics returned separately"
                hashes = load("strict")["files"]
                yield ["tensor", "protocol", "launches", "strict"], label, {
                    "observation_access": audit(len(job["runs"]), [hashes.get(r["source"]) == r["sha256"] for r in runs]),
                }

    speed = load("throughput")["parallel"]
    a, b = speed["counts"]
    if (not speed["rejected_by"] and a["worlds"] == b["worlds"]
            and a["completed"] == a["attempts"] == b["completed"] == b["attempts"]
            and len(a["per_s"]) == len(b["per_s"])):
        yield ["throughput"], "64-world replay · steps/s", {
            "paired_throughput": dict(pairs=len(a["per_s"]), baseline_per_s=speed["baseline_per_s"],
                                      candidate_per_s=speed["candidate_per_s"]),
        }


def exhibit():
    record = parse("cases/C10/workflow.json")
    case = workflow.validate(record)["zh"]
    workflow_path = "evidence/stone/workflow/"
    media = parse("evidence/stone/media.json")["clips"]
    clocks = list(csv_rows(media["corner"]["clock"]))
    angles = [
        [
            round(float(r[k]), 2)
            for k in ("old_short_deg", "old_long_deg", "new_short_deg", "new_long_deg")
        ]
        for r in clocks
    ]
    require(len(angles) == media["corner"]["frames"], "incomplete angle clock")
    optical = parse("evidence/stone/image-priors.json")
    speeds = parse(workflow_path + "throughput.json")["parallel"]
    cpu = parse(workflow_path + "cpu.json")["results"]
    controls = parse(workflow_path + "controls.json")["pairs"]
    pairs = parse(workflow_path + "pairs.json")["modes"]
    gpu = [row for group in pairs.values() for row in group["schedules"].values()]
    pose_doc = parse("tools/figures/poses.json")
    require(
        pose_doc["trajectory_sha256"] == media["success"]["trajectory_sha256"],
        "pose provenance",
    )
    times = {
        k: v["step"] * pose_doc["timestep_s"] for k, v in pose_doc["poses"].items()
    }
    results = record["steps"]["13"]["outputs"]
    campaigns = {
        r["id"]: {
            **r,
            **workflow.metrics(r),
            "grade": workflow.grade(r, record["target"]),
            "qualified": workflow.qualified(r, record["target"]),
        }
        for r in results["campaigns"]
    }
    criteria = [
        "worlds",
        "steps",
        "seeds",
        "interruptions",
        "recovery",
        "invalid_used",
        "memory",
        "updates",
        "randomization",
    ]
    reasons = [
        "并行数",
        "环境步",
        "种子",
        "零中止",
        "恢复率",
        "无效数据隔离",
        "显存趋势",
        "有效更新",
        "随机化",
    ]
    for row in campaigns.values():
        row["failed"] = [
            label for k, label in zip(criteria, reasons) if row["grade"][k] is False
        ]
        row["unverified"] = [
            label for k, label in zip(criteria, reasons) if row["grade"][k] is None
        ]
    opening = workflow.references(results["evaluations"])["opening"]["results"]
    clip_items = {}
    for key, (label, title, action, control) in CLIPS.items():
        m = (
            media[key]
            if key != "gpu"
            else dict(
                source="evidence/stone/cpu-cuda.mp4",
                thumbnail="assets/cpu-cuda.jpg",
                clock="evidence/stone/cpu-cuda.csv",
                duration_s=36.28,
            )
        )
        duration = round(m["duration_s"])
        clip_items[key] = dict(
            label=label,
            title=title,
            action=action,
            control=control,
            src=m["source"],
            poster=m["thumbnail"],
            clock=m["clock"],
            duration=f"{duration // 60:02d}:{duration % 60:02d}",
        )
    return dict(
        review="cases/C10/REVIEW.zh.html",
        poses=POSES,
        chapters=CHAPTERS,
        record=record,
        case=case,
        counts=Counter(x["status"] for x in record["steps"].values()),
        media=media,
        angles=angles,
        optics=optical,
        speeds=speeds,
        cpu_total=len(cpu),
        cpu_good=sum(r["mechanism"] and r["valid"] for r in cpu),
        pairs_total=len(controls),
        pairs_good=sum(r["passed"] for r in controls),
        gpu_totals={
            k: sum(x[k] for x in gpu) for k in ["passed", "attempts", "invalid"]
        },
        times=times,
        candidates=campaigns,
        selected=campaigns[record["candidate"]],
        opening=opening,
        clips=clip_items,
        phases=timeline(case)["phases"],
        prior=workflow.references(record["steps"]["06"]["outputs"]["priors"])[
            "crease_k"
        ],
    )


def intro(t, source, lang):
    from reports import link

    return [
        (t("当前训练环境使用 MuJoCo 4.1.0。原始影片和参数扫描保留 3.17.0 时钟。性能与误差见",
           "The current runner uses MuJoCo 4.1.0. The archived films and sweeps retain the 3.17.0 clock. See the ") +
         source(t("4.1 迁移与 Newton / MJWarp GPU 报告", "4.1 migration and Newton / MJWarp GPU report"),
                "runners/stone/" + t("GPU.zh.md", "GPU.md")) + t("。", ".")),
        (t("归档运行包默认使用 sat_bidir。补充实验的 sat_edges_ridge_grouped 使用另一份实现，详见",
           "The archived runner defaults to sat_bidir. The sat_edges_ridge_grouped experiments used a separate build. See the ") +
         link(t("跨团队验收报告", "cross-team assessment"), f"ACCEPTANCE.{lang}.md") + t("。", ".")),
    ]


def report_sections(c, t, source, evidence):
    from reports import code, join, number, plain, table

    video = c["video"]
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

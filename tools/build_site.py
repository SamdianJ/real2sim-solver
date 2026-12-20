"""Render the static methods homepage and reusable diagram from the review contract."""

import argparse
from collections import Counter

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

import workflow
from build import compare
from common import ROOT, REPO, parse
from film import timeline
from validation import csv_rows, require
from workflow_model import LEVELS, STATES, STEPS, TEAMS

TEAM_NAMES = {
    **{t: x["zh"] for t, x in TEAMS.items()},
    "calibration": "Calibration",
    "modeling": "建模",
    "task_rl": "Task / RL",
}
# Short labels fit the nodes. The detail drawer uses the unabridged handoff contract.
LABELS = {
    "01": (
        "任务与工艺",
        "工艺要求表",
        "抽出顶托、先撑开再装六盒。首盒能否辅助撑开，仍需工艺确认。",
    ),
    "02": (
        "关键物理响应",
        "传力路径与读数",
        "短端受推，角片带动长边。把两边的展开次序写成可检查的响应。",
    ),
    "03": (
        "模型与预算",
        "模型边界与试验计划",
        "要同时复核折角、折矩、末态跨度和运行时间。显存上限仍待约定。",
    ),
    "04": (
        "求解器能力",
        "基线与最小反例",
        "用相同初态重放横搭时的几何超限。分开验证接触精度和分组调度。",
    ),
    "05": (
        "参数可辨识性",
        "参数与激励表",
        "相同折角可以对应不同折矩。加一次卸载，区分角片传力与主折痕刚度。",
    ),
    "06": (
        "先验与 UQ",
        "名义值与可信区间",
        "折痕参数有模型名义值。缺少实测范围，先保留未知。",
    ),
    "07": (
        "物理原型",
        "可复跑的最小场景",
        "只驱动腕爪，让纸托自由响应。在相同短端角度下检查长边，再检查卸载后能否自立。",
    ),
    "08": (
        "实验与后验",
        "留出试验与残差",
        "同步测折角、力矩与回弹，换纸托做留出验证。当前未归档台架样本。",
    ),
    "09": (
        "场景与资产",
        "外观、碰撞与惯量",
        "精建时保留斜折角片、可弯长边与盒侧压缩。纸板刀模和胶线仍需拆件确认。",
    ),
    "10": (
        "本体与任务",
        "本体接口和计分规则",
        "双腕代理完成六次载荷交接，整臂可达性和驱动限值另行确认。",
    ),
    "11": (
        "参考与反例",
        "成功、失败和干预",
        "倾倒、横搭、掉落分别改变水平推力、提起方向、腕部俯仰，复核首个失效事件。",
    ),
    "12": (
        "RL 环境封装",
        "接口与隔离测试",
        "策略读取 54 维本体量，发出 14 维动作。物体全态留给审计。",
    ),
    "13": (
        "Rollout 验收",
        "逐配置记录与基线",
        "分组纯 GPU 训练仍有中止。撑托子任务的留出结果无法回答整盘策略能否成功。",
    ),
    "14": (
        "场景优化",
        "等价性与性能回归",
        "静态预计算和接触调度可以提速。保留失败样本，再跑相同轨迹、干预与训练。",
    ),
}
LANES = [
    ("A", "任务定义", "EGO", ["01", "02", "03"]),
    ("B", "仿真任务", "SIMULATION", ["04", "05", "06", "07"]),
    ("B", "仿真任务", "SIMULATION", ["08", "09", "10", "11"]),
    ("C", "训练环境", "RL ENV", ["12", "13", "14"]),
]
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


def stone_data():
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


def site_files():
    require(
        list(STEPS) == list(LABELS) == [n for *_, ids in LANES for n in ids],
        "diagram differs from workflow",
    )
    env = Environment(
        loader=FileSystemLoader(ROOT / "web"),
        undefined=StrictUndefined,
        autoescape=select_autoescape(default=True),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        repo=REPO,
        blob=REPO + "/blob/main/",
        review="cases/C10/REVIEW.zh.html",
        teams=TEAM_NAMES,
        steps=STEPS,
        labels=LABELS,
        lanes=LANES,
        poses=POSES,
        chapters=CHAPTERS,
        levels=LEVELS,
        states=STATES,
    )
    return {
        "assets/workflow.svg": env.get_template("flow.svg.jinja").render(inline=False)
        + "\n",
        "index.html": env.get_template("home.jinja").render(inline=True, **stone_data())
        + "\n",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    changed = compare(site_files(), not args.check)
    print(f"Homepage and workflow diagram · {changed} changed")

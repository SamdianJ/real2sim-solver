"""Recompute the four C16 event verdicts and sweep totals offline. Standard library only."""
import csv
import hashlib
import json
import math
from pathlib import Path

BASE = Path(__file__).resolve().parent


def read(name):
    return json.loads((BASE / name).read_bytes())


def table(name):
    with (BASE / name).open(encoding="utf8", newline="") as source:
        return list(csv.DictReader(source))


def check_trace(tag, rows, model, metrics):
    seq = [{k: float(v) for k, v in row.items() if k != "run"} for row in rows if row["run"] == tag]
    assert [r["frame"] for r in seq] == list(range(210))
    assert all(math.isfinite(v) for r in seq for v in r.values())
    assert all(abs(row["time_s"] - i / 30) < 1e-9 for i, row in enumerate(seq))
    first, last = seq[0], seq[-1]
    x, y, yaw = model["goal_xy_m_yaw_rad"]
    height = float(model["collision"][0]["size"].split()[2])
    contact = sum(r["thumb_N"] > .065 and r["other_three_N"] > .065 for r in seq[103:141])
    braces = [i for i in range(155, 210) if seq[i]["brace_N"] > .065]
    values = {
        "turn": last["yaw_deg"] - first["yaw_deg"],
        "shift": 1000 * (last["y_m"] - first["y_m"]),
        "end_mm": 1000 * math.hypot(last["x_m"] - x, last["y_m"] - y),
        "end_deg": abs(last["yaw_deg"] - math.degrees(yaw)),
        "max_tilt": max(r["tilt_deg"] for r in seq),
        "lift_mm": 1000 * (max(r["z_m"] for r in seq) - height),
        "grip": contact / 38,
        "brace": len(braces),
        "max_N": max(r["peak_N"] for r in seq),
    }
    for key, value in values.items():
        assert abs(value - metrics[key]) < 1e-7, (tag, key, value, metrics[key])
    ok = (metrics["finite"] and not metrics["warnings"] and values["max_N"] < 12 and
          values["turn"] >= 16 and values["shift"] < -21 and values["end_mm"] <= 8 and
          values["end_deg"] <= 4 and values["max_tilt"] <= 4 and values["lift_mm"] <= 3 and
          values["grip"] >= .70 and len(braces) >= 6)
    assert ok == metrics["pass"] == (tag in ("full", "halfstep"))
    print(tag, "task", ok, "opposition", contact, "brace", len(braces), "end_mm", round(values["end_mm"], 4))
    if tag == "medium813":
        assert contact == 38 and not braces and values["end_mm"] <= 8
    if tag == "full":
        assert braces[0] == 162


def main():
    protocol, audit, replay = read("protocol.json"), read("audit.json"), read("replay.json")
    for original in ("arm_records/box/audit.json", "inputs/box/source.json"):
        assert hashlib.sha256((BASE / Path(original).name).read_bytes()).hexdigest() == protocol["sha256"][original]
    assert hashlib.sha256((BASE / "protocol.json").read_bytes()).hexdigest() == read("inputs.json")["evidence/box/protocol.json"]
    assert audit["scene_sha256"] == protocol["sha256"]["scenes/box_arms.xml"]
    assert replay["MuJoCo"] == audit["engine"] == "4.1.0"
    assert replay["full"]["ctrl_sha256_f64le"] == replay["nocontact"]["ctrl_sha256_f64le"]
    robot = replay["robot_checks"]
    overruns = list(robot["joint_overruns"].values())
    assert len(overruns) == 5 and robot["steps_outside_range"] == 4064
    assert sum(x["count"] for x in overruns) == robot["joint_position_outside_range"] == 6376
    assert abs(max(x["peak_rad"] for x in overruns) - 0.00017617) < 1e-9
    assert not robot["control_outside_range"] and not robot["effort_outside_range"]
    assert robot["contact_counts"][2:] == [0, 0, 0]
    assert max(replay["substep_delta"].values()) == 0
    rows, model = table("trace.csv"), read("model.json")
    assert len(rows) == 840
    for tag in ("full", "halfstep", "nocontact", "medium813"):
        data = replay[tag]
        assert max(data["frame_delta"].values()) < 1e-9
        if tag == "medium813":
            metrics = replay["gym"]["failure"]["metrics"]
        else:
            assert data["steps"] == audit[tag]["steps"] == (16720 if tag == "halfstep" else 8360)
            metrics = data["metrics"]
            assert metrics == audit[tag]["metrics"]
        check_trace(tag, rows, model, metrics)
    for tag in ("full", "halfstep"):
        run = audit[tag]
        obj = run["objects"][0]
        assert abs(obj["mean_total_minus_weight_N"]) < .002
        assert obj["transfer_mean_support_N"] > .45 * obj["weight_N"]
        assert run["object_contact_metrics"]["f1"] > .89
        assert not run["step_warnings"] and run["peak_actuator_fraction"] < 1
        assert run["batched_max_delta"]["qpos"] < 1e-6
    assert audit["nocontact"]["peak_hand_on_object_N"] == 0
    assert replay["isolation"]["B_terminal_success"] and replay["isolation"]["invalid_actions_rejected"] == 3
    trials = table("perturbation.csv")
    groups = {"nominal": 1, "position_1mm": 41, "position_3mm": 36,
              "physical": 48, "small": 41, "medium": 36, "large": 36}
    assert len(trials) == 289 and all(r["case"] == "box" for r in trials)
    for name, expected in groups.items():
        group = [r for r in trials if r["condition"] == name]
        assert sorted(int(r["seed"]) for r in group) == ([811] if name == "nominal" else list(range(811, 859)))
        assert all(r["finite"] == "True" and int(r["warnings"]) == 0 for r in group)
        assert sum(int(r["success"]) for r in group) == expected
    print("Matched", len(trials), "rows,", sum(groups.values()), "successful tasks")


if __name__ == "__main__":
    main()

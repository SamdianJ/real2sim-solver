"""Check the C15 public extracts with the Python standard library."""
import csv
import hashlib
import json
import re
import struct
from pathlib import Path

BASE = Path(__file__).resolve().parent


def read(name):
    return json.loads((BASE / name).read_bytes())


def table(name):
    with (BASE / name).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def verify():
    original = read("sources.json")
    for file, path in {
        "protocol.json": "runners/flexwipe41/protocol.json",
        "input.json": "evidence/flexwipe41/reference/input.json",
        "nominal.json": "evidence/flexwipe41/glove_runs/dexumi/glove/run.json",
        "glove.json": "runners/flexwipe41/glove.json",
    }.items():
        assert hashlib.sha256((BASE / file).read_bytes()).hexdigest() == original[path]
    spec, model, nominal = read("protocol.json"), read("instrumentation.json"), read("nominal.json")
    study = read("study.json")
    assert study["design"]["protocol_sha256"] == nominal["protocol_sha256"]
    assert nominal["registration"]["rgb_sha256"] == read("input.json")["rgb_sha256"]
    assert study["design"]["schedule_sha256"] == original["runners/flexwipe41/glove.json"]
    assert study["design"]["controller_sha256"] == original["runners/flexwipe41/glove.py"]
    commands = table("actions.csv")
    assert len(commands) == 899
    packed = b"".join(struct.pack("<12f", *map(float, row.values())) for row in commands)
    assert hashlib.sha256(packed).hexdigest() == model["action_f32_sha256"]
    assert all(v["outside"] == 0 for v in model["ranges"].values())
    assert model["ranges"]["actuator_Nm"]["at_limit"] == 54 and not model["ik_clipped"]

    jobs = {(robot, mode, seed) for robot, mode, seed in study["jobs"] if mode != "glove-release"}
    trials = table("trials.csv")
    assert len(trials) == len(jobs) == 75
    assert {(r["robot"], r["mode"], int(r["seed"])) for r in trials} == jobs
    assert all(r[k] == "True" for r in trials for k in
               ("success", "arrays_exact", "summary_exact", "registration_features_exact"))
    assert sum(r["rgb_exact"] == "False" for r in trials) == 72
    assert next(r for r in trials if r["mode"] == "glove")["archive_sha256"] == nominal["archives"]["episode.npz"]

    results = read("replay.json")
    runs = {r["condition"]: r for r in results["runs"]}
    assert results["mujoco"] == nominal["mujoco"] == "4.1.0"
    assert len(runs) == len(results["runs"]) == 7
    for r in runs.values():
        assert r["ticks"] == r["steps"] * (80 if r["condition"] == "refine" else 40)
        assert r["observation_space_ok"] and r["passive"] and not r["warnings"]
        assert all(r["guards"].values())
        assert r["min_J"] > 0
    baseline = runs["replay"]
    assert baseline["qpos_f64_sha256"] == model["qpos_f64_sha256"]
    assert abs(baseline["return_sum"] - nominal["return_sum"]) < 1e-10
    assert baseline["events"] == nominal["events"] == runs["refine"]["events"]
    assert all(baseline["guards"][k] for k in ("length", "outside", "nan", "clock"))
    success, failure = spec["success"], spec["failure"]
    for mode in ("replay", "refine", "soft", "firm"):
        r = runs[mode]
        assert r["reason"] == "success" and r["terminated"] and not r["truncated"]
        tail = r["snapshots"][-success["withdraw_steps"]:]
        assert [x["k"] for x in tail] == list(range(894, 900))
        for x in tail:
            assert x["held"] and x["gap_m"] >= success["withdraw_m"] and x["panel_N"] < success["unloaded_N_lt"]
            assert min(x["upper"], x["lower"]) >= success["each_row_fraction"]
            assert (x["upper"] + x["lower"]) / 2 >= success["mean_row_fraction"]
            assert x["travel_m"] >= success["travel_m"] and x["loaded_s"] >= success["loaded_s"]
        for key, limit in (("peak_grip_N", "any_finger_N_gt"), ("panel_peak_N", "board_N_gt"),
                           ("unintended_N", "unintended_N_gt"), ("penetration_m", "penetration_m_gt"),
                           ("slip_m", "slip_since_grip_m_gt")):
            assert r["maxima"][key] <= failure[limit]
    soft, ref, firm = [runs[key]["min_width_first_176_m"] for key in ("soft", "replay", "firm")]
    assert soft < ref < firm
    disabled, idle, slippery = (runs[k] for k in ("no-contact", "idle", "slippery"))
    assert disabled["events"] == {"supported": 1} and disabled["maxima"]["coverage"] == 0
    assert disabled["reason"] == "action_prefix_ended" and not (disabled["terminated"] or disabled["truncated"])
    assert idle["truncated"] and not idle["terminated"] and idle["steps"] == spec["model"]["max_steps"]
    assert idle["maxima"]["coverage"] == 0 and slippery["terminated"] and not slippery["truncated"]
    assert baseline["last_reward"] > 0 and slippery["last_reward"] < 0
    mixed = read("mixed.json")
    assert mixed["qpos_f64_sha256"] == slippery["qpos_f64_sha256"]
    assert mixed["first_stop"] == slippery["reason"] == "grasp_overload"
    assert mixed["step"] == slippery["steps"] == 146
    assert mixed["prior_peak_N"] <= failure["any_finger_N_gt"] < mixed["terminal_peak_N"]
    assert all(mixed[k] for k in ("terminal_retained", "stopped_step_rejected",
                                  "invalid_rejected_at_reset", "other_unchanged", "other_matches_control"))

    manifest = read("../../evaluations/C15.json")
    text = (BASE / "AUDIT.md").read_text(encoding="utf8")
    counts = {}
    for block in text.split("\n### ")[1:]:
        metric = block.splitlines()[0].split(" · ")[1]
        counts[metric] = len(re.findall(r"^\d+\. ", block, re.MULTILINE))
    submitted = {k: v for record in manifest["evidence"] for k, v in record["measurements"].items()}
    assert counts.keys() == submitted.keys()
    for key, count in counts.items():
        assert submitted[key] == dict(planned=count, tested=count, violations=0), key
    print(f"C15 checked {len(trials)} archived evaluations, {len(runs)} controls and {len(counts)} audit populations")


if __name__ == "__main__":
    verify()

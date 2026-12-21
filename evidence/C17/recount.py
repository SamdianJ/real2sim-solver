"""Recount C17 using the public extracts and Python's standard library."""
import csv
import hashlib
import json
import math
from pathlib import Path

BASE = Path(__file__).resolve().parent


def read(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def table(name):
    with (BASE / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def check_trace(name, metrics, goals):
    trace = [{k: float(v) for k, v in r.items() if k != "run"}
             for r in table("trace.csv") if r["run"] == name]
    assert [r["frame"] for r in trace] == list(range(4, 174))
    assert all(math.isfinite(v) for r in trace for v in r.values())
    assert all(abs(r["time_s"] - (r["frame"] - 4) / 30) < 1e-9 for r in trace)
    checks = [metrics["finite"], metrics["warnings"] == 0,
              max(r["peak_N"] for r in trace) < 12,
              max(r["right_max_pair_N"] for r in trace[-9:]) < 0.065]
    spans = []
    for i, (start, stop) in enumerate([(24, 76), (106, 160)], 1):
        cup = f"c{i}_"
        window = [r for r in trace if start <= r["frame"] <= stop]
        airborne = [r["frame"] for r in trace if r[cup+"clearance_mm"] > 5]
        spans.append(airborne)
        clearance = max(r[cup+"clearance_mm"] for r in window)
        carried = sum(r["frame"] in airborne and min(r[cup+"thumb_N"], r[cup+"index_N"]) > 0.065
                      for r in window)
        peak = max(r[cup+"tilt_deg"] for r in trace)
        xy = [(r[cup+"x_m"], r[cup+"y_m"]) for r in trace]
        error = math.dist(xy[-1], goals[i-1]) * 1000
        drift = math.dist(xy[-1], xy[-9]) * 1000
        checks.extend([clearance > 12, carried >= 8, peak < 50, error <= 10,
                       trace[-1][cup+"tilt_deg"] < 6, drift < 2])
        for key, val in [("lift_mm", clearance), ("carried", carried), ("tilt", peak), ("end_mm", error)]:
            assert math.isclose(metrics[f"cup{i}_{key}"], val, abs_tol=1e-7)
    checks.append(bool(spans[0] and spans[1] and max(spans[0]) < min(spans[1])))
    assert all(checks) == metrics["pass"] == (name in ("full", "halfstep"))
    print(name, "task success:", all(checks), "peak N:", max(r["peak_N"] for r in trace))
    if name == "medium_812":
        assert next(r["frame"] for r in trace if r["peak_N"] >= 12) == 27
        assert next(r["frame"] for r in trace if r["c1_tilt_deg"] >= 50) == 121


def main():
    protocol, audit, replay = (read(f"{k}.json") for k in ["protocol", "audit", "replay"])
    for k, expected in [("protocol.json", read("inputs.json")["evidence/cups/protocol.json"]),
                        ("audit.json", protocol["sha256"]["arm_records/cups/audit.json"]),
                        ("source.json", protocol["sha256"]["inputs/cups/source.json"])]:
        assert hashlib.sha256((BASE / k).read_bytes()).hexdigest() == expected
    goals = read("model.json")["start_then_goal_xy_m"][2:]
    for name in ("full", "halfstep", "nocontact"):
        check_trace(name, audit[name]["metrics"], goals)
        assert all(x == 0 for x in replay[name]["max_absolute_frame_delta"].values())
        assert replay[name]["step_warnings"] == 0
    assert replay["full"]["ctrl_sha256_le_f64_row_major"] == replay["nocontact"]["ctrl_sha256_le_f64_row_major"]
    assert not any(replay["full"]["limit_checks"].values())
    assert replay["full"]["contact_counts"][2:] == [0, 0, 0]
    assert audit["nocontact"]["peak_hand_on_object_N"] == 0
    assert not audit["hold"]["pass"]
    for name in ("full", "halfstep"):
        assert audit[name]["batched_max_delta"]["qpos"] < 1e-6
        for obj in audit[name]["objects"]:
            assert abs(obj["mean_total_minus_weight_N"]) < 0.002
            assert obj["air_support_N"] < 0.001 and obj["mid_carry_unheld_s"] < 0.02
    gym = read("gym.json")["results"]["cups"]
    check_trace("medium_812", gym["failure"]["metrics"], goals)
    for name in ("absolute", "residual", "failure"):
        assert gym[name]["steps"] == 169 and gym[name]["success"] == (name == "residual")
    trials = table("perturbation.csv")
    assert len(trials) == 289 and all(r["case"] == "cups" for r in trials)
    groups = ["nominal", "position_1mm", "position_3mm", "physical", "small", "medium", "large"]
    for group in groups:
        rows = [r for r in trials if r["condition"] == group]
        assert sorted(int(r["seed"]) for r in rows) == list(range(811, 812 if group == "nominal" else 859))
        valid = sum(r["finite"] == "True" and r["warnings"] == "0" for r in rows)
        print(group, sum(int(r["success"]) for r in rows), "/", len(rows), "invalid:", len(rows)-valid)
        assert valid == len(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    main()

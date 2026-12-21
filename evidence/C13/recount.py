"""Offline C13 audit. The original simulation is optional, see replay.py."""

import csv
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent


def load(path):
    return json.loads((HERE / path).read_bytes())


def read(path):
    with (HERE / path).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check():
    if not __debug__:
        raise RuntimeError("Assertions required")
    evidence = load("../../evaluations/C13.json")["evidence"]
    measured = {k: v for item in evidence for k, v in item["measurements"].items()}
    rubric = load("../../schema/rubric.json")
    requirements = {key: q["metric"] for s in rubric["steps"].values()
                    for key, q in s["requirements"].items()}
    audit = (HERE / "audit.md").read_text(encoding="utf-8")
    fields = [line.strip("| ").split(" | ") for line in audit.splitlines()
              if line.startswith("| ") and line[2:6] in requirements]
    assert {requirements[f[0]] for f in fields} == set(measured) - {"prototype_response"}
    for ident, n, _, _, *violations in fields:
        assert measured[requirements[ident]] == dict(planned=int(n), tested=int(n),
                                                    violations=int(violations[0]) if violations else 0)

    inputs = load("inputs.json")
    for name, key in [
        ("actions.npz", None), ("metrics.csv", "evidence/camera41/C13/stream/yam/metrics.csv"),
        ("commands.csv", "evidence/camera41/C13/stream/yam/commands.csv"),
        ("native.json", "runners/mujoco41/aligned/protocols/C13.json"),
        ("stream.json", "runners/mujoco41/aligned/protocols/stream.json"),
    ]:
        expected = inputs["archive_sha256"][key] if key else inputs["local_actions_sha256"]
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected
    protocol = load("native.json")
    groups = protocol["evaluation"]["conditions"]
    trials = read("trials.csv")
    index = {(r["condition"], int(r["seed"])): r for r in trials}
    expected = {(cond, seed) for k, g in groups.items() for seed in g["seeds"]
                for cond in (("dt_1200", "dt_2400") if k == "paired_dt" else [k])}
    assert len(index) == len(trials) and set(index) == expected
    replay = load("replay.json")
    assert replay["steps"] == sum(int(r["steps"]) for r in trials)
    assert sorted(replay["exact"]) == sorted([r["action_key"], int(r["steps"]), r["reason"]]
                                             for r in trials)
    assert replay["mixed"] == dict(terminal_preserved=True, neighbor_steps=2, rejected=dict(
        shape="ValueError", nonfinite="ValueError", bounds="ValueError",
        after_terminal="ResetNeeded", clock="FloatingPointError"))

    def passed(r):
        events = [int(r[k]) for k in ("enter", "seat_held", "hand_free", "withdrawn")]
        assert all(a < b for a, b in zip(events, events[1:]))
        assert r["success"] == "True" and r["reason"] == "success"
        assert float(r["streak_s"]) >= 0.5 and float(r["withdrawal_m"]) >= 0.035
        assert float(r["seat_N"]) > 0.1 and float(r["open_m"]) >= 0.027
        assert float(r["speed_mps"]) < 0.009 and float(r["spin_radps"]) < 0.16
        assert max(abs(float(r[x])) for x in ("dx_m", "dy_m")) <= 0.00165
        assert abs(float(r["yaw_rad"])) < 0.095 and float(r["tilt_rad"]) < 0.055
        assert float(r["peak_seat_N"]) <= 16 and float(r["peak_rim_N"]) <= 10
        assert float(r["max_penetration_mm"]) <= 1.9 and float(r["max_unintended_N"]) <= 3
        assert 0.0154 <= float(r["depth_m"]) <= 0.0166 and float(r["max_bend_rad"]) > 0

    invalid = []
    for (kind, seed), r in index.items():
        base = index["cem", seed]
        assert all(r[key] == base[key] for key in r if key.startswith(("shift_m_", "start_m_")))
        factor = 0.01 if kind == "low_friction" else 1
        assert float(r["friction_multiplier"]) == factor * float(base["friction_multiplier"])
        if kind == "offset":
            assert r["reason"] == "jam" and float(r["peak_rim_N"]) > 10 and r["steps"] == "80"
        elif kind == "blank_rgb":
            assert r["reason"] == "timeout" and r["actor_locked"] == "False" and r["steps"] == "278"
        elif kind in ("open", "low_friction"):
            assert r["steps"] == "2"
            if float(r["max_penetration_mm"]) > 1.9:
                assert kind == "open" and r["reason"] == "penetration"
                invalid.append(seed)
            else:
                assert r["reason"] == "early_release" and float(r["slip_m"]) > 0.007
        else:
            passed(r)
        if kind == "dt_2400":
            other = index["dt_1200", seed]
            assert other["action_sha256"] == r["action_sha256"]
            assert other["steps"] == r["steps"] == "244"

    limits = protocol["task_gates"]["depth_range_m"]
    depths = [1000 * float(index["cem", s]["depth_m"]) for s in groups["cem"]["seeds"]]
    assert measured["prototype_response"] == dict(samples=len(depths), unit="mm", value=min(depths),
                                                   min=1000 * limits[0], max=1000 * limits[1])
    pairs = sum(len(groups[k]["seeds"]) for k in ("low_friction", "offset", "open"))
    assert measured["interventions"] == dict(planned=pairs, tested=pairs, violations=len(invalid))
    assert invalid == [730100, 730101, 730103]
    commands, metrics = read("commands.csv"), read("metrics.csv")
    assert len(commands) == len(metrics) == load("recorded.json")["run"]["actions"] == 229
    for k, (command, result) in enumerate(zip(commands, metrics)):
        assert int(command["source_frame"]) == 260 + k and float(result["step"]) == k + 1
    print(f"{len(trials)} YAM replays, {replay['steps']} steps, {pairs} intervention pairs, "
          f"invalid open controls {invalid}. Recorded-input example counted separately.")


if __name__ == "__main__":
    check()

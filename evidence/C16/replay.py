"""Optional C16 re-integration with the external EgoPair-4.1 release. Never edits the release."""
from contextlib import redirect_stdout
import hashlib
import json
import sys
from pathlib import Path

import numpy as np


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compare(actual, expected, fields):
    deltas = {k: float(np.max(np.abs(actual[k] - expected[k]))) for k in fields}
    assert max(deltas.values()) < 1e-9, deltas
    return deltas


def check_instances():
    from ego_env import EgoContact
    import gymnasium as gym

    # Offset the two clocks. A numerical warning is injected only into instance A.
    a = EgoContact("box", mode="residual", observe="proprio")
    b = EgoContact("box", mode="residual", observe="proprio")
    act = np.zeros(56, np.float32)
    initial, _ = a.reset(seed=41)
    b.reset(seed=41)
    for _ in range(7):
        b.step(act)
    for bad in [np.ones(57), np.full(56, np.nan), np.full(56, 2.)]:
        try:
            a.step(bad)
        except ValueError:
            assert a.d.time == 0
        else:
            raise AssertionError("accepted invalid action")
    a.d.warning.number[0] = 1
    terminal, reward, done, cut, info = a.step(act)
    assert done and not cut and reward == -50 and not info["is_success"]
    assert info["reason"] == "numerical failure"
    snapshot = {k: v.copy() for k, v in terminal.items()}
    assert all(np.array_equal(snapshot[k], initial[k]) for k in snapshot)
    try:
        a.step(act)
    except gym.error.ResetNeeded:
        pass
    else:
        raise AssertionError("stepped a terminated instance")
    a.reset(seed=4, options={"disturbance": "medium", "trial_seed": 813})
    assert not a.d.warning.number.any() and b.i == 7
    assert all(np.array_equal(snapshot[k], terminal[k]) for k in snapshot)
    for _ in range(202):
        obs, _, done, cut, info = b.step(act)
    assert done and not cut and info["is_success"] and b.observation_space.contains(obs)
    assert a.i == 0 and b.i == 209
    a.close()
    b.close()
    return {"injected_warning": "A only, synthetic fault", "last_good_obs_retained": True,
            "invalid_actions_rejected": 3, "post_terminal_step_rejected": True,
            "reset_A_at_B_step": 7, "B_terminal_success": True}


def run(root):
    sys.path.insert(0, str(root / "src"))
    from capture import aggregate, controls, get_model, instrument, load_plan
    from physics import version
    from robust import Stress
    from score import Judge
    from verify_env import test
    import gymnasium

    protocol = json.loads((root / "evidence/box/protocol.json").read_bytes())
    for path, expected in protocol["sha256"].items():
        assert digest((root / path).read_bytes()) == expected, path
    plan, archive = load_plan("box", "arms")
    q = plan["target"]
    results = {"MuJoCo": version(), "Gymnasium": gymnasium.__version__,
               "source_hashes_checked": len(protocol["sha256"])}
    for tag, hz in (("full", 1200), ("halfstep", 2400), ("nocontact", 1200)):
        model = get_model("box", "arms", hz, tag == "nocontact")
        ctrl = controls(model, q, "arms")
        if hz == 1200:
            assert np.array_equal(ctrl, np.load(archive / "physics.npz")["ctrl"])
        y, audit, checks = instrument("box", model, q, ctrl, tag == "full")
        aggregate("box", model, y, audit, checks, Judge("box"))
        delta = compare(y, np.load(archive / (tag + ".npz")), ["qpos", "qvel", "time", "normal", "peak"])
        if tag == "full":
            def violations(series, bounds):
                return int(np.count_nonzero((series < bounds[:, 0]) | (series > bounds[:, 1])))

            results["robot_checks"] = {
                "joint_position_outside_range": violations(audit["qpos_after"][:, :56], model.jnt_range[:56]),
                "control_outside_range": violations(ctrl, model.actuator_ctrlrange),
                "effort_outside_range": violations(audit["actuator_force"], model.actuator_forcerange),
                "contact_counts": audit["contacts"].sum(axis=0).tolist(),
            }
            lo, hi = model.jnt_range[:56].T
            positions = audit["qpos_after"][:, :56]
            excess = np.maximum(lo - positions, positions - hi)
            results["robot_checks"].update(
                steps_outside_range=int((excess > 0).any(axis=1).sum()),
                joint_overruns={model.joint(int(k)).name: {
                    "peak_rad": float(excess[:, k].max()),
                    "count": int((excess[:, k] > 0).sum()),
                    "first_step": int(np.flatnonzero(excess[:, k] > 0)[0] + 1),
                } for k in np.flatnonzero(excess.max(axis=0) > 0)},
            )
            results["substep_delta"] = compare(audit, np.load(archive / "physics.npz"),
                                               ["qpos_after", "qvel_after", "touch_N", "digit_load", "depth_m"])
        results[tag] = {"steps": len(ctrl), "ctrl_sha256_f64le": digest(ctrl.astype("<f8").tobytes()),
                        "frame_delta": delta, "metrics": checks["metrics"],
                        "peak_hand_on_object_N": checks["peak_hand_on_object_N"]}
    row, y = Stress("box").trial(813, "medium")
    results["medium813"] = {"trial": row, "frame_delta": compare(
        y, np.load(root / "experiment/box_failure.npz"), ["qpos", "qvel", "time", "pair", "peak"])}
    with redirect_stdout(sys.stderr):
        results['gym'] = test('box')
    results["isolation"] = check_instances()
    return results


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2, allow_nan=False))

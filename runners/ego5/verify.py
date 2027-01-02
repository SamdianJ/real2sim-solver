"""Check recorded evidence against fresh single-world integrations, without networking."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import mujoco as mj
import numpy as np
from ego5.engine import Engine, Fault
from ego5.judge import evaluate
from ego5.tasks import FPS, RATE, TASKS, demo
from rollout import MODES, PASSIVE, ROOT, scene, simulate, verify

ARCHIVE = ROOT.parents[1] / "evidence"


def safeguards(key):
    m, _ = scene(key)
    w = Engine(key, model=m)
    cmd = demo(key)[0]
    w.reset(cmd)
    q = w.d.qpos.copy()
    rejected = []
    for name, request in (
        ("shape", cmd[:-1]),
        ("nan", cmd * np.nan),
        ("range", cmd + 1),
    ):
        try:
            w.step(request)
        except ValueError:
            assert w.d.time == 0 and np.array_equal(w.d.qpos, q)
            rejected.append(name)
        else:
            raise AssertionError(name)
    # Only the isolated diagnostics trial injects a clock fault, without touching qpos.
    w._counter += 1
    try:
        w.step(cmd)
    except Fault as err:
        clock_fault = str(err)
    else:
        raise AssertionError("Missing clock fault")
    w.reset(cmd)
    y = np.vstack([w.step(cmd) for _ in range(TASKS[key].length)])
    idle = evaluate(key, y, RATE, w.breaks)
    assert (
        not idle["invalid"] and not idle["success"] and not np.any(w.d.warning.number)
    )
    moves = []
    for sign in (-1, 1):
        w.reset(cmd)
        u = cmd.copy()
        u[0] += sign * 0.001
        w.step(u)
        moves.append(float(w.d.qpos[0]))
    assert moves[0] < moves[1]
    return {
        "rejected": rejected,
        "isolated_clock_fault": clock_fault,
        "idle_success": idle["success"],
        "idle_invalid": idle["invalid"],
        "idle_failed_gates": [n for n, v in idle["gates"].items() if not v],
        "one_step_delta_x_mm": 1000 * (moves[1] - moves[0]),
        "touch_channels": m.nsensor,
    }


def replay_and_compare(key, mode, traces):
    """Verify all stored arrays against a fresh integration and the raw export path."""
    with TemporaryDirectory(prefix="ego5-") as directory:
        record, q = simulate(key, mode, out=directory)
        verify(key, mode, record)
        path = Path(directory) / key / (mode + ".npz")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record["archive_sha256"]
        with np.load(path, allow_pickle=False) as raw:
            sub = record["rate"] // FPS
            assert int(raw["rate"]) == int(traces[mode + "_rate"]) == record["rate"]
            np.testing.assert_array_equal(raw["frame"], traces["frame"])
            np.testing.assert_allclose(
                raw["commanded"], traces[mode + "_cmd"], rtol=0, atol=1e-12
            )
            np.testing.assert_allclose(
                raw["sensors"][::sub], traces[mode + "_touch_N"], rtol=2e-5, atol=1e-5
            )
            np.testing.assert_allclose(
                raw["diagnostics"][:, 1:5],
                traces[mode + "_target_N"],
                rtol=2e-5,
                atol=1e-5,
            )
            np.testing.assert_allclose(
                raw["breaks"], traces[mode + "_breaks"], rtol=0, atol=1e-7
            )
            if record["cut_target_contact"]:
                assert not np.any(raw["diagnostics"][:, 1:5])
            np.testing.assert_array_equal(raw["qpos"], q)
    return record, q


def verify_one(key):
    evidence = ARCHIVE / key
    saved = json.loads((evidence / "physics.json").read_text(encoding="utf8"))
    assert saved["engine"] == mj.mj_versionString() == "4.1.0"
    assert set(saved["arms"]) == set(MODES)
    base = ROOT / "rollouts" / key
    for name, digest in saved["xml_sha256"].items():
        assert hashlib.sha256((base / name).read_bytes()).hexdigest() == digest
    archive = base / "traces.npz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == saved["trace_sha256"]
    with np.load(archive, allow_pickle=False) as traces:
        first, last = TASKS[key].first, TASKS[key].last
        np.testing.assert_array_equal(traces["frame"], np.arange(first, last + 1))
        check = {}
        runs = {}
        for mode in MODES:
            record, q = replay_and_compare(key, mode, traces)
            runs[mode] = record
            s = saved["arms"][mode]
            assert s["gates"] == record["gates"] and s["success"] == record["success"]
            assert record["warnings"] == s["warnings"] and not record["invalid"]
            np.testing.assert_allclose(
                record["peak_touch_N"], s["peak_touch_N"], rtol=2e-5, atol=1e-5
            )
            np.testing.assert_allclose(
                record["metrics"]["right_pair_peak_N"],
                s["metrics"]["right_pair_peak_N"],
                rtol=2e-5,
                atol=1e-5,
            )
            sub = record["rate"] // FPS
            np.testing.assert_allclose(
                q[::sub], traces[mode + "_qpos"], atol=1e-6, rtol=0
            )
            check[mode] = q
        for left, right in [("reference", "detailed"), ("no_contact", "detailed_cut")]:
            np.testing.assert_allclose(check[left], check[right], atol=1e-6, rtol=0)
        np.testing.assert_allclose(
            runs["reference"]["sim_event_frames"],
            runs["fine"]["sim_event_frames"],
            rtol=0,
            atol=0.10 * FPS,
        )
        for mode in MODES:
            if mode != "miss":
                np.testing.assert_array_equal(
                    traces["reference_cmd"], traces[mode + "_cmd"]
                )
        np.testing.assert_allclose(traces["reference_cmd"], demo(key), atol=1e-12)
        assert not np.any(traces["no_contact_target_N"])
    for variable in ("friction", PASSIVE[key]):
        for pct in (70, 130):
            row = saved["sensitivity"][f"{variable}_{pct}"]
            rec, _ = simulate(key, variation={variable: pct / 100})
            assert (
                rec["gates"] == row["gates"]
                and rec["success"] == row["success"]
                and rec["invalid"] == row["invalid"]
            )
            np.testing.assert_allclose(
                rec["peak_touch_N"], row["peak_touch_N"], rtol=2e-5, atol=1e-5
            )
    saved_checks = json.loads((evidence / "safeguards.json").read_text(encoding="utf8"))
    guards = safeguards(key)
    np.testing.assert_allclose(
        guards.pop("one_step_delta_x_mm"),
        saved_checks.pop("one_step_delta_x_mm"),
        atol=1e-8,
    )
    assert saved_checks == guards
    print(
        f"{key} verified 7 playback conditions, 4 parameter probes and isolated failure checks",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keys", nargs="*", default=list(TASKS))
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    for k in args.keys:
        if k not in TASKS:
            parser.error(k)
        verify_one(k)

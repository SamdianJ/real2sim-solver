"""4.1 migration tests and opt-in physical CUDA smoke tests."""

import json
import os
import unittest
from hashlib import sha256

import gymnasium as gym
import mujoco as mj
import numpy as np

from stone.config import Task
from stone.env import PackingEnv
from stone.gpu import BATCH_PRESET, DEFAULT_PRESET, NATIVE_PRESET
from stone.motion import Drive, motor_targets
from stone.paper_gym import AVAILABLE, archive_episode, episode


class ControlClock(unittest.TestCase):
    def test_dispatch_respects_absolute_deadlines_and_keeps_backlog(self):
        from stone.gpu.cadence import analyze, periods, timed_steps

        now = 10_000_000_000
        action = []

        def advance(k):
            action.append(k)

        def synchronize():
            nonlocal now
            now += [65, 25, 10, 12][action[-1]] * 1_000_000

        def wait(seconds):
            nonlocal now
            now += round(seconds * 1e9)

        begin, end, bounds = timed_steps(
            4, advance, synchronize, clock=lambda: now, wait=wait
        )
        self.assertEqual(action, [0, 1, 2, 3])
        self.assertAlmostEqual(end - begin, 0.132)
        np.testing.assert_array_equal(bounds[:, 0], np.array([0, 65, 90, 120]) * 10**6)
        np.testing.assert_allclose(periods(bounds), [0.065, 0.025, 0.010, 0.032])
        stats = analyze(bounds, {"pick": 1, "place": 4})
        self.assertEqual(stats["active_within_40ms"], 3)
        self.assertEqual(stats["on_time"], 2)
        self.assertEqual(stats["longest_late_streak"], 2)
        self.assertEqual(stats["max_late_ms"], 25)
        self.assertEqual(stats["phases"]["place"]["max_late_ms"], 10)
        self.assertEqual(stats["final_late_ms"], 0)
        self.assertAlmostEqual(stats["idle_s"], 0.02)

    def test_clock_rejects_early_release_and_overlapping_work(self):
        from stone.gpu.cadence import analyze

        for bounds in (
            [[0, 20], [39, 65]],
            [[0, 60], [45, 66]],
            [[0, 30], [42, 41]],
        ):
            with self.assertRaisesRegex(ValueError, "overlapping"):
                analyze(np.array(bounds, np.int64) * 10**6, {"all": 2})
        exact = np.array([[0, 40], [40, 80]], np.int64) * 10**6
        stats = analyze(exact, {"all": 2})
        self.assertIsNone(stats["max_late_step"])
        self.assertEqual(stats["on_time_pct"], 100)
        self.assertEqual(stats["longest_late_streak"], 0)


@unittest.skipUnless(mj.mj_versionString() == "4.1.0", "4.1-specific evidence")
class MigrationTests(unittest.TestCase):
    def test_rejected_learning_cannot_infer_or_reuse_a_pose(self):
        from stone.gpu.verify_rejected import error_fields, verify

        message = (
            "invalid rollout before update 19, step 292, world 6, errors=0x802000 "
            "(unresolved mesh depth, scoring), 2 rejected transitions"
        )
        meta = {
            "schema": "C10/RejectedLog-1",
            "preset": "grouped",
            "seed": 204,
            "updates": 25,
            "horizon": 16,
            "worlds": 32,
            "records": [],
            "error": message,
            "failure": error_fields(message),
            "line_sha256": sha256(
                ("FloatingPointError: " + message + "\n").encode()
            ).hexdigest(),
        }
        self.assertEqual(meta["failure"]["flags"], 0x802000)
        self.assertEqual(verify(meta, {}, None), [])
        self.assertIsNone(error_fields("invalid rollout before update 2")["world"])
        for changes in (
            {"worlds": 6},
            {"updates": 18},
            {"horizon": 8},
            {"records": [{}]},
            {"failure": dict(meta["failure"], flags=0)},
            {"line_sha256": "0" * 64},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify({**meta, **changes}, {}, None)

    def test_perturbation_checks_reject_editing(self):
        from io import BytesIO

        from stone.gpu.evidence import BUNDLE, archive
        from stone.gpu.verify_sweep import _misses, verify

        bundle = json.loads((BUNDLE / "summary.json").read_bytes())
        with archive(BUNDLE, bundle) as arrays:
            self.assertTrue(bundle["mesh_sweeps"])
            for sample in bundle["mesh_sweeps"]:
                trace = arrays[sample["key"]].copy()
                self.assertEqual(
                    sample["result"]["precise"]["replaced"]
                    + sample["result"]["precise"]["rejected"],
                    sample["result"]["contradictions"],
                )
                result = sample["result"]
                self.assertEqual(
                    result["untouched_deep"] + result["contradictions"],
                    result["deep"],
                )
                self.assertLessEqual(result["max_untouched_error_m"], 4e-6)
                self.assertEqual(result["checked"]["replaced_submicron"], 0)
                self.assertLessEqual(
                    result["precise"]["replaced_submicron"], result["submicron"]
                )
                if sample["schema"] == "C10/MeshSweep-2":
                    with np.load(BytesIO(trace), allow_pickle=False) as z:
                        snapshots = dict(z)
                    missed = _misses(sample, snapshots)
                    screen = result["screen"]
                    self.assertEqual(int(missed.sum()), screen["missed"])
                    self.assertEqual(
                        snapshots["indices"][missed].tolist(), screen["missed_indices"]
                    )
                    snapshots["baseline"][1] ^= 1
                    with self.assertRaisesRegex(
                        ValueError, "incorrect reference sweep"
                    ):
                        _misses(sample, snapshots)
                    snapshots["baseline"][1] ^= 1
                    snapshots["depth"][0] += 1
                    with self.assertRaises(AssertionError):
                        _misses(sample, snapshots)
                trace[-1] ^= 1
                with self.assertRaisesRegex(ValueError, "different perturbation"):
                    verify(sample, trace)

    def test_rejected_pose_cannot_be_forged_or_credited_to_another_run(self):
        from copy import deepcopy

        from stone.gpu.evidence import BUNDLE, archive
        from stone.gpu.verify_faults import check

        data = json.loads((BUNDLE / "summary.json").read_text())
        with archive(BUNDLE, data) as arrays:
            reports = data["fault_replays"]
            self.assertEqual(
                {r["source"]["kind"] for r in reports},
                {"depth", "shallow", "orientation"},
            )
            for replay in reports:
                check(replay, data["rejected_learning"], arrays)
                edited = deepcopy(replay)
                edited["source"]["tick"] += 1
                with self.assertRaises(ValueError):
                    check(edited, data["rejected_learning"], arrays)
                edited = deepcopy(replay)
                edited["measurements"][0]["result"] = []
                with self.assertRaises(ValueError):
                    check(edited, data["rejected_learning"], arrays)
                # Never allow a correct clipped manifold to certify an
                # invented raw depth, or a relabelled original normal.
                edited = deepcopy(replay)
                start = edited["measurements"][0]
                if replay["source"]["kind"] in ("depth", "shallow"):
                    start["preclip"]["epa"][0] = start["native"][0][3]
                else:
                    start["rejected"][0][4:7] = start["result"][0][4:7]
                with self.assertRaises(ValueError):
                    check(edited, data["rejected_learning"], arrays)

    def test_two_sided_depth_preserves_rejected_geometry(self):
        from copy import deepcopy

        from stone.gpu.evidence import BUNDLE, archive
        from stone.gpu.verify_faults import check

        data = json.loads((BUNDLE / "summary.json").read_text())
        with archive(BUNDLE, data) as arrays:
            cases = [
                r for r in data["fault_replays"] if r["source"]["kind"] == "shallow"
            ]
            self.assertEqual(len(cases), 4)
            for row in cases:
                self.assertIn(row["source"]["index"], (0, 1))
                self.assertEqual(
                    row["measurements"][0]["surface_pass"], bool(row["source"]["index"])
                )
                for name in ("source", "clip", "flag"):
                    bad = deepcopy(row)
                    if name == "source":
                        bad["source"]["index"] = 1 - row["source"]["index"]
                    elif name == "clip":
                        bad["measurements"][0]["cpu_clip"][0][0] += 1e-5
                    else:
                        bad["measurements"][0]["surface_pass"] = not bad[
                            "measurements"
                        ][0]["surface_pass"]
                    with self.assertRaises((ValueError, AssertionError)):
                        check(bad, data["rejected_learning"], arrays)

    def test_untouched_deep_contacts_are_independently_checked(self):
        from stone.gpu.geometry import headless
        from stone.gpu.verify_sweep import _untouched, perturb

        with PackingEnv(Task.gusset()) as env:
            env.reset(seed=0)
            m, d, ids = headless(env)
            g, h, pos, rot = next(perturb(m, d, ids, 1))
            # Inject one false 6 mm penetration among nearly touching poses.
            # Suppressing the contradiction bit must not hide this sample.
            with self.assertRaisesRegex(ValueError, "unexamined deep contact"):
                _untouched(m, d, g, h, pos, rot, np.array([-0.006]), [])

    def test_mesh_depth_geometry_and_unchanged_deep_contacts(self):
        from stone.gpu.geometry import headless
        from stone.gpu.verify_depth import CONTROLS, controls, poses, samples
        from stone.gpu.verify_frames import cpu_pair

        with PackingEnv(Task.gusset()) as env:
            env.reset(seed=0)
            m, d, ids = headless(env)
            observed = list(samples())
            self.assertEqual(len(observed), 3)
            for sample in observed:
                for g, h, um, q in poses(
                    m, d, ids, *sample, targets=controls("precise")
                ):
                    gap, _, distance = cpu_pair(m, d, q, g, h)
                    self.assertAlmostEqual(gap, distance, places=10)
                    if um is None:
                        self.assertTrue(-5e-6 < gap < -3e-6)
                        self.assertLess(sample[3][:, 2].min(), -0.0068)
                    else:
                        self.assertLess(abs(um * 1e-6 - gap), 1e-7)
            self.assertGreaterEqual(sum(um < -1600 for um in CONTROLS), 2)

    def test_mesh_contact_replay_rejects_lost_and_fabricated_rows(self):
        from copy import deepcopy

        from stone.gpu.evidence import BUNDLE
        from stone.gpu.verify_depth import check

        records = json.loads((BUNDLE / "summary.json").read_text())
        reports = records["depth_checks"]
        self.assertTrue(reports)
        for item in reports:
            check(item)
        for change in ("point", "clip", "normal", "delete", "extra", "frame"):
            bad = deepcopy(reports[0])
            rows = bad["cases"][0]["measurements"]
            if change == "point":
                rows[0]["result"][0][1] += 0.5
            elif change == "clip":
                rows[1]["result"][0][3] = -0.001
            elif change == "normal":
                rows[0]["result"][0][4] *= -1
            elif change == "delete":
                rows[1]["result"] = []
            elif change == "extra":
                rows[-1]["result"] = rows[0]["result"]
            else:
                rows[0]["native"][0][3] = -0.00001
            with (
                self.subTest(change=change),
                self.assertRaises((ValueError, AssertionError)),
            ):
                check(bad)

    def test_diagnostic_detail_precedes_automatic_reset(self):
        from stone.gpu.report import diagnostics

        # The first event has no predecessor. The second event records
        # a real loss relative to the *previous* eligible set in world 1.
        packed = np.zeros((3, 2, 10), bool)
        packed[0, 1, [0, 6]] = True
        log = np.zeros((3, 2, 8), np.int32)
        log[1, 1] = [1, 0, 0, 0, 0, 0, 0, 1]
        log[2, 1] = [0, 0, 0, 0, 1, 0, 0, 1]
        entries = [
            {"world": 0, "step": 1, "reasons": ["control"]},
            {"world": 1, "step": 2, "reasons": ["end_or_invalid", "lost_support"]},
        ]
        run = {"ends": 1, "integrity_failures": 1, "device_faults": 0, "nonfinite": 0}
        group = {
            "group": "test",
            "audit": {
                "worlds": 2,
                "steps": 3,
                "stage": "withdraw",
                "preset": "convex",
                "repeats": [dict(run, records=entries), dict(run, records=[])],
            },
        }
        arrays = {"probe_test_1_transitions": log, "probe_test_1_packed": packed}
        (item,) = diagnostics([group], arrays)
        self.assertEqual((item["windows"], item["incidents"]), (4, 1))
        control, loss = item["records"]
        self.assertIsNone(control["previous"])
        self.assertEqual(loss["previous"], packed[0, 1].tolist())
        self.assertEqual(loss["flags"], log[1, 1].tolist())

    def test_split_archive_hashes_and_duplicate_names(self):
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from stone.gpu.evidence import archive

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            hashes = {}

            def save(name, **arrays):
                path = root / (name + ".npz")
                np.savez_compressed(path, **arrays)
                hashes[name + "_sha256"] = sha256(path.read_bytes()).hexdigest()

            save("samples", initial=np.arange(3))
            with archive(root, hashes) as arrays:
                self.assertEqual(set(arrays), {"initial"})
                np.testing.assert_array_equal(arrays["initial"], np.arange(3))
            save("batches", history=np.arange(5))
            save("probes", forces=np.arange(7))
            with archive(root, hashes) as arrays:
                self.assertEqual(set(arrays), {"initial", "history", "forces"})
                np.testing.assert_array_equal(arrays["forces"], np.arange(7))
            save("probes", initial=np.arange(7))
            with self.assertRaisesRegex(ValueError, "duplicate"), archive(root, hashes):
                pass
            save("probes", forces=np.arange(7))
            path = root / "batches.npz"
            path.write_bytes(path.read_bytes() + b"tamper")
            with (
                self.assertRaisesRegex(ValueError, "wrong batches archive"),
                archive(root, hashes),
            ):
                pass

    def test_withdrawal_archives_are_lossless_and_required(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from stone.gpu.evidence import archive, sample_hashes, save_parts

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = {
                "batched": [
                    {"period_key": "old", "group": "batch1"},
                    {"period_key": "new", "group": "batch4", "support_steps": 2},
                    {
                        "period_key": "full",
                        "group": "batch5",
                        "support_steps": 2,
                        "support_capture": True,
                    },
                ]
            }
            sources = {
                "controls": np.zeros(4),
                "old_log": np.zeros(3, np.uint8),
                "new_log": np.arange(4, dtype=np.float32),
                "learner_trace": np.array([True, False]),
                "learner_run_final": np.arange(7, dtype=np.float32),
                "systems_probe": np.arange(5),
                "mesh_sweep_control": np.arange(6),
                "new_support": np.random.default_rng(15).random((3, 2, 80, 10)),
                "full_support": np.random.default_rng(16).random((3, 2, 80, 10)),
                "full_support_index": np.array([[2, 0, 1, 40]], np.int32),
            }
            save_parts(root, data, sources.copy())
            self.assertEqual(
                {Path(k).stem for k in sample_hashes(data)},
                {
                    "samples",
                    "history",
                    "batches",
                    "learners",
                    "support2",
                    "support3",
                    "pre_reset",
                    "diagnostics",
                    "witnessed",
                },
            )
            with archive(root, data) as raw:
                self.assertEqual(set(raw), set(sources))
                for key, expected in sources.items():
                    np.testing.assert_array_equal(raw[key], expected, strict=True)
            for part in (
                "support2",
                "support3",
                "pre_reset",
                "diagnostics",
                "witnessed",
            ):
                path = root / f"{part}.npz"
                before = path.read_bytes()
                path.write_bytes(before[:-1])
                with (
                    self.assertRaisesRegex(ValueError, f"wrong {part}"),
                    archive(root, data),
                ):
                    pass
                path.write_bytes(before)

    def test_deck_contact_evidence(self):
        from stone.gpu.verify_deck import TOL, N, audit, separation

        pos = np.zeros((2, 2, 3))
        pos[:, 1, 2] = [1.99, 2.01]
        rot = np.broadcast_to(np.eye(3), (2, 2, 3, 3))
        size = np.ones((2, 3))
        np.testing.assert_allclose(separation(pos, rot, size), [-0.01, 0.01])
        gap = np.full(N + 80, -5 * TOL)
        rows = np.tile(np.array([2, gap[0], 1] * 2, np.float32), (len(gap), 1))
        # A positive-distance edge witness, even when returned, is inactive.
        rows[-1, 1] = TOL / 8
        with self.assertRaisesRegex(ValueError, "outside tolerance"):
            audit(gap, rows)
        gap[-1] = -TOL / 5
        order = audit(gap, rows)["orders"][0]
        self.assertEqual((order["missed"], order["inactive"]), (1, 1))
        rows[0, 2] = -1
        with self.assertRaisesRegex(ValueError, "orientation"):
            audit(gap, rows)

    def test_independent_elliptic_curvature(self):
        from stone.gpu.rebuild import COLUMNS, CONE, ELLIPSE, curvature

        rows = np.zeros((3, len(COLUMNS)))
        rows[:, 0] = ELLIPSE
        rows[:, 1] = CONE
        rows[:, 2] = [40, 25, 25]
        rows[:, 3] = [-0.3, 0.6, -0.5]
        rows[:, 7:10] = [0.5, 0.8, 0.9]
        force, h, count = curvature(rows, np.eye(3))
        self.assertEqual(count, 1)

        def potential(x):
            mu = rows[0, 7] * rows[0, 9]
            tangential = np.linalg.norm(rows[0, 7:9] * x[1:])
            return 0.5 * rows[0, 2] / (1 + mu**2) * (x[0] - tangential) ** 2

        eps = 3e-5
        x = rows[:, 3]
        gradient = np.zeros(3)
        hessian = np.zeros((3, 3))
        for i, ei in enumerate(eps * np.eye(3)):
            gradient[i] = (potential(x + ei) - potential(x - ei)) / (2 * eps)
            for j, ej in enumerate(eps * np.eye(3)):
                hessian[i, j] = (
                    potential(x + ei + ej)
                    - potential(x + ei - ej)
                    - potential(x - ei + ej)
                    + potential(x - ei - ej)
                ) / (4 * eps**2)
        np.testing.assert_allclose(force, -gradient, atol=1e-7, rtol=1e-7)
        np.testing.assert_allclose(h, hessian, atol=3e-6, rtol=3e-6)

    def test_independent_hessian_detects_lost_coupling(self):
        from stone.gpu.rebuild import (
            COLUMNS,
            CONE,
            ELLIPSE,
            EQUALITY,
            QUADRATIC,
            curvature,
            reconstruct,
        )

        rng = np.random.default_rng(4201)
        dim = 3
        jac = rng.normal(size=(4, dim)).astype(np.float32)
        qacc = rng.normal(size=dim).astype(np.float32)
        rows = np.zeros((4, len(COLUMNS)), np.float32)
        rows[:, 0] = [EQUALITY, ELLIPSE, ELLIPSE, ELLIPSE]
        rows[:, 1] = [QUADRATIC, CONE, CONE, CONE]
        rows[:, 2] = [2, 40, 25, 25]
        rows[:, 3] = [0.2, -0.3, 0.6, -0.5]
        rows[:, 5] = jac @ qacc - rows[:, 3]
        rows[1:, 7:10] = [0.5, 0.8, 0.9]
        rows[1:, 10] = 1
        f, cj, _ = curvature(rows.astype(float), jac.astype(float))
        rows[:, 4] = f
        m = rng.normal(size=(dim, dim))
        m = (m.T @ m + np.eye(dim)).astype(np.float32)
        tri = np.triu_indices(dim)
        upper = (m + jac.T @ cj)[tri][None].astype(np.float32)
        rhs = np.zeros((1, dim, 4), np.float32)
        rhs[0, :, 0] = m @ qacc
        rhs[0, :, 2] = jac.T @ f
        sample = {
            "niter": np.ones((1, 81), np.int32),
            "systems": np.array([[0, 79, 0]], np.int32),
            "upper": upper,
            "rhs": rhs,
            "mass": np.stack([m[tri], m[tri]]),
            "jac": np.stack([jac, jac]),
            "nefc": np.array([4, 4], np.int32),
            "rows": rows[None],
            "acceleration": qacc[None],
        }
        self.assertEqual(reconstruct(sample, (79, 80), dim)["sliding_blocks"], 1)
        sample["upper"][0, 1] = 0
        with self.assertRaisesRegex(ValueError, "hessian disagrees"):
            reconstruct(sample, (79, 80), dim)

    def test_skipped_newton_direction_requires_independent_reason(self):
        from stone.gpu.systems import DECISIONS, LIMIT, stopping

        n = np.ones((1, 81), dtype=np.int32)
        gates = np.zeros((1, 81, LIMIT, len(DECISIONS)), dtype=np.float32)
        # A small decrement can terminate a solve, but requires an actual
        # factorization. The skipped branch always has zero decrement.
        gates[:, :, 0] = [1, 1e-6, 1, 1, 1, 1e-7, 0, 1, 1, 1, 1e-7]
        gates[0, 0, 0] = [1, 1e-6, 0, 1, 1, 0, 1, 0, 1, 1, 0]
        gates[0, 1, 0] = [1, 1e-6, 1, 1e-7, 1, 0, 1, 0, 1, 1, 0]
        gates[0, 2, 0] = [1, 1e-6, 1, 1, 1e-14, 0, 1, 0, 1, 1e-14, 0]
        valid = stopping(n, gates)
        self.assertEqual(valid["skipped"], 3)
        self.assertEqual(valid["decrement_stops"], 78)
        stale = gates.copy()
        stale[0, 2, 1] = gates[0, 0, 0]
        with self.assertRaisesRegex(ValueError, "stale iteration"):
            stopping(n, stale)
        stale = gates.copy()
        stale[0, 0, 0, 2] = 1
        with self.assertRaisesRegex(ValueError, "unjustified"):
            stopping(n, stale)
        stale = gates.copy()
        stale[0, 3, 0, 5] = stale[0, 3, 0, 10] = 1
        with self.assertRaisesRegex(ValueError, "termination"):
            stopping(n, stale)
        stale = gates.copy()
        stale[0, 4, 0, 9] = 0
        with self.assertRaises(AssertionError):
            stopping(n, stale)

    def test_live_linear_system_rejects_wrong_direction(self):
        from stone.gpu.systems import DIM, linear

        h = np.eye(DIM, dtype=np.float32)
        h[0, 1] = h[1, 0] = 0.5
        u = h[np.triu_indices(DIM)][None]
        rhs = np.zeros((1, DIM, 4), np.float32)
        rhs[0, 0] = [1, 2, 2, -3]
        p = np.zeros((1, DIM), np.float32)
        p[0, :2] = [4, -2]
        self.assertLess(linear(u, rhs, p)["max_relative_residual"], 1e-8)
        with self.assertRaisesRegex(ValueError, "backward error"):
            linear(u, rhs, -p)
        rhs[0, 0, 1] = 1
        with self.assertRaises(AssertionError):
            linear(u, rhs, p)

    def test_solver_comparison_holds_contacts_fixed(self):
        from copy import deepcopy

        from stone.gpu.qualify import LINEAR, MATCHED, solver_pairs

        rows = []
        for i, name in enumerate(["convex_stock", "convex", "convex", "convex_stock"]):
            settings = dict.fromkeys(
                [
                    "condition_frames",
                    "retry_epa",
                    "multi_axis",
                    "complete_frames",
                    "hull_frames",
                    "orient_frames",
                    "overlap_constraints",
                    "prepare_mass",
                ],
                True,
            )
            settings.update(
                {k: (name == "convex") != (k == "final_direction") for k in LINEAR}
            )
            rows.append(
                {
                    **dict.fromkeys(MATCHED, "same"),
                    "settings": settings,
                    "group": "pair",
                    "repeat": i + 1,
                    "worlds": 1,
                    "modes": ["paced"],
                    "carton_history": True,
                    "zero_normal_rows": 0,
                    "shared_gpu": False,
                    "preset": name,
                    "mapping": {},
                    "valid_worlds": 1,
                    "passed_worlds": 1,
                    "transitions_per_second": 2 if name == "convex" else 1,
                    "period_key": str(i),
                }
            )
        self.assertEqual(solver_pairs(rows)[0]["speedup"], 2)
        checked = deepcopy(rows)
        for row in checked:
            row["group"] = "checked_pair"
            row["preset"] = row["preset"].replace("convex", "checked")
            row["settings"]["mesh_depth"] = True
        self.assertEqual([p["speedup"] for p in solver_pairs(rows + checked)], [2, 2])
        checked[0]["settings"]["mesh_depth"] = False
        with self.assertRaisesRegex(ValueError, "ablation"):
            solver_pairs(checked)
        for field, value in (
            ("passed_worlds", 0),
            ("zero_normal_rows", 1),
            ("shared_gpu", True),
        ):
            altered = deepcopy(rows)
            altered[-1][field] = value
            self.assertIsNone(solver_pairs(altered)[0]["speedup"])
        for field in ("multi_axis", "baked", "ccd_threads"):
            altered = deepcopy(rows)
            altered[0]["settings"][field] = not altered[0]["settings"].get(field)
            with self.assertRaisesRegex(ValueError, "ablation"):
                solver_pairs(altered)

    def test_parallel_speedup_requires_all_attempts(self):
        from copy import deepcopy

        from stone.gpu.qualify import MATCHED, batch_pairs

        rows = [
            {
                **dict.fromkeys(MATCHED, "same"),
                "group": "a",
                "preset": name,
                "period_key": str(i),
                "repeat": i + 1,
                "worlds": 64,
                "valid_worlds": 64,
                "passed_worlds": 64,
                "shared_gpu": False,
                "zero_normal_rows": 0,
                "carton_history": True,
                "transitions_per_second": (80, 150, 210, 100)[i],
                "settings": {"ccd_threads": 2 if name == "X" else 64},
            }
            for i, name in enumerate("XYYX")
        ]
        (pair,) = batch_pairs(rows)
        self.assertEqual(pair["speedup"], 2)
        self.assertEqual(pair["changed_settings"], ["ccd_threads"])
        for k, value, reason in [
            ("passed_worlds", 63, "task"),
            ("valid_worlds", 63, "invalid"),
            ("shared_gpu", None, "shared"),
            ("shared_gpu", True, "shared"),
            ("repeat", 1, "order"),
            ("initial_sha256", "other", "input"),
            ("carton_history", False, "missing_contacts"),
            ("zero_normal_rows", 1, "zero_normal"),
            ("settings", {"ccd_threads": 8}, "settings"),
            ("settings", {"multi_axis": True, "ccd_threads": 64}, "settings"),
        ]:
            altered = deepcopy(rows)
            altered[-1][k] = value
            (pair,) = batch_pairs(altered)
            self.assertIsNone(pair["speedup"], k)
            self.assertIn(reason, pair["rejected_by"])
        self.assertIsNone(batch_pairs(rows[:-1])[0]["speedup"])
        rows[-1]["group"] = "later"
        self.assertIsNone(batch_pairs(rows)[0]["speedup"])

    def test_grouped_collision_evidence(self):
        from copy import deepcopy

        from stone.gpu.evidence import BUNDLE
        from stone.gpu.group_checks import row_key, verify_grouping

        records = json.loads((BUNDLE / "summary.json").read_text())
        reports = [r for r in records["kernels"] if r["preset"] == BATCH_PRESET]
        self.assertEqual(len(reports), 1)
        with np.load(BUNDLE / "samples.npz", allow_pickle=False) as samples:
            for report in reports:
                verify_grouping(report, samples)
                changed = deepcopy(report)
                changed["pair_grouping"].pop()
                with self.assertRaisesRegex(ValueError, "missing grouping"):
                    verify_grouping(changed, samples)
                changed = deepcopy(report)
                changed["pair_grouping"][0]["qpos_sha256"] = report["pair_grouping"][1][
                    "qpos_sha256"
                ]
                with self.assertRaisesRegex(ValueError, "initial state"):
                    verify_grouping(changed, samples)
                changed = deepcopy(report)
                changed["directions"]["ScheduledSolve"]["relative_residual"][0] = 1e-3
                with self.assertRaisesRegex(ValueError, "linear system"):
                    verify_grouping(changed, samples)
                changed = deepcopy(report)
                changed["scenes"]["insert"][0]["upper_blocks"][0] = 0
                with self.assertRaisesRegex(ValueError, "fill count"):
                    verify_grouping(changed, samples)
                changed = deepcopy(report)
                changed["pair_grouping"][0]["native_contacts_sha256"] = "0" * 64
                with self.assertRaisesRegex(ValueError, "multiset"):
                    verify_grouping(changed, samples)
                row = report["pair_grouping"][0]
                key = row_key(BATCH_PRESET, row) + "contacts"
                arrays = {
                    k: samples[k] for k in samples.files if k.startswith("grouping_")
                }
                arrays[key] = arrays[key][:-1]
                with self.assertRaisesRegex(ValueError, "multiset"):
                    verify_grouping(report, arrays)
                changed = deepcopy(report)
                arrays[key] = samples[key].copy()
                arrays[key][-1, 0] = row["worlds"]
                checksum = sha256(arrays[key].tobytes()).hexdigest()
                changed["pair_grouping"][0].update(
                    contacts_sha256=checksum, native_contacts_sha256=checksum
                )
                with self.assertRaisesRegex(ValueError, "unexpected world"):
                    verify_grouping(changed, arrays)

    def test_mixed_events_bind_actions(self):
        from stone.gpu.evidence import BUNDLE, verify_mixed

        data = json.loads((BUNDLE / "summary.json").read_bytes())
        # Moving the reset one step leaves the result counts untouched but
        # changes the subsequent demonstration offsets and thus the actions.
        self.assertTrue(data["mixed_checks"])
        for record in data["mixed_checks"]:
            verify_mixed(record)
            event = next(x for x in record["events"] if x["stage"] == "before_bridge")
            event["step"] += 1
            with self.assertRaisesRegex(ValueError, "action bytes"):
                verify_mixed(record)

    def test_batch_evidence_keeps_early_termination(self):
        from stone.gpu.batch_data import errors
        from stone.gpu.stats import batch_outcomes

        log = np.zeros((4, 6, 8), dtype=np.int32)
        log[:, :, 4] = log[:, :, 7] = 1
        log[:, -1, :4] = [1, 0, 1, 6]
        log[1, 2, 0] = 1
        log[2, 0, 6] = 4
        log[3, 4, 4] = 0
        reward = np.ones((4, 6), np.float32)
        result = batch_outcomes(log, reward, 6)
        self.assertEqual(result["passed"], [True, False, False, False])
        self.assertEqual(result["valid_worlds"], 2)
        self.assertEqual(result["first_end_steps"], [6, 3, 6, 6])
        self.assertEqual(result["error_worlds"], 1)
        self.assertEqual(result["early_ends"], 1)
        self.assertEqual(result["integrity_failures"], 1)
        self.assertEqual(batch_outcomes(log, reward, 7)["passed_worlds"], 0)
        row = {**result, "worlds": 4, "control_steps": 6}
        peak = np.ones((4, 6))
        peak[1, 3:] = 0
        peak[1, 2] = 3.5
        mse = peak**2
        diff = errors(row, mse, peak)
        self.assertEqual(diff["matched_frames"], 21)
        self.assertEqual(diff["max_position_world"], 1)
        self.assertEqual(diff["max_position_time_s"], 0.12)
        self.assertAlmostEqual(diff["position_rms_mm"], np.sqrt(mse.sum() / 21))
        peak[1, 4] = 0.25
        with self.assertRaises(ValueError):
            errors(row, mse, peak)

    def test_batch_missing_handoff_and_late_reset(self):
        from stone.gpu.batch_data import carton_summary

        row = {"worlds": 2, "control_steps": 4, "first_end_steps": [2, 0]}
        flags = np.zeros((2, 4, 10), dtype=np.uint8)
        log = np.zeros((2, 4, 8), dtype=np.int32)
        cpu = np.zeros((2, 4, 10), dtype=bool)
        cpu[:, 1:, 2] = True
        flags[:, 0, 2] = 1 | 2 | 128
        flags[0, 1, 2] = 1 | 2 | 8 | 16  # Seated without a controlled handoff.
        flags[0, 2, 1] = 1 | 2 | 64  # Later loss after reset must be ignored.
        flags[1, 1:, 2] = 63
        log[1, 1:, 3] = 1
        report = carton_summary(row, log, flags, cpu)
        self.assertEqual(report["delivery_mismatch_by_world"], [1, 0])
        self.assertEqual(report["missing_delivery"], [[2], []])
        self.assertEqual(report["seated_without_handoff"], [[2], []])
        self.assertEqual(
            report["interrupted_transit"], [[{"box": 2, "first_step": 2}], []]
        )
        flags[0, 1, 2] |= 32
        log[0, 1, 3] = 1
        with self.assertRaisesRegex(ValueError, "carton gates"):
            carton_summary(row, log, flags, cpu)

    def test_raw_wrist_peak_windows(self):
        from copy import deepcopy

        from stone.gpu.batch_data import MODES, force_window, wrench_blocks

        rng = np.random.default_rng(9021)
        n, worlds = 77, 3
        reference = rng.normal(size=(2, n, 12))
        observed = np.zeros((worlds, n, 54), np.float32)
        row = {
            "worlds": worlds,
            "control_steps": n,
            "period_key": "raw",
            "first_end_steps": [0, 0, 26],
        }
        ends = [77, 77, 26]
        refs, episodes = {}, []
        for k, mode in enumerate(MODES):
            refs[mode] = (None, None, reference[k])
            obs = np.zeros((n, 54), np.float32)
            obs[:, 42:] = reference[k]
            episodes.append((None, None, None, {"next_obs": obs}))
        blocks = np.zeros((worlds, 4, 2, 2))
        for w in range(worlds):
            observed[w, :, 42:] = reference[w % 2]
        # Place the paced maximum in the partial last second, and the
        # success maximum at the start. A larger reset-tail value is ignored.
        observed[0, 76, 50] += 8
        observed[1, 0, 42] += 7
        observed[2, 26:, 42] += 100
        for w, end in enumerate(ends):
            part = wrench_blocks(observed[w, :end, 42:] - reference[w % 2, :end])
            blocks[w, : len(part)] = part
        arrays = {"raw_wrench": blocks}
        result = force_window(row, arrays, episodes, observed=observed, refs=refs)
        self.assertEqual([(r["world"], r["step"]) for r in result], [(0, 77), (1, 1)])
        self.assertEqual([r["matched_worlds"] for r in result], [1, 1])
        self.assertEqual([r["axis"] for r in result], ["Z", "X"])
        self.assertTrue((arrays["raw_peak_paced"][1] == 0).all())
        self.assertEqual(result, force_window(row, arrays, episodes))
        stale = deepcopy(arrays)
        stale["raw_peak_paced_cpu"][0, 0] += 1
        with self.assertRaises(AssertionError):
            force_window(row, stale, episodes)
        stale = deepcopy(arrays)
        stale["raw_peak_paced"][0, -1, 8] += 1
        with self.assertRaises(AssertionError):
            force_window(row, stale, episodes)

    def test_support_at_measurement_threshold_and_after_reset(self):
        from stone.gpu.batch_data import support_summary
        from stone.gpu.incidents import THRESHOLD

        h = np.full((2, 100, 10), 63, np.uint8)
        f = np.full((2, 98, 80, 10), THRESHOLD + 1.0, np.float64)
        f[0, 97, [0, 1, 4], 1] = THRESHOLD
        f[1, 97, 10, 3] = 0.0
        h[0, -1, 1] = h[1, -1, 3] = 7
        r = {
            "worlds": 2,
            "control_steps": 100,
            "first_end_steps": [0, 99],
            "support_steps": 98,
        }
        report = support_summary(r, h, f)
        (loss,) = report["losses"]
        self.assertEqual((loss["world"], loss["step"], loss["box"]), (0, 100, 1))
        self.assertEqual((loss["count"], loss["longest"]), (3, 2))
        self.assertEqual(report["prior_eligible"], 1950)
        # Even a post-reset support bit has to match the recorded load.
        h[1, -1, 3] = 63
        with self.assertRaisesRegex(ValueError, "support flag"):
            support_summary(r, h, f)

    def test_batch_wrenches_and_packing_history(self):
        from stone.gpu.batch_data import diagnostics, wrench_blocks

        row = {"worlds": 2, "control_steps": 27, "first_end_steps": [2, 0]}
        log = np.zeros((2, 27, 8), dtype=np.int32)
        log[0, 1:, 3] = 1  # Only one discrepancy before the early reset.
        log[1, (0, 1, 24, 25, 26), 3] = 2
        packed = np.zeros((2, 27), dtype=np.int32)
        packed[1, 0] = 2  # Second drive differs from the first.
        delta = np.zeros((27, 12), dtype=np.float64)
        delta[1, 0], delta[1, 7] = 3, 4
        delta[26, 11] = -7  # Short final interval, last torque component.
        blocks = np.zeros((2, 2, 2, 2), dtype=np.float64)
        blocks[0, :1] = wrench_blocks(delta[:2])
        blocks[1] = wrench_blocks(delta)
        d = diagnostics(row, log, blocks, packed)
        self.assertEqual(d["packed_mismatch_by_world"], [1, 4])
        self.assertEqual(d["longest_mismatch_steps_by_world"], [1, 3])
        self.assertEqual(d["wrist_force_max_N"], 4)
        self.assertEqual(d["wrist_torque_max_Nm"], 7)
        self.assertAlmostEqual(d["wrist_force_rms_N"], np.sqrt(50 / (29 * 6)))
        self.assertAlmostEqual(d["wrist_torque_rms_Nm"], np.sqrt(49 / (29 * 6)))
        self.assertEqual(d["wrist_torque_rms_by_world_Nm"][0], 0)
        blocks[0, 1] = blocks[1, 1]
        with self.assertRaisesRegex(ValueError, "wrist error bounds"):
            diagnostics(row, log, blocks, packed)

    def test_training_gate(self):
        from stone.gpu.stats import classify

        # A later good frame cannot erase an earlier fault or episode end.
        record = np.zeros((4, 8), dtype=np.int32)
        record[:, 4] = record[:, 7] = 1
        record[-1, :4] = [1, 0, 1, 6]
        self.assertEqual(classify(record), (True, True))
        for i in range(record.shape[1]):
            sample = record.copy()
            if i == 3:
                sample[-1, 3] = 5
            else:
                sample[1, i] ^= 1
            self.assertEqual(classify(sample), (i not in (4, 6, 7), False))

    def test_training_reference_keeps_failure_and_stops_at_reset(self):
        from stone.gpu.evidence import training_cpu

        row = {"period_key": "case", "paired": True}
        log = np.zeros((8, 8), dtype=np.int32)
        log[5, 0] = 1
        log[:, 3] = [0, 1, 0, 1, 1, 1, 6, 6]
        state = np.zeros((8, 11, 3))
        state[1, :, 0] = 0.0004
        state[6:, :, 0] = 2
        obs = np.zeros((8, 54))
        obs[5:, 28] = 0.5
        obs[6:, 28:] = 10
        ref = {"packed_after": np.zeros(8), "next_obs": np.zeros_like(obs)}
        data = {
            "case_log": log,
            "training_cpu_xyz": np.zeros_like(state),
            "case_xyz": state,
            "case_proprio": obs,
        }
        report = training_cpu(row, data, ref)
        self.assertEqual(report["common_steps"], 6)
        self.assertEqual(report["packed_at_stop"], 1)
        self.assertEqual(report["packed_mismatch_frames"], 4)
        self.assertEqual(report["longest_mismatch_steps"], 3)
        self.assertEqual(report["longest_start_step"], 4)
        self.assertEqual(report["max_abs_control_error"], 0.5)
        self.assertAlmostEqual(report["max_position_mm"], 0.4)
        self.assertAlmostEqual(report["position_rms_mm"], 0.4 / np.sqrt(6))
        self.assertEqual(report["wrist_force_rms_N"], 0)
        ref["packed_after"] = log[:, 3].copy()
        report = training_cpu(row, data, ref)
        self.assertEqual(report["longest_mismatch_steps"], 0)
        self.assertIsNone(report["longest_start_step"])

    def test_ordered_pairs(self):
        from stone.gpu.evidence import training_comparison, training_pairs

        # Independent of CUDA availability. Pair validity requires both
        # complete tasks and the same initial state, action stream and device.
        rows = [
            {
                "preset": name,
                "repeat": i + 1,
                "period_key": str(i),
                "action_sha256": "same",
                "steps": 320,
                "group": "paired",
                "initial_sha256": "start",
                "scene_sha256": "scene",
                "versions": {},
                "gpu": "same",
                "passed": True,
                "valid": True,
                "shared_gpu": False,
                "rtf": 0.5 if name == "baseline" else 1.1,
            }
            for i, name in enumerate(("baseline", "resolved", "resolved", "baseline"))
        ]
        self.assertEqual(
            list(training_pairs(rows)), [(rows[0], rows[1]), (rows[3], rows[2])]
        )
        arrays = {str(i) + "_xyz": np.zeros((4, 11, 3), np.float32) for i in range(2)}
        arrays.update(
            {str(i) + "_proprio": np.zeros((4, 54), np.float32) for i in range(2)}
        )
        arrays["1_xyz"][2, 1, 1] = 0.001
        result = training_comparison(*rows[:2], arrays)
        self.assertAlmostEqual(result["speedup"], 2.2)
        self.assertAlmostEqual(result["max_position_mm"], 1.0)
        self.assertAlmostEqual(result["max_position_time_s"], 0.12)
        self.assertEqual(result["max_position_object"], "box0")
        rows[1]["shared_gpu"] = True
        self.assertIsNone(training_comparison(*rows[:2], arrays)["speedup"])
        rows[1]["shared_gpu"] = False
        rows[1]["passed"] = False
        self.assertIsNone(training_comparison(*rows[:2], arrays)["speedup"])
        with self.assertRaises(ValueError):
            list(training_pairs(rows[:-1]))
        rows[-1]["action_sha256"] = "different"
        with self.assertRaises(ValueError):
            list(training_pairs(rows))

    def test_independent_hull_check(self):
        from stone.gpu.verify_frames import run

        data = run(cpu_only=True)
        rows = data["cases"]
        self.assertEqual(sum(r["reason"] == "loss" for r in rows), 5)
        self.assertEqual(sum(r["reason"] == "zero" for r in rows), 8)
        for r in rows:
            self.assertLess(r["sat_gap_m"], 0)
            self.assertLess(r["cpu_gap_m"], 0)
            self.assertEqual(len(r["controls"]), 10)
            self.assertEqual(sum(x["sat_gap_m"] > 0 for x in r["controls"]), 5)
            if r["reason"] == "loss":
                before, at, after = r["normal_load_N"]
                self.assertGreater(min(before, after), 0.2)
                self.assertEqual(at, 0)
        small = run(cpu_only=True, grazing=True)["cases"]
        self.assertEqual(len(small), 2)
        for r in small:
            self.assertLess(abs(r["sat_gap_m"]), 1e-6)
            self.assertEqual(len(r["controls"]), 10)
        transfer = run(cpu_only=True, hulls=True)["cases"]
        self.assertEqual(len(transfer), 2)
        for case in transfer:
            self.assertEqual(case["geoms"], ["deck", "left_rq_right_spring_link_hull"])
            self.assertGreater(case["cpu_gap_m"], 0)
            self.assertLess(case["cpu_gap_m"], 1e-6)
            self.assertAlmostEqual(case["cpu_gap_m"], case["sat_gap_m"], places=12)
            self.assertGreater(case["normal_load_N"][1], 0)
            self.assertEqual(len(case["controls"]), 10)

    def test_replacement_requires_two_valid_witnesses(self):
        from stone.gpu.grip_checks import pair_check
        from stone.gpu.verify_frames import check_replacements, cpu_pair

        model = mj.MjModel.from_xml_string("""
        <mujoco>
          <asset>
            <mesh name="cube" scale=".5 .5 .5"
                  vertex="-1 -1 -1 -1 -1 1 -1 1 -1 -1 1 1
                           1 -1 -1  1 -1 1  1 1 -1  1 1 1"/>
          </asset>
          <worldbody>
            <geom name="a" type="box" size=".5 .5 .5"/>
            <body pos=".99 0 0">
              <freejoint/><geom name="b" type="mesh" mesh="cube"/>
            </body>
          </worldbody>
        </mujoco>
        """)
        d = mj.MjData(model)
        q = d.qpos.copy()
        gap, normal, depth = cpu_pair(model, d, q, 0, 1)
        np.testing.assert_allclose(normal, (1, 0, 0), atol=1e-8)
        pair = {
            "geoms": [0, 1],
            "kind": "reversed",
            "sat_direction": normal.tolist(),
            "sat_gap_m": gap,
            "cpu_gap_m": depth,
        }
        # The original point has the correct depth but an inverted frame
        # and a contact location displaced by the full penetration.
        old = np.array([[0, 0, 1, 0.485, 0, 0, gap, -1, 0, 0, 0, 1, 0, 0, 0, -1, 1]])
        new = np.repeat(old, 2, axis=0)
        new[:, 3] = 0.495
        new[:, 4] = [-0.2, 0.2]
        new[:, [7, 15]] = 1
        first, second, repl = check_replacements(old, new, model, q[None])
        self.assertEqual((len(first), len(second), len(repl)), (0, 0, 1))
        self.assertEqual((repl[0]["before"], repl[0]["after"]), (1, 2))
        self.assertLess(repl[0]["surface_error_m"], 1e-7)

        def compare(rows):
            return pair_check(model, d, q, 0, 1, pair, old[:, 3:16], rows[:, 3:16])

        self.assertTrue(compare(new)["aligned"])
        for column, value in ((3, 0.485), (4, 0.65), (7, -1), (6, -0.1)):
            bad = new.copy()
            bad[:, column] = value
            self.assertFalse(compare(bad)["aligned"])
            with self.assertRaises(ValueError):
                check_replacements(old, bad, model, q[None])
        with self.assertRaises(ValueError):
            check_replacements(old, new[:0], model, q[None])
        new[0, 16] = 0
        with self.assertRaises(AssertionError):
            check_replacements(old, new, model, q[None])

    def test_exploration_contact_replay(self):
        from copy import deepcopy

        from stone.gpu.evidence import BUNDLE
        from stone.gpu.verify_exploration import check

        records = json.loads((BUNDLE / "summary.json").read_text())
        reports = records["exploration_checks"]
        self.assertTrue(reports)
        for report in reports:
            check(report)
            self.assertEqual(len(report["cases"]), 2)
            for case in report["cases"]:
                self.assertLess(max(case["rejected_dot"]), -0.99)
                self.assertLess(max(case["cpu_gap_m"], case["sat_gap_m"]), -1e-6)
                self.assertTrue(case["result"]["aligned"])
                self.assertEqual(len(case["controls"]), 10)
            edited = deepcopy(report)
            edited["cases"][0]["controls"].pop()
            with self.assertRaises(ValueError):
                check(edited)
            edited = deepcopy(report)
            edited["cases"][1]["source"]["step"] += 1
            with self.assertRaises(ValueError):
                check(edited)
            edited = deepcopy(report)
            new = edited["cases"][0]["result"]["result"]
            for row in new:
                row[4:7] = [-v for v in row[4:7]]
                row[10:13] = [-v for v in row[10:13]]
            with self.assertRaises(ValueError):
                check(edited)

    def test_versioned_commands(self):
        from stone.v41 import RECORDS

        for mode in AVAILABLE:
            _, _, original, _ = archive_episode(mode)
            doc, _, cmd, data = episode(mode)
            self.assertEqual(len(cmd), len(original) + int(mode == "drop"))
            np.testing.assert_array_equal(cmd[: len(original)], original)
            self.assertFalse(cmd[len(original) :].any())
            self.assertEqual(doc["mujoco"], mj.mj_versionString())
            self.assertEqual(doc["commands_sha256"], sha256(cmd.tobytes()).hexdigest())
            self.assertEqual(data["obs"].shape, (len(cmd), 54))
            for name in ("gym", "balance"):
                meta = json.loads((RECORDS / mode / (name + ".json")).read_text())
                if name == "balance":
                    self.assertTrue(meta["passed"] and meta["exact_states"])
                    self.assertEqual(
                        meta["trajectory_sha256"], doc["trajectory_sha256"]
                    )
                else:
                    self.assertTrue(meta["exact_sensor_and_reward_float32"])
                    self.assertEqual(meta["commands_sha256"], doc["commands_sha256"])

    def test_headless(self):
        from stone.gpu.geometry import headless

        with PackingEnv(Task.gusset()) as env:
            env.reset(seed=0)
            m, d, ids = headless(env)
            self.assertEqual(
                (m.ngeom, m.nv, m.neq, m.ntendon, m.nsensor), (183, 268, 18, 124, 4)
            )
            self.assertEqual(d.ncon, env.data.ncon)
            np.testing.assert_array_equal(ids[d.contact.geom], env.data.contact.geom)
            np.testing.assert_array_equal(d.contact.dist, env.data.contact.dist)

    def test_motor_batches(self):
        t = Task.gusset()
        d = Drive(t)
        rng = np.random.default_rng(718)
        x = rng.uniform(d.low, d.limit, size=(16, 2, 7))
        np.testing.assert_array_equal(
            motor_targets(x.reshape(-1, 7), t),
            np.concatenate([motor_targets(v, t) for v in x]),
        )


@unittest.skipUnless(
    os.environ.get("STONE_TEST_CUDA") == "1",
    "set STONE_TEST_CUDA=1 for real CUDA integration",
)
class CudaTests(unittest.TestCase):
    def test_optional_rgb_is_read_only(self):
        params = {"render_mode": "rgb_array", "width": 320, "height": 240}
        with gym.make("StonePackingGussetGPU-v0", stage="unfold", **params) as env:
            env.reset()
            env.step(np.zeros(14, dtype=np.float32))
            b = env.unwrapped.batch
            s = b.engine

            def state():
                return [
                    a.numpy().copy()
                    for a in (
                        s.d.qpos,
                        s.d.qvel,
                        s.d.qacc_warmstart,
                        s.d.time,
                        s.d.ctrl,
                        s.d.sensordata,
                    )
                ]

            before = state()
            samples = b.worlds[0].audit.samples
            frame = env.render()
            self.assertEqual(frame.shape, (240, 320, 3))
            self.assertEqual(frame.dtype, np.uint8)
            self.assertGreater(frame.std(), 1)
            view = env.unwrapped.view
            self.assertEqual(view.display.ncon, 0)
            np.testing.assert_array_equal(view.display.qpos, before[0][0])
            np.testing.assert_allclose(
                view.display.xpos, s.d.xpos.numpy()[0], rtol=0, atol=2e-6
            )
            self.assertEqual(b.worlds[0].audit.samples, samples)
            for a, c in zip(before, state(), strict=True):
                np.testing.assert_array_equal(a, c)
        vec = gym.make_vec(
            "StonePackingGussetGPU-v0",
            num_envs=2,
            stage=["draw", "insert"],
            camera="left_camera",
            **params,
        )
        try:
            vec.reset()
            frames = vec.render()
            self.assertEqual(len(frames), 2)
            self.assertTrue(all(x.shape == (240, 320, 3) for x in frames))
            self.assertFalse(np.array_equal(*frames))
        finally:
            vec.close()

    def test_ccd_at_frozen_poses(self):
        from mujoco_warp._src import collision_driver

        from stone.gpu.verify_frames import run

        original = collision_driver.convex_narrowphase
        results = run()["cases"]
        self.assertIs(collision_driver.convex_narrowphase, original)
        self.assertEqual(sum(row["changed_frames"] for row in results), 14)
        for row in results:
            self.assertEqual(len(row["additional_pairs"]), int(row["reason"] == "loss"))
            for item in row["controls"]:
                self.assertEqual(bool(item["robust"]), item["target_um"] < 0)
        for row in run(grazing=True)["cases"]:
            self.assertEqual(row["changed_frames"], 1)
            self.assertFalse(row["additional_pairs"])
            np.testing.assert_array_equal(
                row["native_pair"][0][:4], row["recovered_pair"][0][:4]
            )
        for row in run(hulls=True)["cases"]:
            self.assertEqual(row["legacy_fault"], 8)
            self.assertEqual(row["changed_frames"], 1)
            self.assertEqual(row["hull_completions"], 1)
            self.assertFalse(row["additional_pairs"])
            self.assertEqual(row["native_count"], row["corrected_count"])
            for c in row["controls"]:
                if c["target_um"] < 0:
                    self.assertGreater(c["robust_dot"], 0.99)
                else:
                    self.assertFalse(c["robust"])
        self.assertIs(collision_driver.convex_narrowphase, original)

    def test_depth_replay_and_overlap_controls(self):
        from stone.gpu.verify_depth import controls, run

        for preset in (
            "checked",
            "checked64",
            "grouped",
            "precise",
            "precise64",
            "precise_grouped",
            "sat",
            "sat64",
            "sat_grouped",
            "sat_axis",
            "sat_axis64",
            "sat_axis_grouped",
            "sat_bidir",
            "sat_bidir64",
            "sat_bidir_grouped",
        ):
            with self.subTest(preset=preset):
                replay = run(preset)
                self.assertEqual(replay["preset"], preset)
                self.assertEqual(len(replay["cases"]), 3)
                for case in replay["cases"]:
                    self.assertEqual(
                        len(case["measurements"]), len(controls(preset)) + 1
                    )

    def test_same_state(self):
        from dataclasses import replace

        from stone.gpu.bridge import PRESETS
        from stone.gpu.verify_kernels import check_grouping, check_scene

        self.assertEqual(
            PRESETS[BATCH_PRESET],
            replace(
                PRESETS[DEFAULT_PRESET],
                ccd_threads=64,
                scheduled=True,
                grouped_pairs=True,
            ),
        )
        self.assertEqual(
            PRESETS[DEFAULT_PRESET],
            replace(
                PRESETS["hulls"],
                multi_axis=True,
                orient_frames=True,
                mesh_depth=True,
                submicron=True,
                full_sat=True,
                axis_retry=True,
                bidirectional=True,
            ),
        )
        self.assertEqual(
            PRESETS["convex64"],
            replace(PRESETS["hulls64"], multi_axis=True, orient_frames=True),
        )
        rows = check_grouping(BATCH_PRESET, "cuda:0")
        self.assertEqual(
            {(r["worlds"], r["stage"]) for r in rows},
            {(w, k) for w in (33, 64) for k in ("pick2", "insert", "mixed")},
        )
        self.assertGreater(min(r["candidates"] for r in rows), 0)
        for name in (DEFAULT_PRESET, BATCH_PRESET):
            with self.subTest(preset=name):
                rows = check_scene(steps=3, preset=name)
                self.assertEqual(len(rows), 3)
                self.assertTrue(all(r["contacts_exact"] > 0 for r in rows))

    def test_rejected_transitions(self):
        from stone.gpu.verify_exploration import run

        result = run(BATCH_PRESET)
        self.assertTrue(all(r["result"]["aligned"] for r in result["cases"]))

    def test_mixed_convergence(self):
        import warp as wp

        from stone.gpu.directions import _check, _needed

        # A finished world, three independently sufficient convergence
        # cases, an exact tolerance tie and a negative cost improvement.
        with wp.ScopedDevice("cuda:0"):
            done = wp.array([True, False, False, False, False, False], dtype=bool)
            tolerance = wp.array([0.25], dtype=float)
            scale = wp.ones(6, dtype=float)
            dot = wp.array([1, 1, 1, 0.01, 0.0625, 1], dtype=float)
            change = wp.array([1, 1, 0.125, 0, 0.25, -1], dtype=float)
            alpha = wp.array([1, 0, 1, 1, 1, 1], dtype=float)
            mask = wp.empty(6, dtype=bool)
            for early in (False, True):
                live = wp.zeros(1, dtype=int)
                counts = wp.zeros((6, 2), dtype=int)
                wp.launch(
                    _needed,
                    dim=6,
                    inputs=[
                        done,
                        tolerance,
                        scale,
                        dot,
                        change,
                        alpha,
                        mask,
                        live,
                        counts,
                        early,
                    ],
                )
                expected = [True, True, True, not early, False, False]
                np.testing.assert_array_equal(mask.numpy(), expected)
                self.assertEqual(live.numpy()[0], 1)
                np.testing.assert_array_equal(counts.numpy()[0], 0)
                # A missed native stop must be a hard error.
                faults = wp.zeros(6, dtype=int)
                wp.launch(_check, dim=6, inputs=[mask, done, faults])
                np.testing.assert_array_equal(
                    faults.numpy(), [0, 4, 4, 0 if early else 4, 0, 0]
                )

    def test_failure_and_reset(self):
        from stone.gpu.env import Batch
        from stone.paper_stages import STARTS

        stage = ("before_drop", "unfold", None)
        i = STARTS["drop"]["before_drop"]
        j = STARTS["success"]["unfold"]
        _, _, drop, failed = episode("drop")
        _, _, controls, positive = episode("success")
        count = len(drop) - i
        commands = np.stack(
            [drop[i:], controls[j : j + count], controls[:count]], axis=1
        )
        with Batch(3, stage=stage, evaluator="verify") as b:
            first, _ = b.reset()
            selected = [failed["obs"][i], positive["obs"][j], positive["obs"][0]]
            np.testing.assert_allclose(first, selected, atol=1e-6)
            for action in commands:
                last, _, end, trunc, info = b.step(action)
                if end[0] or trunc[0]:
                    break
            self.assertTrue(end[0] and info[0]["spilled"])
            np.testing.assert_array_equal(end, [True, False, False])
            self.assertFalse(trunc.any())
            self.assertTrue(info[0]["integrity"])
            self.assertFalse(info[0]["is_success"])
            with self.assertRaises(RuntimeError):
                b.step(commands[0])
            restart, _ = b.reset(end)
            np.testing.assert_array_equal(restart[0], first[0])
            np.testing.assert_array_equal(restart[1:], last[1:])
            self.assertEqual(b.worlds[0].audit.samples, 80 * i)
            self.assertGreater(b.worlds[1].audit.samples, 80 * j)
            self.assertFalse(b.step(commands[0])[2][0])

    def test_direction(self):
        from stone.gpu.verify_solver import SOLVERS, verify

        for cls in SOLVERS:
            result = verify(implementation=cls)
            self.assertLess(max(result["relative_residual"]), 1e-5)

    def test_gyms(self):
        for settings in ("baseline", NATIVE_PRESET, DEFAULT_PRESET):
            with gym.make("StonePackingGussetGPU-v0", settings=settings) as env:
                obs, _ = env.reset(seed=0)
                self.assertTrue(env.observation_space.contains(obs))
                _, _, u, ref = episode("success")
                np.testing.assert_allclose(obs["proprio"], ref["obs"][0], atol=1e-6)
                x, r, t, tr, info = env.step(u[0])
                self.assertTrue(env.observation_space.contains(x))
                self.assertTrue(
                    np.isfinite(r) and not t and not tr and info["integrity"]
                )
                self.assertEqual(info["gpu_flags"], 0)
                np.testing.assert_allclose(
                    x["proprio"][28:42], ref["next_obs"][0, 28:42], atol=1e-7
                )
                np.testing.assert_allclose(
                    x["proprio"][:14], ref["next_obs"][0, :14], atol=1e-4
                )
                with self.assertRaises(ValueError):
                    env.step(np.full(14, np.nan))

    def test_device_and_reset(self):
        import warp as wp

        from stone.gpu.device import DevicePhysics
        from stone.gpu.env import Batch

        a = np.zeros((2, 14), np.float32)
        a[:, 0] = [-0.05, 0.07]
        with Batch(2) as b:
            initial, _ = b.reset()
            x, _, t, tr, infos = b.step(a)
            self.assertTrue(all(i["integrity"] for i in infos))
            self.assertFalse(t.any() or tr.any())
            self.assertGreater(x[1, 28] - x[0, 28], 0.002)
            self.assertEqual([e.audit.samples for e in b.worlds], [80, 80])
            y, _ = b.reset([True, False])
            np.testing.assert_array_equal(initial[0], y[0])
            np.testing.assert_array_equal(x[1], y[1])
            b.step(a)
            self.assertEqual([e.audit.samples for e in b.worlds], [80, 160])
        with DevicePhysics(2) as scene:
            scene.reset()
            obs, mask = scene.step(wp.array(a, device=scene.device))
            np.testing.assert_array_equal(mask.numpy(), [0, 0])
            np.testing.assert_allclose(x[:, 28:42], obs.numpy()[:, 28:42], atol=1e-7)
            a[1, 5] = np.nan
            _, mask = scene.step(wp.array(a, device=scene.device))
            self.assertTrue(int(mask.numpy()[1]) & (1 << 16))
            scene.reset()
            self.assertFalse(mask.numpy().any())

    def test_stage_controls(self):
        from stone.gpu.env import Batch

        _, _, u, ref = episode("success")
        with Batch(2, settings="schur", stage="insert") as b:
            obs, _ = b.reset()
            i = b.worlds[0].steps
            np.testing.assert_allclose(obs[1], ref["obs"][i], atol=1e-6)
            for a in u[i : i + 8]:
                _, _, _, _, info = b.step(np.tile(a, (2, 1)))
                self.assertTrue(all(v["integrity"] for v in info))
            self.assertEqual(b.worlds[1].audit.samples, (i + 8) * 80)

    def test_vector(self):
        env = gym.make_vec(
            "StonePackingGussetGPU-v0", num_envs=3, stage="insert", evaluator="verify"
        )
        try:
            start, _ = env.reset(seed=0)
            self.assertTrue(env.observation_space.contains(start))
            self.assertEqual(env.action_space.shape, (3, 14))
            actions = np.zeros((3, 14), np.float32)
            actions[:, 2] = [-0.02, 0.02, 0.03]
            obs, r, t, tr, info = env.step(actions)
            self.assertTrue(env.observation_space.contains(obs))
            self.assertFalse((t | tr).any())
            self.assertTrue(info["integrity"].all() and np.isfinite(r).all())
            self.assertGreater(obs["proprio"][2, 30], obs["proprio"][0, 30])
            mask = np.array([True, False, True])
            x, info = env.reset(options={"reset_mask": mask})
            np.testing.assert_array_equal(info["_integrity"], mask)
            np.testing.assert_array_equal(x["proprio"][mask], start["proprio"][mask])
            np.testing.assert_array_equal(x["proprio"][~mask], obs["proprio"][~mask])
        finally:
            env.close()

    def test_contact_columns(self):
        import warp as wp

        from stone.gpu.env import Batch
        from stone.gpu.paths import Jacobian

        with Batch(2, stage="insert", settings="schur") as b:
            b.reset()
            j = b.worlds[0].steps
            u = episode("success")[2][j]
            b.step(np.stack([u, -u]))
            s = b.engine
            data = s.d
            c, e = data.contact, data.efc
            n = int(data.nacon.numpy()[0])
            world = c.worldid.numpy()[:n]
            rows = c.efc_address.numpy()[:n, :3]
            w = np.broadcast_to(world[:, None], rows.shape)
            valid = rows >= 0
            w, r = w[valid], rows[valid]
            self.assertGreater(len(r), 0)
            base, nnz = e.J_rowadr.numpy()[w, r], e.J_rownnz.numpy()[w, r]
            i, k = np.nonzero(np.arange(int(nnz.max())) < nnz[:, None])
            cols = base[i] + k

            def sample():
                return (
                    e.J_colind.numpy()[w[i], 0, cols],
                    e.J.numpy()[w[i], 0, cols],
                    e.Jqvel.numpy()[w, r],
                )

            ref = sample()
            with wp.ScopedDevice(s.device):
                jac = Jacobian(
                    s.bridge.solver.mj_model, s.m, data, s.component_solve.fault
                )
                jac.launch(wp.launch)
            actual = sample()
            self.assertFalse(jac.fault.numpy().any())
            np.testing.assert_array_equal(actual[0], ref[0])
            np.testing.assert_allclose(actual[1], ref[1], rtol=2e-6, atol=1e-6)
            np.testing.assert_allclose(actual[2], ref[2], rtol=2e-6, atol=1e-6)

    def test_control_sequences(self):
        from types import SimpleNamespace

        import warp as wp

        from stone.gpu.actions import DeviceDrive

        t = Task.gusset()
        drive = Drive(t)
        with wp.ScopedDevice("cuda:0"):
            streams = [episode(k)[2] for k in AVAILABLE]
            n = len(streams)
            stub = SimpleNamespace(
                drive=drive,
                task=t,
                initial=drive.target,
                n=n,
                targets=wp.empty((n, 2, 14), dtype=wp.float64),
            )
            cmd = DeviceDrive(stub)
            padded = np.zeros((max(map(len, streams)), n, 14), np.float32)
            for i, u in enumerate(streams):
                padded[: len(u), i] = u
            pose = np.tile(drive.target, (n, 1))
            error = 0.0
            for action in padded:
                cmd.apply(wp.array(action, dtype=float))
                pose = np.clip(
                    pose + np.clip(action.reshape(-1, 7), -1, 1) * drive.increments,
                    drive.low,
                    drive.limit,
                )
                ctrl = motor_targets(pose, t).reshape(n, 14)
                error = max(error, abs(ctrl - cmd.motor.numpy()[:, 1]).max())
            self.assertLess(error, 1e-10)
            self.assertFalse(cmd.bad.numpy().any())

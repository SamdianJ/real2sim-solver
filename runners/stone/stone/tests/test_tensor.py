"""CPU and true-device checks for the scored Warp interface."""

from __future__ import annotations

import importlib.util
import os
import unittest
from types import SimpleNamespace

import mujoco as mj
import numpy as np

from stone.config import Task
from stone.env import PackingEnv
from stone.paper_gym import episode
from stone.paper_stages import NAMES, load_start
from stone.tests.test_window import record

PACKAGES = (
    mj.mj_versionString() == "4.1.0"
    and importlib.util.find_spec("warp") is not None
    and importlib.util.find_spec("mujoco_warp") is not None
    and importlib.util.find_spec("newton") is not None
)


def check_cpu(stage, modify=None):
    """Use real 4.1 substeps to check the same scoring kernels without CUDA."""
    import warp as wp

    from stone.gpu.batch_speed import _carton_history
    from stone.gpu.env import _ReadbackDrive
    from stone.gpu.score import DeviceScore
    from stone.gpu.tape import FrameAudit
    from stone.gpu.verify_tensor import comparison

    with PackingEnv(Task.gusset()) as e, wp.ScopedDevice("cpu"):
        load_start(stage).restore(e)
        u = episode(NAMES[stage])[2][e.steps]
        if modify == "timeout":
            e.steps = round(e.task.horizon_s / e.task.control_dt) - 1
        score = DeviceScore([e])
        raw = record(e, u)
        if modify == "external":
            raw[0][17, 5] |= 4
        if modify == "depth":
            raw[2][7, 0, 2] = -0.003
        if modify == "load":
            raw[2][53, 0, 4] = 130.0
        if modify == "sync":
            ids = raw[1][2, -100:-50]
            raw[1][2, -50 + int(np.flatnonzero(ids == 2)[0])] = 0.02
        rec = SimpleNamespace(
            **{
                k: wp.array(v[None])
                for k, v in zip(("stats", "state", "contacts"), raw, strict=True)
            }
        )
        errors = wp.zeros(1, dtype=int)
        score.evaluate(
            rec,
            wp.array(e.data.qvel[None], dtype=float),
            wp.array(e.data.cvel[None], dtype=wp.spatial_vector),
            wp.array(u[None], dtype=float),
            errors,
        )
        e.drive = _ReadbackDrive(e.task)
        e.drive.frame = FrameAudit(e, raw, "verify")
        _, r, t, a, info = e.step(u)
        comparison(
            e, score.trays.numpy()[0], score.boxes.numpy()[0], score.results.numpy()[0]
        )
        history = wp.zeros((1, 2, 10), dtype=wp.uint8)
        wp.launch(_carton_history, dim=(1, 10), inputs=[1, score.boxes, history])
        history = history.numpy()
        assert not history[0, 0].any()
        boxes = score.boxes.numpy()[0]
        for bit, flag in enumerate(
            ("lifted", "carried", "delivered", "supported", "seated", "packed")
        ):
            np.testing.assert_array_equal((history[0, 1] >> bit) & 1, boxes[flag])
        for h in range(2):
            np.testing.assert_array_equal(
                (history[0, 1] >> (6 + h)) & 1, boxes["in_transit"][:, h]
            )
        np.testing.assert_allclose(score.reward.numpy()[0], r, rtol=0, atol=2e-6)
        np.testing.assert_array_equal(
            [
                score.terminated.numpy()[0],
                score.truncated.numpy()[0],
                errors.numpy()[0],
            ],
            [t, a, 0],
        )
        return info["outcome"], r


@unittest.skipUnless(PACKAGES, "needs the 4.1 GPU packages, no driver required")
class CPUScoring(unittest.TestCase):
    def test_withdrawal_capture_and_independent_recheck(self):
        """Exercise the actual capture kernels without requiring a GPU."""
        import warp as wp

        from stone.gpu.record import NQ, R
        from stone.gpu.support_checks import inspect
        from stone.gpu.support_probe import SupportProbe

        with PackingEnv(Task.gusset()) as e:
            load_start("withdraw").restore(e)
            prior = e.data.qpos.astype(np.float32)
            stats, state, contacts = record(e, episode("success")[2][e.steps])
            deck = e.model.geom("deck").id
            assigned = e.audit.a[deck] == 16
        # Copy real CPU frames for the control. Remove only deck/carton 1
        # rows at the two boundary ticks to exercise the loss recorder.
        history = np.zeros((4, 2, 10), dtype=np.uint8)
        history[1:, 0, 1] = 63
        data = np.repeat(contacts[None], 4, axis=0)
        sizes = np.repeat(stats[None], 4, axis=0)
        loads = np.zeros((4, 80, 25), dtype=float)
        for w in range(4):
            for k in range(80):
                row = data[w, k, : sizes[w, k, 4]]
                g, h = row[:, :2].astype(int).T
                take = ((g == deck) & assigned[h]) | ((h == deck) & assigned[g])
                if (w, k) in ((1, 0), (2, 79), (3, 17)):
                    size = int((~take).sum())
                    row[:size] = row[~take]
                    sizes[w, k, 4] = size
                else:
                    loads[w, k, 16] = row[take & (row[:, 3] >= 0), 4].sum(dtype=float)
        self.assertGreater(loads[0, :, 16].min(), 3.71)
        with wp.ScopedDevice("cpu"):
            tape = SimpleNamespace(
                contacts=wp.array(data),
                state=wp.array(np.repeat(state[None], 4, axis=0)),
                stats=wp.array(sizes),
            )
            env = SimpleNamespace(
                count=4,
                begin=1,
                slot=1,
                history=wp.array(history),
                engine=SimpleNamespace(tape=tape),
                probe=SimpleNamespace(prior=wp.array(np.tile(prior, (4, 1)))),
                score=SimpleNamespace(loads=wp.array(loads)),
                support=wp.array(loads[:, None, :, 15:].copy()),
            )
            probe = SupportProbe(env)
            probe.clear()
            probe.capture(env)
            # World 3 already ended before the selected cycle.
            fields = probe.save([0, 0, 2, 1])
            arrays = {"a_" + k: v for k, v in fields.items()}
            arrays["a_support"] = env.support.numpy()
        np.testing.assert_array_equal(arrays["a_support_pose"][0, 0, :NQ], prior)
        np.testing.assert_array_equal(
            arrays["a_support_pose"][1, 2, :NQ], state[78, :NQ]
        )
        summary = {
            "start_step": 2,
            "losses": [
                {"step": 2, "world": w, "box": 1, "min_tick": t}
                for w, t in ((1, 0), (2, 79))
            ],
        }
        row = {"worlds": 4, "period_key": "a"}
        a, b, control = inspect(row, arrays, summary)
        for frame in (a["frames"][0], b["frames"][2]):
            self.assertEqual(frame["evidence"], "overlap_without_contacts")
            self.assertEqual(frame["force_N"], 0)
        self.assertEqual(control["frames"][1]["evidence"], "active_constraints")
        arrays["a_support"][0, 0, 40, 1] += 1
        with self.assertRaisesRegex(ValueError, "inconsistent support"):
            inspect(row, arrays, summary)
        arrays["a_support_pose"][0, 0, R:] = 0
        with self.assertRaisesRegex(ValueError, "pre-integration"):
            inspect(row, arrays, summary)

    def test_actor_critic_timeouts_and_terminals(self):
        import warp as wp

        from stone.gpu.learn import learn
        from stone.gpu.verify_learning import audit

        class Outcomes:
            device = "cpu"
            count = 3
            fault = 0

            def reset(self):
                self.step_no = 0
                self.obs = wp.zeros((3, 54), dtype=float)
                return self.obs

            def step(self, action):
                self.step_no += 1
                t = self.step_no
                x = np.full((3, 54), t / 10, np.float32)
                terminal = np.array([t % 2 == 0, False, False])
                timeout = np.array([False, t % 3 == 0, False])
                final = wp.array(x, copy=True)
                x[terminal | timeout] = 0
                self.obs.assign(x)
                return (
                    self.obs,
                    wp.array(
                        np.array([0.4, -0.2, 0.8], np.float32) + action.numpy()[:, 0]
                    ),
                    wp.array(terminal),
                    wp.array(timeout),
                    {
                        "final_observation": final,
                        "errors": wp.array([0, 0, self.fault], dtype=int),
                    },
                )

        env = Outcomes()
        cfg, values = learn(env, updates=3, horizon=4, lr=0.002)
        report = audit(cfg, values)
        self.assertEqual(
            (report["transitions"], report["terminations"], report["truncations"]),
            (36, 6, 4),
        )
        self.assertGreater(min(report["actor_step_l2"]), 0)
        # The first timeout of the second batch must bootstrap a nonzero critic.
        values["final"][5, 1] = values["obs"][6, 1]
        with self.assertRaises(AssertionError):
            audit(cfg, values)
        env.fault = 8
        with self.assertRaisesRegex(
            FloatingPointError, "update 1, step 0, world 2, errors=0x8 .*NARROWPHASE"
        ):
            learn(env, updates=1, horizon=2)
        env.fault = 1 << 22
        with self.assertRaisesRegex(FloatingPointError, "world 2, .*contact frame"):
            learn(env, updates=1, horizon=2)
        env.fault = 1 << 13
        with self.assertRaisesRegex(
            FloatingPointError, "world 2, .*unresolved mesh depth"
        ):
            learn(env, updates=1, horizon=2)

    def test_search_telemetry_does_not_clear_overflow(self):
        import warp as wp

        from stone.gpu.manifold import SearchCounts

        with wp.ScopedDevice("cpu"):
            data = SimpleNamespace(nworld=3, overflow=wp.array([1, 0, 4], dtype=int))
            counters = SearchCounts(data)
            counters.recovered.fill_(6)
            counters.replaced.fill_(2)
            np.testing.assert_array_equal(
                counters.storage.numpy(), [1, 0, 4, 6, 6, 6, 2, 2, 2]
            )
            data.overflow.fill_(8)
            counters.clear()
            np.testing.assert_array_equal(
                counters.storage.numpy(), [8, 8, 8, 0, 0, 0, 0, 0, 0]
            )
            data.overflow = wp.zeros(3, dtype=int)
            with self.assertRaises(RuntimeError):
                counters.search(None, data, None, None)

    def test_grip_probe_times_and_pose(self):
        import warp as wp

        from stone.gpu.batch_data import GRIP_KEYS, losses
        from stone.gpu.grip_probe import GripProbe
        from stone.gpu.tape import NQ, STRIDE

        # Synthetic detector test, isolated from the simulator. Opposed pads
        # drop below threshold at slot 43 for one hand and slot 0 for another.
        history = np.zeros((3, 2, 10), np.uint8)
        history[:, 0, 0] = [64, 128, 64]
        history[2, 1, 0] = 4
        loads = np.zeros((3, 80, 241))
        loads[:, :, [25, 35, 81]] = 1
        loads[:, :, 121] = -1
        loads[0, 43, 25] = 0.2
        states = np.zeros((3, 81, STRIDE), np.float32)
        states[:, :, 0] = np.arange(81)
        states[0, 43, NQ] = 7
        with wp.ScopedDevice("cpu"):
            tape = SimpleNamespace(
                contacts=wp.zeros((3, 81, 4, 16), dtype=float),
                state=wp.array(states),
                stats=wp.zeros((3, 81, 6), dtype=int),
            )
            env = SimpleNamespace(
                engine=SimpleNamespace(
                    tape=tape, d=SimpleNamespace(qpos=wp.zeros((3, NQ), dtype=float))
                ),
                count=3,
                slot=1,
                history=wp.array(history),
                score=SimpleNamespace(loads=wp.array(loads)),
            )
            probe = GripProbe(env)
            probe.prior.fill_(99.0)
            probe.capture(env)
            result = probe.save()
            row = {
                "worlds": 3,
                "control_steps": 2,
                "first_end_steps": [0, 0, 0],
                "settings": {"nconmax": 4},
            }
            records = losses(row, history, [result[k] for k in GRIP_KEYS])
            self.assertEqual(
                [(x["hand"], x["tick"]) for x in records], [(0, 43), (1, 0)]
            )
            np.testing.assert_array_equal(result["grip_pose"][:, 0], [42, 99])
            self.assertEqual(result["grip_pose"][0, NQ], 7)
            probe.clear()
            self.assertFalse(probe.save()["grip_pose"].size)
            result["grip_witness"][0, 0, 3] = 1.0
            with self.assertRaisesRegex(ValueError, "unconfirmed grip"):
                losses(row, history, [result[k] for k in GRIP_KEYS])

    def test_contact_history_excludes_observation_and_unused_rows(self):
        import warp as wp

        from stone.gpu.batch_data import numerical_summary
        from stone.gpu.batch_speed import _record_contacts

        with wp.ScopedDevice("cpu"):
            stats = np.zeros((2, 81, 6), dtype=np.int32)
            stats[:, :, 4] = 2
            stats[0, 70, 4] = 261  # Also exercise the second lane stride.
            stats[0, 70, 2] = 9
            rows = np.zeros((2, 81, 270, 16), np.float32)
            rows[:, :, :, 7] = 1
            for w, j, i, load in (
                (0, 70, 260, 7),
                (0, 5, 1, 0),
                (1, 1, 2, 11),  # Beyond the live count.
                (1, 80, 0, 21),  # Boundary forward, excluded.
                (1, 4, 1, 9),  # Disabled constraint.
            ):
                rows[w, j, i, 7] = 0
                rows[w, j, i, 4] = load
            rows[1, 4, 1, 3] = -1
            counts = wp.zeros((2, 1, 6), dtype=int)
            peaks = wp.zeros((2, 1), dtype=float)
            wp.launch(
                _record_contacts,
                dim=(2, 80, 256),
                inputs=[0, wp.array(stats), wp.array(rows), counts, peaks],
            )
            result = numerical_summary(counts.numpy(), peaks.numpy())
            self.assertEqual(result["contact_rows"], 2 * 80 * 2 + 259)
            self.assertEqual(result["solver_iterations"], 9)
            self.assertEqual(result["zero_normal_rows"], 2)
            self.assertEqual(result["loaded_zero_by_world"], [1, 0])
            self.assertEqual(result["zero_normal_peak_N"], 7)
            with self.assertRaisesRegex(ValueError, "contact counts"):
                numerical_summary(counts.numpy(), np.zeros((2, 1)))

    def test_scoring(self):
        for stage in (
            "draw",
            "transfer",
            "unfold",
            "slide",
            "insert",
            "withdraw",
            "before_drop",
        ):
            with self.subTest(stage=stage):
                check_cpu(stage)

    def test_rejection(self):
        for key in ("external", "depth", "load", "sync"):
            with self.subTest(key=key):
                label, r = check_cpu("insert", key)
                self.assertEqual(label, "invalid_contact")
                self.assertLess(r, 0)
        self.assertEqual(check_cpu("draw", "timeout")[0], "timeout")


@unittest.skipUnless(
    os.getenv("STONE_TEST_CUDA") == "1", "requires an actual CUDA device"
)
class TensorTests(unittest.TestCase):
    def test_pre_reset_carton_history(self):
        import warp as wp

        from stone.gpu import BATCH_PRESET
        from stone.gpu.batch_speed import _WithHistory

        with _WithHistory(
            2, stage=["withdraw", "unfold"], settings=BATCH_PRESET
        ) as env:
            initial = env.reset().numpy().copy()
            u = np.empty((98, 2, 14), np.float32)
            u[:, 0] = episode("success")[2][-98:]
            u[:, 1] = episode("success")[2][457:555]
            commands = wp.array(u, device=env.device)
            env.history = wp.empty((2, len(u), 10), dtype=wp.uint8, device=env.device)
            packed = []
            for j in range(len(u)):
                env.slot = j
                obs, _, term, trunc, info = env.step(commands[j])
                np.testing.assert_array_equal(info["errors"].numpy(), 0)
                np.testing.assert_array_equal(term.numpy(), [j == 97, False])
                self.assertFalse(trunc.numpy().any())
                packed.append(info["packed"].numpy().copy())
            self.assertTrue(info["is_success"].numpy()[0])
            np.testing.assert_array_equal(obs.numpy()[0], initial[0])
            history = env.history.numpy()
            np.testing.assert_array_equal(
                ((history & 32) != 0).sum(axis=-1), np.array(packed).T
            )
            # Six real deliveries are still visible in the terminal record.
            np.testing.assert_array_equal(
                np.flatnonzero(history[0, -1] & 4), [0, 1, 2, 5, 6, 7]
            )

    def test_gpu_transitions(self):
        import warp as wp

        from stone.gpu.tensor import TensorEnv

        wp.config.log_level = wp.LOG_WARNING
        with TensorEnv(3, stage=["before_drop", "insert", "unfold"]) as env:
            with self.assertRaises(RuntimeError):
                env.step(None)
            init = env.reset().numpy().copy()
            self.assertEqual(init.shape, (3, 54))
            self.assertFalse(np.array_equal(init[0], init[1]))
            with self.assertRaises(ValueError):
                env.step(wp.zeros((3, 14), dtype=float, device="cpu"))
            actions = episode("drop")[2][-29:]
            u = np.zeros((29, 3, 14), np.float32)
            u[:, 0] = actions
            u[:, 1] = episode("success")[2][3575:3604]
            u[:, 2] = episode("success")[2][457:486]
            controls = wp.array(u, device=env.device)
            for j in range(len(u)):
                obs, r, t, tr, info = env.step(controls[j])
                np.testing.assert_array_equal(info["errors"].numpy(), 0)
                np.testing.assert_array_equal(t.numpy(), [j == 28, False, False])
                self.assertFalse(tr.numpy().any())
                self.assertTrue(info["integrity"].numpy().all())
                self.assertTrue(np.isfinite(r.numpy()).all())
            self.assertLess(r.numpy()[0], -4)
            np.testing.assert_array_equal(info["spilled"].numpy(), [True, False, False])
            np.testing.assert_array_equal(obs.numpy()[0], init[0])
            np.testing.assert_array_equal(
                obs.numpy()[1:], info["final_observation"].numpy()[1:]
            )
            self.assertFalse(
                np.array_equal(obs.numpy()[0], info["final_observation"].numpy()[0])
            )
            np.testing.assert_array_equal(
                env.score.trays.numpy()["steps"], [3476, 3604, 486]
            )
            # Next action belongs to the reset world. The others have no reset.
            obs, r, t, tr, info = env.step(controls[0])
            np.testing.assert_array_equal(
                env.score.trays.numpy()["steps"], [3477, 3605, 487]
            )
            self.assertFalse(t.numpy().any() or tr.numpy().any())
            self.assertTrue(np.isfinite(obs.numpy()).all())

    def test_bad_action(self):
        import warp as wp

        from stone.gpu.tensor import TensorEnv

        with TensorEnv(2, stage="insert") as env:
            initial = env.reset().numpy().copy()
            u = wp.zeros((2, 14), device=env.device)
            data = u.numpy()
            data[0, 1] = np.nan
            u.assign(data)
            obs, r, t, tr, info = env.step(u)
            np.testing.assert_array_equal(info["errors"].numpy(), [1 << 16, 0])
            np.testing.assert_array_equal(t.numpy(), [True, False])
            self.assertFalse(tr.numpy().any())
            self.assertLess(r.numpy()[0], 0)
            np.testing.assert_array_equal(obs.numpy()[0], initial[0])
            u.zero_()
            obs, _, _, _, info = env.step(u)
            np.testing.assert_array_equal(info["errors"].numpy(), [0, 0])
            self.assertTrue(np.isfinite(obs.numpy()).all())

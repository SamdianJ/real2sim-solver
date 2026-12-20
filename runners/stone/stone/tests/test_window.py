"""Replay recorded 4.1 substeps with both contact evaluators, without CUDA."""

import unittest

import mujoco as mj
import numpy as np

from stone.config import Task
from stone.env import PackingEnv
from stone.paper_gym import episode
from stone.paper_stages import NAMES, load_start


def record(e, action):
    from stone.gpu.record import NE, STRIDE, WIDTH, E, I, R, T, X

    d = e.data
    stats = np.zeros((81, 6), dtype=np.int32)
    state = np.empty((81, STRIDE), dtype=np.float32)
    contacts = np.zeros((81, 256, WIDTH), dtype=np.float32)
    k = 0

    def capture():
        nonlocal k
        stats[k, 3:5] = [d.ne, d.ncon]
        state[k, :T] = d.qpos
        state[k, T:X] = d.ten_length
        state[k, X:R] = d.xpos.ravel()
        state[k, R:I] = d.xquat.ravel()
        state[k, I:E] = d.efc_id[:NE]
        state[k, E:] = d.efc_pos[:NE]
        c = d.contact
        row = contacts[k, : d.ncon]
        row[:, :2] = c.geom
        row[:, 2] = c.dist
        row[:, 3] = c.efc_address
        ix = c.efc_address
        row[:, 4:7] = d.efc_force[np.maximum(ix, 0)[:, None] + np.arange(3)]
        row[:, 7:] = c.frame
        k += 1

    e.drive.apply(e.model, d, action, capture)
    capture()
    return stats, state, contacts


def compare_stage(stage, count, skip=0):
    from stone.gpu.record import FrameAudit

    with PackingEnv(Task.gusset()) as e:
        load_start(stage).restore(e)
        _, _, actions, _ = episode(NAMES[stage])
        for u in actions[e.steps : e.steps + skip]:
            e.step(u)
        for u in actions[e.steps : e.steps + count]:
            e.audit.start_interval()
            raw = record(e, u)
            try:
                FrameAudit(e, raw, "verify").apply(e.audit)
            except AssertionError as exc:
                raise AssertionError(f"{stage}, step {e.steps + 1}") from exc
            e.steps += 1
            e.audit.finish_interval()


@unittest.skipUnless(
    mj.mj_versionString() == "4.1.0",
    "requires MuJoCo 4.1, no driver required",
)
class WindowTests(unittest.TestCase):
    def test_incident_loads_and_alignment(self):
        from stone.gpu.incidents import audit_frame

        with PackingEnv(Task.gusset()) as e:
            pre = load_start("insert")
            pre.restore(e)
            prior = e.data.qpos.astype(np.float32)
            stats, state, contact = record(e, episode("success")[2][e.steps])
            active = np.arange(contact.shape[1])[None] < stats[:, 4, None]
            loads = np.zeros((80, 65))
            for j in range(80):
                rows = contact[j, active[j] & (contact[j, :, 3] >= 0)]
                u, v = rows[:, :2].astype(int).T
                loads[j] = np.bincount(
                    e.audit.a[u, v], weights=rows[:, 4], minlength=65
                )
            raw = {
                "prior": prior,
                "state": state,
                "stats": stats,
                "contact": contact[active],
                "qvel": e.data.qvel.copy(),
                "cvel": e.data.cvel.copy(),
                "loads": loads,
                "invalid": np.zeros(80, dtype=int),
            }
            pre.restore(e)
            check = audit_frame(e, raw)
            self.assertTrue(check["local_integrity"])
            self.assertGreater(check["max_contact_N"], 1.0)
            self.assertLess(check["position_error_m"], 2e-6)
            pre.restore(e)
            raw["loads"][48, 16] += 1.0
            with self.assertRaises(AssertionError):
                audit_frame(e, raw)
            raw["prior"][0] += 0.01
            pre.restore(e)
            with self.assertRaisesRegex(ValueError, "body coordinates"):
                audit_frame(e, raw)

    def test_actual_contacts(self):
        for stage in ("draw", "transfer", "unfold", "slide", "insert", "before_drop"):
            with self.subTest(stage=stage):
                compare_stage(stage, 2, 4)

    def test_hysteresis(self):
        from stone.gpu.window import _duration, _latch

        rng = np.random.default_rng(2026)
        on, off = rng.random((2, 80, 2, 10)) > 0.65
        start = rng.random((2, 10)) > 0.5
        delay = rng.random((2, 10))
        t, _start = delay.copy(), start.copy()
        times = _duration(on, delay, 0.0005)
        history = _latch(on, off, start)
        for i in range(80):
            t = np.where(on[i], t + 0.0005, 0.0)
            _start = (_start | on[i]) & ~off[i]
            np.testing.assert_array_equal(times[i], t)
            np.testing.assert_array_equal(history[i], _start)

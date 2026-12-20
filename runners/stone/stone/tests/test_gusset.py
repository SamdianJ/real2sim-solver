"""Gusseted-tray regressions. Run from the parent of stone/."""

import json
import unittest
from hashlib import sha256

import gymnasium as gym
import mujoco as mj
import numpy as np
from gymnasium.utils.env_checker import check_env

from stone.config import ROOT, Task
from stone.env import PackingEnv
from stone.gusset import ideal
from stone.invariants import check_model, fingerprint
from stone.opening_rl import OpeningEnv
from stone.paper_check import OUT
from stone.paper_gym import episode
from stone.paper_mechanics import Edges
from stone.paper_stages import StageEnv
from stone.train_opening import CHANNELS, choose, read_rows, report

ZERO = np.zeros(14, np.float32)


class ModelTests(unittest.TestCase):
    def test_profile(self):
        files = ROOT / "scenes" / "gusset"
        checks = json.loads((files / "models.json").read_text())
        for start in ("folded", "full", "open"):
            p = files / f"{start}.xml"
            m = mj.MjModel.from_xml_path(str(p))
            t = Task.gusset(start=start)
            self.assertEqual(fingerprint(t), checks[start]["fingerprint"])
            self.assertEqual(
                sha256(p.read_bytes()).hexdigest(), checks[start]["sha256"]
            )
            self.assertEqual(check_model(m, t), checks[start]["check"])
            self.assertEqual(m.neq, 6 + 2 * t.rail_cells)
            self.assertEqual(m.nu, 14)
            self.assertEqual(m.nmocap, 0)
            self.assertFalse(m.jnt_limited[m.joint("west").id])
            self.assertLess(m.jnt_stiffness[m.joint("west").id], 0)

    def test_no_free_lunch(self):
        with PackingEnv(Task.gusset(start="folded")) as e:
            e.reset(seed=0)
            a = e.angles.copy()
            for _ in range(6):
                _, _, ended, trunc, info = e.step(ZERO)
                self.assertFalse(
                    ended or trunc or info["is_success"] or info["setup_witnessed"]
                )
            self.assertFalse(info["open"])
            self.assertLess(np.max(abs(e.angles - a)), 0.03)
            self.assertLess(np.max(abs(Edges(e.model, e.task).bow(e.data))), 2.0)
            e.data.xfrc_applied[e.model.body("tray").id, 2] = 0.01
            _, rw, term, trunc, info = e.step(ZERO)
            self.assertTrue(term and not trunc)
            self.assertTrue(e.audit.applied_force)
            self.assertFalse(info["integrity"])
            self.assertLess(rw, 0.0)
            with self.assertRaises(RuntimeError):
                e.step(ZERO)

    def test_anti_attachment(self):
        with PackingEnv(Task.gusset(start="folded")) as e:
            m = e.model

            def forbidden(field, index, value):
                arr = getattr(m, field)
                old = arr[index].copy()
                arr[index] = value
                try:
                    with self.assertRaises(ValueError):
                        check_model(m, e.task)
                finally:
                    arr[index] = old

            forbidden("body_gravcomp", m.body("box0").id, 1.0)
            forbidden("actuator_trnid", (0, 0), m.joint("west").id)
            forbidden("eq_active0", 6, False)
            forbidden("geom_conaffinity", m.geom("north_rib3").id, 0)
            forbidden("geom_contype", m.geom("west_south_tab").id, 0)
            forbidden("site_bodyid", m.site("west_south_leaf").id, m.body("left").id)
            check_model(m, e.task)

    def test_folded_geometry(self):
        with PackingEnv(Task.gusset(start="folded")) as env:
            m, d = env.model, env.data
            mj.mj_forward(m, d)
            a, diagonal = ideal(env.task.short_fold)
            self.assertGreater(a, env.task.short_fold)
            self.assertAlmostEqual(d.joint("south").qpos[0], a, places=8)
            self.assertAlmostEqual(
                d.joint("east_north_diag").qpos[0], diagonal, places=8
            )
            self.assertLess(np.max(d.ten_length[env.audit.seam_ids]), 1e-7)
            self.assertLess(np.max(d.ten_length[env.audit.join_ids]), 1e-7)
            self.assertGreater(np.max(d.qpos[env.audit.diag_ids]), 2.0)


class TrainingTests(unittest.TestCase):
    def test_gym_and_actions(self):
        with PackingEnv(Task.gusset(start="folded")) as env:
            check_env(env, skip_render_check=True)
            with self.assertRaises(ValueError):
                env.step(np.zeros(12, np.float32))
            with self.assertRaises(ValueError):
                env.step(ZERO + np.nan)
        with gym.make("StonePackingGusset-v0", images=True, size=64) as e:
            obs, _info = e.reset(seed=0)
            self.assertEqual(set(obs), {"proprio", "left", "right", "head"})
            self.assertEqual(obs["proprio"].shape, (54,))
            self.assertTrue(e.observation_space.contains(obs))
            for view in ("left", "right", "head"):
                self.assertGreater(float(obs[view].std()), 2.0)
            nxt, _, _, _, _ = e.step(ZERO)
            self.assertTrue(e.observation_space.contains(nxt))

    def test_opening_gym(self):
        with OpeningEnv() as env:
            check_env(env, skip_render_check=True)
            x, _ = env.reset(seed=7200)
            self.assertEqual(x.shape, (len(CHANNELS),))
            self.assertEqual(env.action_space.n, 4)
            with self.assertRaises(ValueError):
                env.step(4)
            ck = json.loads((OUT / "opening" / "policy.json").read_text())
            for _ in range(2):
                x, rew, term, trunc, info = env.step(choose(x, ck))
                if term:
                    break
            self.assertTrue(term and not trunc)
            self.assertIn(info["outcome"], ("invalid", "unopened", "open"))
            self.assertEqual(rew > 0, info["is_success"])
            with self.assertRaises(RuntimeError):
                env.step(0)

    def test_stage_contract(self):
        allowed = ("pick6", "recover_tip", "recover_bridge")
        with gym.make("StonePackingGussetStage-v0", stages=allowed, budget=1) as e:
            for name in allowed:
                x, i = e.reset(seed=7, options={"stage": name})
                self.assertEqual(i["stage"], name)
                self.assertEqual(set(x), {"proprio"})
                _, _, te, tr, info = e.step(ZERO)
                self.assertTrue(not te and tr and info["stage_budget"])
                with self.assertRaises(RuntimeError):
                    e.step(ZERO)
            with self.assertRaises(ValueError):
                e.reset(options={"stage": "draw"})
            with self.assertRaises(ValueError):
                e.reset(options={"qpos": np.zeros(2)})
            a = e.reset(seed=5)
            b = e.reset(seed=5)
            np.testing.assert_array_equal(a[0]["proprio"], b[0]["proprio"])
            self.assertEqual(a[1], b[1])

    def test_trajectory_masks_and_sensor_identity(self):
        p = OUT / "dataset"
        manifest = json.loads((p / "manifest.json").read_text())
        with np.load(p / "transitions.npz") as t, np.load(p / "actions.npz") as actions:
            self.assertTrue(t["valid"].all())
            self.assertEqual(int(t["episode_end"].sum()), 4)
            self.assertEqual(int(t["demonstration_cut"].sum()), 2)
            self.assertEqual(int(t["terminated"].sum()), 2)
            self.assertFalse(t["truncated"].any())
            for v in manifest["episodes"]:
                i, j, name = v["begin"], v["end_exclusive"], v["name"]
                np.testing.assert_array_equal(t["action"][i:j], actions[name])
                np.testing.assert_array_equal(
                    t["obs"][i + 1 : j], t["next_obs"][i : j - 1]
                )
                self.assertEqual(
                    bool(t["demonstration_cut"][j - 1]), name in ("tip", "bridge")
                )
                self.assertTrue((t["episode_id"][i:j] == v["episode_id"]).all())
        # The archived masks above describe 3.17. Compare the simulator
        # against transitions re-integrated on the active engine version.
        _, _, u, live = episode("success")
        with StageEnv(stages="insert") as env:
            x, meta = env.reset(seed=0)
            i = meta["prefix_steps"]
            np.testing.assert_array_equal(x["proprio"], live["obs"][i])
            x, r, te, tr, _ = env.step(u[i])
            self.assertFalse(te or tr)
            np.testing.assert_array_equal(x["proprio"], live["next_obs"][i])
            self.assertEqual(np.float32(r), live["reward"][i])
        for mode in ("success", "tip", "bridge", "drop", "paced"):
            _, _, u, live = episode(mode)
            self.assertTrue(live["valid"].all())
            self.assertEqual(int(live["episode_end"].sum()), 1)
            self.assertFalse(live["truncated"].any())
            self.assertEqual(
                bool(live["terminated"][-1]), mode not in ("tip", "bridge")
            )
            self.assertEqual(
                bool(live["demonstration_cut"][-1]), mode in ("tip", "bridge")
            )
            np.testing.assert_array_equal(live["obs"][1:], live["next_obs"][:-1])
            np.testing.assert_array_equal(u, live["action"])

    def test_paired_metrics(self):
        folder = OUT / "opening"
        ck = json.loads((folder / "policy.json").read_text())
        data = read_rows(folder / "eval.jsonl")
        self.assertTrue(set(ck["train_seeds"]).isdisjoint(v["seed"] for v in data))
        self.assertEqual(
            report(data, ck), json.loads((folder / "metrics.json").read_text())
        )
        for row in data:
            if row["policy"] == "policy":
                for x, u, *_ in row["trace"]:
                    self.assertEqual(u, choose(x, ck))

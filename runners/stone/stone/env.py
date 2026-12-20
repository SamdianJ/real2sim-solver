"""Gymnasium state environment and mechanically witnessed success gate."""

from math import ceil
from typing import ClassVar

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

from .audit import ContactAudit
from .config import Task
from .invariants import check_model
from .motion import Drive, motor_targets
from .scene import build_xml


class PackingEnv(gym.Env):
    metadata: ClassVar[dict] = {"render_modes": ["rgb_array"], "render_fps": 25}

    def __init__(
        self,
        task=None,
        render_mode=None,
        camera="overview",
        width=800,
        height=600,
        reward_mode="dense",
    ):
        super().__init__()
        self.base = task or Task.reach()
        self.task = self.base
        if render_mode not in (None, "rgb_array"):
            raise ValueError("render_mode must be None or rgb_array")
        self.render_mode = render_mode
        if reward_mode not in ("dense", "sparse"):
            raise ValueError("unknown reward mode")
        self.reward_mode = reward_mode
        self.camera = camera
        self.width = width
        self.height = height
        self._renderer = None
        self.metadata = dict(self.metadata, render_fps=round(1 / self.task.control_dt))
        self.action_space = spaces.Box(
            -1.0, 1.0, (14 if self.task.wrist_roll else 12,), dtype=np.float32
        )
        self._compile()
        self._start()
        self.observation_space = spaces.Box(
            -np.inf, np.inf, self._obs().shape, dtype=np.float32
        )

    def _compile(self):
        self.close()
        self.model = mujoco.MjModel.from_xml_string(build_xml(self.task))
        self.structure = check_model(self.model, self.task)
        self.data = mujoco.MjData(self.model)

    def _start(self):
        self.drive = Drive(self.task)
        self.data.ctrl[:] = motor_targets(self.drive.target, self.task)
        self.audit = ContactAudit(self.model, self.data, self.task)
        self.steps = 0
        self.streak = 0
        self.done = False
        self.success = False
        self.spilled = False
        self.seated = np.zeros(self.task.ncartons, dtype=bool)
        self.outcome = "running"
        self.net_progress = 0.0

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        t = self.base
        # Independent layout and material streams preserve paired layout trials.
        layout = self.np_random
        if t.hand == "2f85" and (t.jitter_xy or t.jitter_yaw):
            layout = np.random.default_rng(self.np_random.integers(0, 2**63))
        if t.material_variation:
            eps = t.material_variation
            keys = (
                "mass",
                "carton_mu",
                "table_mu",
                "tray_mu",
                "pad_mu",
                "crease_k",
                "corner_k",
                "base_mass",
            )
            if t.hand == "2f85":
                keys += ("face_k", "face_c", "drive_torque")
                if t.lower:
                    keys += ("lower_k", "lower_c")
            if t.overfold_k:
                # Draw last, preserving the other material samples and layout.
                keys += ("overfold_k",)
            keys += t.pair_keys
            if t.gussets:
                keys += (
                    "seam_k",
                    "seam_c",
                    "crease_drag",
                    "crease_loss",
                    "diagonal_drag",
                    "rail_root",
                    "rail_bend",
                    "rail_shear",
                    "rail_ratio",
                )
            self.task = t.variant(
                **{
                    k: getattr(t, k) * self.np_random.uniform(1 - eps, 1 + eps)
                    for k in keys
                }
            )
            self._compile()
        mujoco.mj_resetData(self.model, self.data)
        self._start()
        d = self.data
        if t.jitter_xy or t.jitter_yaw:
            # Translate each stock row together to preserve its measured packing pitch.
            offset = layout.uniform(-1.0, 1.0, size=(t.rows + 1, 2)) * t.jitter_xy
            if t.row_gap < 2 * t.jitter_xy:
                offset[1:, 1] = offset[1, 1]
            d.joint("tray").qpos[:2] += offset[0]
            yaw = t.tray_start[2] + layout.uniform(-1.0, 1.0) * t.jitter_yaw
            d.joint("tray").qpos[3:] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            for i in range(t.ncartons):
                d.joint(f"box{i}").qpos[:2] += offset[1 + i // 5]
        # Snapshot before settling. Paired timestep trials use it to verify
        # that all hands, payloads and passive joints began identically.
        self.initial_qpos = d.qpos.copy()
        mujoco.mj_step(self.model, d, nstep=round(t.pre_roll_s / t.dt))
        mujoco.mj_forward(self.model, d)
        if t.pile_layers:
            self.audit.initial_deck_z = float(d.body("tray").xpos[2])
        self.time0 = d.time
        self.audit.time_origin = d.time
        self._score(initial=True)
        self.potential = self._potential()
        self.valid_last_step = True
        self.net_progress = 0.0
        return self._obs(), self._info()

    def _score(self, initial=False):
        a, d, t = self.audit, self.data, self.task
        b = a.tray_body
        pos = d.xpos[b]
        R = d.xmat[b].reshape(3, 3)
        p = (d.xpos[a.box_ids] - pos) @ R
        A = R.T @ d.xmat[a.box_ids].reshape(-1, 3, 3)
        ext = np.abs(A) @ (0.5 * np.array([t.width, t.depth, t.height]))
        self.local = p
        # A[:,0,0] includes pitch. Compute yaw in the tray plane for the
        # visible, moderately fanned final display. Preserve the stricter
        # combined axis constraint on the original 4 degree benchmark.
        cosine = np.abs(A[:, 0, 0])
        if t.tilt_tolerance_deg > 4:
            cosine = cosine / np.maximum(1.0e-8, np.hypot(A[:, 0, 0], A[:, 1, 0]))
        self.aligned = (A[:, 2, 2] > np.cos(np.deg2rad(t.tilt_tolerance_deg))) & (
            cosine > np.cos(np.deg2rad(6))
        )
        self.margins = (
            (np.array([t.tray_x, t.tray_y]) - t.board) / 2
            - np.abs(p[:, :2])
            - ext[:, :2]
        )
        self.clearance = p[:, 2] - ext[:, 2] - t.floor / 2
        if t.lower:
            from .footprint import margins

            self.margins, self.clearance = margins(
                t, p, A, d.qpos[a.lower_q], d.qpos[a.wq]
            )
        self.inside = (self.margins.min(axis=1) >= -0.0001) & (
            abs(self.clearance) < 0.0015
        )
        self.supported = a.min_support > (0.45 * t.mass * 9.81)
        if initial:
            self.supported.fill(False)
        vel = d.cvel[a.box_ids]
        self.calm = (np.linalg.norm(vel[:, :3], axis=1) < 0.09) & (
            np.linalg.norm(vel[:, 3:], axis=1) < 0.018
        )
        self.seated = self.aligned & self.inside & self.supported & self.calm
        self.packed = self.seated & a.carried
        if t.hand == "2f85":
            self.packed &= a.delivered
        self.npacked = int(self.packed.sum())
        self.angles = d.qpos[a.wq]
        self.open = bool(np.max(abs(self.angles - np.pi / 2)) < np.deg2rad(8))
        self.flat = bool(
            R[2, 2] > 0.999
            and abs(pos[2] - t.floor / 2) < 0.001
            and np.linalg.norm(pos[:2]) < 0.12
            and abs(R[0, 0]) > np.cos(0.26)
            and not a.interval_no_support
            and np.linalg.norm(d.cvel[b, :3]) < 0.07
            and np.linalg.norm(d.cvel[b, 3:]) < 0.012
        )
        self.hands_off = bool(
            not a.interval_touch
            and np.max(np.abs(d.qvel[: self.model.joint("tray").dofadr[0]])) < 0.055
            and all(
                d.body(s).xpos[2] > t.height + 0.058
                or np.linalg.norm(d.body(s).xpos[:2] - pos[:2]) > 0.32
                for s in ("left", "right")
            )
        )
        if t.gussets and not initial:
            # The empty tray must stand on its own before cartons can prop it up.
            free = (
                a.open_together
                and self.open
                and self.flat
                and not a.interval_touch
                and not a.interval_paper_load
            )
            a.free_open_s = a.free_open_s + t.control_dt if free else 0.0
            a.longest_free_open_s = max(a.longest_free_open_s, a.free_open_s)
        self.spilled = bool(
            self.spilled
            or pos[2] < -0.08
            or np.any(d.xpos[a.box_ids, 2] < -0.05)
            or a.peak_ground > 0.0
        )
        if not initial:
            a.bad |= bool(
                not np.isfinite(d.qpos).all()
                or d.time < self.time0 + self.steps * t.control_dt - 1e-6
            )
        box_z = d.xmat[a.box_ids, 8]
        self.tilt = np.arccos(np.clip(box_z, -1, 1))
        a.peak_box_tilt = max(a.peak_box_tilt, self.tilt.max())
        # The remaining stock must still be standing and resting on the workbench.
        stock = (
            (box_z > 0.99)
            & (abs(d.xpos[a.box_ids, 2] - t.height / 2) < 0.002)
            & self.calm
        )
        clean = bool(np.all(stock | self.packed))
        centres = np.sort(self.local[self.packed, 0])
        self.compact = bool(
            len(centres) > 0
            and centres[0] - (t.width - t.tray_x + t.board) / 2 <= 0.018
            and np.all(np.diff(centres) <= t.width + 0.017)
        )
        good = bool(
            self.npacked >= t.count
            and self.open
            and self.flat
            and self.hands_off
            and self.compact
            and clean
            and a.setup
            and a.integrity
            and not self.spilled
        )
        self.streak = self.streak + 1 if good else 0
        self.success = self.streak >= ceil(t.dwell / t.control_dt)

    def _potential(self):
        t = self.task
        a = self.audit
        d = self.data
        progress = np.clip(
            (self.angles - t.fold_angle) / (t.open_angle - t.fold_angle), 0, 1
        )
        setup = (
            0.7 * float(a.tray_moved)
            + 0.65 * float(a.open_together)
            + 0.45 * progress.mean()
            + 0.4 * np.exp(-10 * np.linalg.norm(d.body("tray").xpos[:2]))
        )
        if t.draw_required and t.start == "full":
            setup += 0.4 * float(a.drawn) + 0.25 * np.clip(a.draw_m / 0.08, 0.0, 1.0)
        # Potential differences pay for progress only, never for waiting over a target.
        k = np.minimum(self.npacked, t.slots - 1)
        target = np.array(
            [(k - (t.slots - 1) / 2) * t.slot, 0.0, t.height / 2 + t.floor / 2]
        )
        proximity = np.exp(-6 * np.linalg.norm(self.local - target, axis=1))
        proximity[self.packed] = 0.0
        grasp = 0.25 * a.lifted.sum() + 0.4 * a.carried.sum()
        return float(
            setup
            + grasp
            + 1.8 * self.npacked
            + 0.45 * proximity.max(initial=0)
            + 0.35 * self.streak * t.control_dt / t.dwell
        )

    def _obs(self):
        d = self.data
        a = self.audit
        return np.concatenate(
            [
                d.qpos,
                d.qvel,
                self.drive.target.ravel(),
                a.force[1:] / 20.0,
                a.carried,
                a.lifted,
                a.hold_time,
                a.active.ravel(),
                a.hold_start.ravel(),
                self.seated,
                *((a.delivered, d.sensordata) if self.task.hand == "2f85" else ()),
                *(
                    (
                        a.in_transit.ravel(),
                        a.deck_time.ravel(),
                        a.by_hand.ravel(),
                        [a.tray_continuous_s, a.tray_lift_s, self.net_progress],
                        a.tray_from if a.tray_from is not None else np.zeros(2),
                    )
                    if self.task.hand == "2f85"
                    else ()
                ),
                *(
                    [[a.drawn, a.draw_m, a.draw_time, a.draw_work]]
                    if self.task.draw_required
                    else []
                ),
                *(
                    [[a.pair_load_s, a.free_open_s, a.longest_free_open_s]]
                    if self.task.gussets
                    else []
                ),
                [
                    a.tray_moved,
                    a.open_together,
                    a.integrity,
                    self.streak * self.task.control_dt,
                    self.task.count,
                    self.steps * self.task.control_dt / self.task.horizon_s,
                ],
            ]
        ).astype(np.float32)

    def _info(self):
        return {
            "is_success": bool(self.success),
            "packed": self.npacked,
            "stable_s": float(self.streak * self.task.control_dt),
            "setup_witnessed": self.audit.setup,
            "tray_drawn": bool(self.audit.drawn),
            "integrity": self.audit.integrity,
            "open": self.open,
            "on_table": self.flat,
            "hands_off": self.hands_off,
            "outcome": self.outcome,
            "spilled": self.spilled,
            "max_depth_mm": float(self.audit.depth * 1000),
            **(
                {
                    "opposed_load_s": float(self.audit.pair_load_s),
                    "free_open_s": float(self.audit.longest_free_open_s),
                }
                if self.task.gussets
                else {}
            ),
        }

    def step(self, action):
        if self.done:
            raise RuntimeError("episode finished, call reset()")
        if np.shape(action) != self.action_space.shape:
            raise ValueError(f"expected actions of shape {self.action_space.shape}")
        self.audit.start_interval()
        self.drive.apply(self.model, self.data, action, self.audit)
        self.steps += 1
        self.audit.finish_interval()
        self._score()
        potential = self._potential()
        reward = (
            potential
            - self.potential
            - 0.00005 * float(np.minimum(1.0, np.abs(action)).sum())
        )
        if self.task.hand == "2f85" and not self.audit.integrity:
            # Invalid physics cannot earn positive return. Continue simulating
            # post-impact motion so an evaluation can label the event.
            reward = (
                (-max(self.net_progress, 0.0) - 3.0) if self.valid_last_step else 0.0
            )
        self.valid_last_step = self.audit.integrity
        self.net_progress += reward
        self.potential = potential
        # Keep ordinary handling failures observable for recovery. Never accept an
        # episode with an invalid physics witness, even after subsequent recovery.
        numerical = bool(self.audit.bad or self.data.warning.number.any())
        terminated = bool(
            self.success
            or numerical
            or (self.task.gussets and (self.spilled or not self.audit.integrity))
            or self.audit.peak_ground > 0.0
            or self.data.xpos[self.audit.tray_body, 2] < -0.35
        )
        truncated = bool(
            not terminated
            and self.steps >= ceil(self.task.horizon_s / self.task.control_dt)
        )
        if self.success:
            reward += 12
            self.outcome = "success"
        elif terminated:
            reward -= 5
            self.outcome = (
                "numerical"
                if numerical
                else "invalid_contact"
                if self.task.gussets and not self.audit.integrity
                else "off_table"
            )
        elif truncated:
            self.outcome = "timeout" if self.audit.integrity else "invalid_contact"
        if self.reward_mode == "sparse":
            reward = float(self.success)
        self.done = terminated or truncated
        return self._obs(), float(reward), terminated, truncated, self._info()

    def render(self):
        if self.render_mode != "rgb_array":
            return None
        if self._renderer is None:
            self._renderer = mujoco.Renderer(
                self.model, height=self.height, width=self.width
            )
        self._renderer.update_scene(self.data, camera=self.camera)
        return self._renderer.render()

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None

"""Independent GPU impulse closure on every free tree of C10.

Use double-precision CPU kinematics of GPU boundary states only. Never
integrate, solve constraints or re-create the GPU contacts on the CPU.
"""

import mujoco as mj
import numpy as np


class Momentum:
    def __init__(self, batch):
        e = batch.worlds[0]
        self.task = t = e.task
        self.model = m = e.model
        self.data = mj.MjData(m)
        self.ids = np.r_[e.audit.tray_body, e.audit.box_ids, e.audit.reserve_ids]
        self.names = [m.body(i).name for i in self.ids]
        tree = np.full(m.nbody, -1)
        tree[self.ids] = np.arange(len(self.ids))
        self.owner = tree[m.body_rootid[m.geom_bodyid]]
        self.mass = m.body_subtreemass[self.ids, None]
        if (
            len(self.ids) != 21
            or t.substeps != 80
            or m.opt.cone != mj.mjtCone.mjCONE_ELLIPTIC
            or not np.all(m.pair_friction[:, 0] == m.pair_friction[:, 1])
        ):
            raise ValueError(
                "expected Stone isotropic elliptic contacts and 21 free trees"
            )
        # Effective sliding friction from the compiled model. An explicit
        # pair takes precedence, then priority, then the larger coefficient.
        priority, mu = m.geom_priority, m.geom_friction[:, 0]
        self.mu = np.where(
            priority[:, None] > priority,
            mu[:, None],
            np.where(priority[:, None] < priority, mu, np.maximum(mu[:, None], mu)),
        )
        for i, j, x in zip(
            m.pair_geom1, m.pair_geom2, m.pair_friction[:, 0], strict=True
        ):
            self.mu[i, j] = self.mu[j, i] = x
        d = batch.engine.d
        self.last = self.momentum(d.qpos.numpy()[0], d.qvel.numpy()[0])
        self.impulse = []
        self.dp = []
        self.count = 0
        self.cone = self.gap = self.tension = 0.0
        self.fk_errors = []
        self.grip = []
        self.first_loss = None
        self.delivery = None
        self.zero_frames = 0
        self.zero_loaded = 0
        self.zero_peak = 0.0
        self.zero_example = None
        self.normal_error = 0.0

    def handoff(self, env, ticks, geoms, rows):
        """Resolve a missed first-box handoff down to a 0.5 ms contact row.

        ContactAudit is the sole scorer. This independent readout preserves
        both pad loads, normalized resultant opposition and the deck reaction
        before either the first interruption or the first controlled handoff.
        """
        a = env.audit
        if self.first_loss is not None or self.delivery is not None or not a.carried[0]:
            return
        n = env.task.substeps
        t = ((env.steps - 1) * n + np.arange(1, n + 1)) * env.task.dt
        codes = a.a[geoms[:, 0], geoms[:, 1]]
        force, directions = [], []
        for label in (15 + 3 * a.n, 15 + 4 * a.n, 15):
            take = codes == label
            selected = ticks[take]
            fn = rows[take, 4]
            force.append(np.bincount(selected, weights=fn, minlength=n))
            if label != 15:
                sign = np.where(a.pad_geoms[geoms[take, 0]], 1, -1)
                normals = np.zeros((n, 3))
                np.add.at(normals, selected, (sign * fn)[:, None] * rows[take, 7:10])
                directions.append(normals)
        dot = np.sum(directions[0] * directions[1], axis=1)
        den = force[0] * force[1]
        opposition = np.divide(-dot, den, out=np.zeros_like(dot), where=den > 0)
        self.grip.append(np.column_stack([t, *force, opposition]))
        if a.first_loss[0] >= 0:
            self.first_loss = float(a.first_loss[0] - env.time0)
        if a.delivery_times[0] >= 0:
            self.delivery = float(a.delivery_times[0] - env.time0)

    def grip_result(self, trace):
        result = {
            "columns": [
                "task_s",
                "right_minus_N",
                "right_plus_N",
                "deck_N",
                "opposition",
            ],
            "samples": len(trace),
            "first_loss_s": self.first_loss,
            "delivery_s": self.delivery,
        }
        if self.first_loss is not None:
            index = int(np.argmin(abs(trace[:, 0] - self.first_loss)))
            at, left, right, deck, opposition = trace[index]
            if abs(at - self.first_loss) > 1e-6:
                raise ValueError("first loss outside handoff recording")
            result["at_loss"] = {
                "min_pad_N": float(min(left, right)),
                "deck_N": float(deck),
                "opposition": float(opposition),
            }
        return result

    def momentum(self, q, v):
        m, d = self.model, self.data
        d.qpos[:] = q
        d.qvel[:] = v
        mj.mj_kinematics(m, d)
        mj.mj_comPos(m, d)
        mj.mj_comVel(m, d)
        mj.mj_subtreeVel(m, d)
        return self.mass * d.subtree_linvel[self.ids]

    def record(self, batch):
        d = batch.worlds[0].data
        stats, _, contacts = batch.last_samples
        n = stats[0, :-1, 4]
        c = contacts[0, :-1]
        live = (np.arange(c.shape[1]) < n[:, None]) & (c[:, :, 3] >= 0.0)
        rows = c[live].astype(np.float64)
        geoms = rows[:, :2].astype(int)
        normals = rows[:, 7:10]
        n2 = np.einsum("ij,ij->i", normals, normals)
        missing = n2 == 0
        self.zero_frames += int(missing.sum())
        loads = rows[missing, 4]
        self.zero_loaded += int(np.count_nonzero(loads > 0))
        if loads.size and (self.zero_example is None or loads.max() > self.zero_peak):
            i = np.flatnonzero(missing)[int(loads.argmax())]
            tick = int(np.nonzero(live)[0][i])
            self.zero_example = {
                "task_s": ((batch.worlds[0].steps - 1) * self.task.substeps + tick + 1)
                * self.task.dt,
                "pair": [self.model.geom(int(g)).name for g in geoms[i]],
                "depth_m": -float(rows[i, 2]),
                "normal_force_N": float(rows[i, 4]),
            }
        self.zero_peak = max(self.zero_peak, float(loads.max(initial=0.0)))
        self.normal_error = max(
            self.normal_error, float(abs(n2[~missing] - 1.0).max(initial=0.0))
        )
        if (
            batch.worlds[0].audit.carried[0]
            and self.first_loss is None
            and self.delivery is None
        ):
            self.handoff(batch.worlds[0], np.nonzero(live)[0], geoms, rows)
        u, v = self.owner[geoms].T
        owners = u != v
        u, v = u[owners], v[owners]
        i, j = geoms[owners].T
        rows = rows[owners]
        normal = rows[:, 4]
        self.count += len(rows)
        self.gap = max(self.gap, rows[normal > 0.1, 2].max(initial=0.0))
        self.tension = max(self.tension, -normal.min(initial=0.0))
        self.cone = max(
            self.cone,
            (np.hypot(rows[:, 5], rows[:, 6]) - normal * self.mu[i, j]).max(
                initial=0.0
            ),
        )
        force = np.einsum("ni,nij->nj", rows[:, 4:7], rows[:, 7:].reshape(-1, 3, 3))
        # Offset by 1 so the fixture/hand owner (-1) goes in an extra bin.
        total = np.stack(
            [
                np.bincount(v + 1, weights=f, minlength=len(self.ids) + 1)[1:]
                - np.bincount(u + 1, weights=f, minlength=len(self.ids) + 1)[1:]
                for f in force.T
            ],
            axis=1,
        )
        p = self.momentum(d.qpos, d.qvel)
        # Newton stores world transforms as xyz+xyzw. The reference
        # kinematics in MuJoCo use wxyz and object COM velocities.
        state = batch.engine.bridge.state
        x = state.body_q.numpy()
        vel = state.body_qd.numpy()
        check = self.data
        quat = check.xquat[1:][:, [1, 2, 3, 0]]
        delta = np.minimum(
            np.linalg.norm(x[:, 3:] - quat, axis=-1),
            np.linalg.norm(x[:, 3:] + quat, axis=-1),
        )
        omega = check.cvel[1:, :3]
        offset = check.xipos[1:] - check.subtree_com[self.model.body_rootid[1:]]
        v = check.cvel[1:, 3:] + np.cross(omega, offset)
        self.fk_errors.append(
            [
                np.max(np.abs(x[:, :3] - check.xpos[1:])),
                np.max(delta),
                np.max(abs(vel[:, :3] - v)),
                np.max(abs(vel[:, 3:] - omega)),
            ]
        )
        self.dp.append(p - self.last)
        self.impulse.append(total * self.task.dt)
        self.last = p

    def finish(self, folder):
        dt = self.task.control_dt
        err = (
            np.array(self.dp) - np.array(self.impulse)
        ) / dt - self.mass * self.model.opt.gravity
        loc = np.unravel_index(abs(err).argmax(), err.shape)
        grip = np.concatenate(self.grip) if self.grip else np.empty((0, 5))
        np.savez_compressed(
            folder / "momentum.npz",
            names=self.names,
            dp=self.dp,
            contact_Ns=self.impulse,
            mass=self.mass,
            gravity=self.model.opt.gravity,
            residual_N=err,
            fk_errors=self.fk_errors,
            handoff=grip,
        )
        return {
            "intervals": len(self.dp),
            "first_box": self.grip_result(grip),
            "zero_normal_rows": self.zero_frames,
            "loaded_zero_normal_rows": self.zero_loaded,
            "max_load_with_zero_normal_N": self.zero_peak,
            "max_zero_normal_example": self.zero_example,
            "nonzero_normal_max_squared_norm_error": self.normal_error,
            "objects": self.names,
            "active_external_pairs": self.count,
            "rms_component_N": float(np.sqrt(np.mean(err**2))),
            "peak_component_N": float(abs(err[loc])),
            "peak_object": self.names[loc[1]],
            "axis": "xyz"[loc[2]],
            "peak_interval_end_s": float((loc[0] + 1) * dt),
            "per_object_max_N": abs(err).max(axis=(0, 2)).tolist(),
            "maximum_friction_cone_excess_N": self.cone,
            "maximum_normal_tension_N": self.tension,
            "maximum_loaded_gap_m": self.gap,
            "newton_max_component": dict(
                zip(
                    ("xyz_m", "quat_l2", "com_velocity_m_s", "angular_velocity_rad_s"),
                    np.max(self.fk_errors, axis=0).tolist(),
                    strict=True,
                )
            ),
            "finite": bool(
                np.isfinite(err).all() and np.isfinite(self.fk_errors).all()
            ),
        }

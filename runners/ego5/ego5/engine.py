"""Bounded actuator commands and substep diagnostics. No scripted object drives."""

import mujoco as mj
import numpy as np

from .model import Scene
from .tasks import BONDS, FPS, RATE, RUPTURE, TASKS

SIGNALS = (
    "t",
    "R0",
    "R1",
    "L0",
    "L1",
    "up_tool",
    "up_mat",
    "up_other",
    "mat_normal",
    "other_normal",
    "pot_grip",
    "max_penetration",
    "peak_nontarget",
    "ncon",
    "touchR0",
    "touchR1",
    "q",
    "dq",
    "x",
    "y",
    "z",
    "floor",
    "comp0",
    "comp1",
    "broken",
    "peak_actuator",
    "reactions",
    "pot_x",
    "pot_y",
    "pot_z",
    "pot_tilt",
    "constraint_violation",
    "tip0",
    "tip1",
)
S = {n: i for i, n in enumerate(SIGNALS)}
DRIVE = np.array([0, 1, 2, 3, 3])
STRESS = {"C18": "lid", "C19": "paper", "C20": "wrap", "C21": "lever", "C22": "cap"}


def expand(u):
    return np.asarray(u).reshape(-1, 4)[:, DRIVE].ravel()


class Fault(RuntimeError):
    pass


class Engine:
    """One independent MJCF world per environment, including its tape damage state."""

    def __init__(self, key, rate=RATE, pretty=False, cut=False, model=None):
        if rate <= 0 or rate % FPS:
            raise ValueError("Integration rate must be a positive multiple of 30 Hz")
        self.key = key
        self.task = TASKS[key]
        self.m = m = Scene(key, rate, pretty).build() if model is None else model
        self.d = mj.MjData(m)
        self.rate = rate
        self.sub = rate // FPS
        self.dt = m.opt.timestep
        self.nact = 8 if key == "C18" else 4
        self.idx = m.nu
        self.target = []
        self.tool = []
        self.digit = {}
        self.names = [m.geom(i).name for i in range(m.ngeom)]
        self.mat = m.geom("mat").id
        self.groups = []
        self.body = m.body("work").id if key != "C19" else m.body("tape10").id
        self.pot = m.body("pot").id if key == "C18" else -1
        for g, name in enumerate(self.names):
            b = m.body(m.geom_bodyid[g]).name
            if b == "work" or b.startswith(("shell", "tape")):
                self.target.append(g)
            if b in ["R0", "R1", "L0", "L1", "Rwrist", "Lwrist"]:
                self.tool.append(g)
                if b[-1].isdigit():
                    self.digit[g] = S[b]
            self.groups.append(b)
        self.target = set(self.target)
        self.tool = set(self.tool)
        self.cut = cut
        if cut:
            # Use a private target bit and remove BOTH directions of target-tool collision.
            for g in self.target:
                m.geom_contype[g] = 16
                m.geom_conaffinity[g] &= ~2
            for g in range(m.ngeom):
                if (
                    g not in self.tool
                    and g not in self.target
                    and m.geom_conaffinity[g] & 1
                ):
                    m.geom_conaffinity[g] |= 16
            for b in range(m.nbody):
                ind = np.where(m.geom_bodyid == b)[0]
                m.body_contype[b] = np.bitwise_or.reduce(m.geom_contype[ind], initial=0)
                m.body_conaffinity[b] = np.bitwise_or.reduce(
                    m.geom_conaffinity[ind], initial=0
                )
        self.original = {
            name: getattr(m, name).copy()
            for name in (
                "geom_friction",
                "tendon_stiffness",
                "jnt_stiffness",
                "dof_damping",
                "dof_frictionloss",
                "body_mass",
                "body_inertia",
                "geom_pos",
                "body_pos",
                "qpos0",
            )
        }
        self.fi = np.zeros(6)
        self.fns = np.zeros(m.ngeom)
        self.prev = None
        self.pairs = {}
        self.fault = None
        self.dump_pairs = False
        self._counter = 0

    def reset(self, u, offset=None, variation=None, log_pairs=False):
        m, d, key = self.m, self.d, self.key
        self.fault = None
        self.damage = np.zeros(BONDS, dtype=bool)
        self.breaks = []
        self.pairs = {}
        self.dump_pairs = log_pairs
        self._counter = 0
        self.left_peak = 0.0
        if key == "C19" or self.prev is not None or variation:
            for name, v in self.original.items():
                getattr(m, name)[:] = v
        if self.prev and not variation:
            mj.mj_setConst(m, d)
        self.prev = variation
        if variation:
            self.change(variation)
        mj.mj_resetData(m, d)
        d.qpos[: m.nu] = expand(u)
        d.ctrl[:] = d.qpos[: m.nu]
        if offset is not None:
            self.place(np.array(offset, dtype=float))
        mj.mj_forward(m, d)
        self.last_control = np.array(u, dtype=float)
        self.initial = d.qpos.copy()
        return self.sample(0)

    def change(self, variation):
        m = self.m
        for kind, factor in variation.items():
            if not (0.01 <= factor <= 100):
                raise ValueError(kind)
            if kind == "friction":
                for g in self.tool:
                    m.geom_friction[g, 0] *= factor
            elif kind == "mass":
                for b in {m.geom_bodyid[g] for g in self.target}:
                    m.body_mass[b] *= factor
                    m.body_inertia[b] *= factor
            elif kind == "cohesion" and self.key == "C19":
                m.tendon_stiffness[:] *= factor
            elif kind == "spring" and self.key in ("C20", "C21"):
                m.jnt_stiffness[self.idx :] *= factor
            elif kind == "hinge" and self.key == "C22":
                m.dof_frictionloss[-1] *= factor
            elif kind == "damping":
                m.dof_damping[self.idx :] *= factor
            else:
                raise ValueError(kind)
        mj.mj_setConst(m, self.d)

    def place(self, offset):
        m, d = self.m, self.d
        if offset.shape != (3,) or not np.isfinite(offset).all():
            raise ValueError("Expected a finite object offset of shape (3,)")
        if self.key in ["C18", "C20"]:
            d.qpos[m.jnt_qposadr[m.joint("object").id] :][:3] += offset
            if self.key == "C18":
                d.qpos[m.jnt_qposadr[m.joint("vessel").id] :][:3] += offset
        else:
            if not np.allclose(offset, 0):
                raise ValueError(
                    "Fixed fixtures use relative robot initialization offsets"
                )

    def sample(self, time):
        m, d = self.m, self.d
        out = np.zeros(len(SIGNALS))
        out[0] = time
        out[S["ncon"]] = d.ncon
        out[14:16] = d.sensordata[:2]
        out[25] = np.max(np.abs(d.actuator_force))
        out[31] = max(
            0.0,
            np.max(m.jnt_range[: m.nu, 0] - d.qpos[: m.nu]),
            np.max(d.qpos[: m.nu] - m.jnt_range[: m.nu, 1]),
        )
        if self.key == "C19":
            out[18:21] = d.site("edge").xpos
            out[16] = np.sum(d.qpos[self.idx :])
            out[17] = np.sum(d.qvel[self.idx :])
            out[24] = np.sum(self.damage)
            out[26] = np.max(d.ten_length[~self.damage] - 0.004, initial=0.0)
        else:
            out[18:21] = d.xpos[self.body]
            if self.key in ("C18", "C20"):
                out[16] = d.xmat[self.body, 8]
                qv = m.jnt_dofadr[m.joint("object").id]
                out[17] = np.linalg.norm(d.qvel[qv : qv + 3])
                r = np.abs(d.xmat[self.body, 6:9])
                if self.key == "C18":
                    out[21] = out[20] - 0.009 * r[2] - 0.031 * np.hypot(r[0], r[1])
                    out[27:30] = d.xpos[self.pot]
                    out[30] = np.arccos(np.clip(d.xmat[self.pot, 8], -1.0, 1.0))
                else:
                    out[21] = out[20] - r @ [0.049, 0.027, 0.032]
                    out[22:24] = d.qpos[-2:]
            else:
                out[16] = d.qpos[-1]
                out[17] = d.qvel[-1]
        contact = d.contact
        for n in range(d.ncon):
            c = contact[n]
            if c.efc_address < 0:
                continue
            a, b = c.geom1, c.geom2
            mj.mj_contactForce(m, d, n, self.fi)
            normal = self.fi[0]
            out[11] = max(out[11], -c.dist)
            # MuJoCo's frame has local basis vectors in rows. Positive is on geom2.
            fz = c.frame[2] * normal + c.frame[5] * self.fi[1] + c.frame[8] * self.fi[2]
            if self.dump_pairs:
                self.pairs.setdefault((a, b), []).append((time, normal, fz, -c.dist))
            ta, tb = a in self.target, b in self.target
            if ta != tb:
                other = a if tb else b
                z = fz if tb else -fz
                if other in self.tool:
                    out[5] += z
                    if other in self.digit:
                        ix = self.digit[other]
                        out[ix] += normal
                        if ix < 3 and self.names[other].endswith("_0"):
                            out[31 + ix] += normal
                elif other == self.mat:
                    out[6] += z
                    out[8] += normal
                else:
                    out[7] += z
                    out[9] += normal
            else:
                if a in self.tool or b in self.tool:
                    out[12] = max(out[12], normal)
                    if self.key == "C18":
                        tip = a if a in self.digit else b
                        if self.digit.get(tip, 0) >= 3 and (
                            self.groups[b] == "pot" or self.groups[a] == "pot"
                        ):
                            out[10] += normal
        return out

    def step(self, u, record=True):
        m, d = self.m, self.d
        u = np.asarray(u, dtype=float)
        if u.shape != (self.nact,) or not np.isfinite(u).all():
            raise ValueError("Bad target")
        now = expand(u)
        if np.any(now < m.actuator_ctrlrange[:, 0] - 1e-9) or np.any(
            now > m.actuator_ctrlrange[:, 1] + 1e-9
        ):
            raise ValueError(f"Target outside servo limits {now}")
        prev = expand(self.last_control)
        du = (now - prev) / self.sub
        out = np.empty((self.sub, len(SIGNALS))) if record else None
        tape = self.key == "C19"
        for i in range(self.sub):
            d.ctrl[:] = prev + du * (i + 1)
            mj.mj_step(m, d)
            if self.nact == 8:
                self.left_peak = max(
                    self.left_peak, float(d.sensordata[2]), float(d.sensordata[3])
                )
            self._counter += 1
            if (
                abs(d.time - self._counter * self.dt) > 1e-8
                or np.any(d.warning.number)
                or not np.isfinite(d.qpos).all()
                or not np.isfinite(d.qvel).all()
                or not np.isfinite(d.qacc).all()
                or not np.isfinite(d.sensordata).all()
            ):
                self.fault = "MuJoCo warning, time discontinuity or nonfinite state"
                raise Fault(self.fault)
            if tape:
                hit = (d.ten_length > 0.004 + RUPTURE) & ~self.damage
                if hit.any():
                    for j in np.flatnonzero(hit):
                        self.breaks.append(
                            (
                                self._counter * self.dt,
                                int(j),
                                float(d.ten_length[j] - 0.004),
                            )
                        )
                    self.damage[hit] = True
                    m.tendon_stiffness[hit] = 0.0
            if record:
                out[i] = self.sample(d.time)
        self.last_control = u.copy()
        return out

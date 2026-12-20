"""Host-side Stone contact records and 2 kHz readback. Does not require Warp."""

from types import SimpleNamespace

import numpy as np

# This tape is specialized to the full C10 scene. Reject other dimensions.
NQ, NV, NB, NT, NE = 289, 268, 166, 124, 50
Q = 0
T = NQ
X = T + NT
R = X + 3 * NB
I = R + 4 * NB
E = I + NE
STRIDE = E + NE
# Each contact stores g0, g1, distance, active row, 3 reactions and 3x3 frame.
WIDTH = 16


def rotations(q):
    # MJWarp stores MuJoCo quaternions in wxyz order even in wp.quat.
    w, x, y, z = np.moveaxis(q, -1, 0)
    return np.stack(
        (
            1 - 2 * (y * y + z * z),
            2 * (x * y - w * z),
            2 * (x * z + w * y),
            2 * (x * y + w * z),
            1 - 2 * (x * x + z * z),
            2 * (y * z - w * x),
            2 * (x * z - w * y),
            2 * (y * z + w * x),
            1 - 2 * (x * x + y * y),
        ),
        axis=-1,
    )


def contact_view(raw):
    adr = np.arange(len(raw), dtype=np.int32) * 3
    adr[raw[:, 3] < 0] = -1
    return SimpleNamespace(
        geom=raw[:, :2].astype(np.int32),
        dist=raw[:, 2],
        efc_address=adr,
        frame=raw[:, 7:],
    ), raw[:, 4:7].ravel()


class FrameAudit:
    """Apply the unmodified ContactAudit once per recorded substep."""

    def __init__(self, env, raw, evaluator="reference"):
        self.env = env
        self.evaluator = evaluator
        self.stats, self.state, self.contacts = raw
        if np.any(self.stats[:, 3] != NE):
            raise RuntimeError("missing equality reactions")
        self.eq_ids = self.state[:, I:E].astype(np.int32)
        # On CUDA, connect constraints are grouped ahead of joint constraints.
        # Match by actual constraint ID, never rely on CPU row positions.
        order = np.argsort(self.eq_ids, axis=1, kind="stable")
        expected = np.repeat(np.arange(18), [3, 3, 1, 3, 3, 1] + [3] * 12)
        if not (np.take_along_axis(self.eq_ids, order, axis=1) == expected).all():
            raise RuntimeError("GPU equality IDs do not cover all closed chains")
        self.eq = np.take_along_axis(self.state[:, E:], order, axis=1)
        self.pos = self.state[:, X:R].reshape(-1, NB, 3)
        self.quat = self.state[:, R:I].reshape(-1, NB, 4)
        self.mat = rotations(self.quat)
        self.flags = int(np.bitwise_or.reduce(self.stats[:, 0]))
        self.status = int(np.bitwise_or.reduce(self.stats[:, 5]))

    def _sequential(self, monitor):
        env = self.env
        data = env.data
        sample = SimpleNamespace(
            ne=NE,
            warning=data.warning,
            qfrc_applied=np.array([self.status & 4]),
            xfrc_applied=np.array([0]),
        )
        monitor.data = sample
        try:
            for j in range(env.task.substeps):
                sample.time = (
                    env.time0 + (env.steps * env.task.substeps + j + 1) * env.task.dt
                )
                sample.qpos = self.state[j, :T]
                sample.ten_length = self.state[j, T:X]
                sample.xpos = self.pos[j]
                sample.xmat = self.mat[j]
                sample.efc_pos = self.eq[j]
                sample.ncon = int(self.stats[j, 4])
                sample.contact, sample.efc_force = contact_view(
                    self.contacts[j, : sample.ncon]
                )
                monitor()
        finally:
            monitor.data = data

    def apply(self, monitor):
        env = self.env
        data = env.data
        if self.evaluator == "reference" or self.status or self.flags:
            self._sequential(monitor)
        else:
            from .window import compare, evaluate, shadow

            if self.evaluator == "verify":
                other = shadow(monitor)
                self._sequential(other)
            evaluate(self, monitor)
            if self.evaluator == "verify":
                compare(monitor, other)
        if self.flags or self.status & 2:
            monitor.bad = True
        data.qpos[:] = self.state[-1, :T]
        data.ten_length[:] = self.state[-1, T:X]
        data.xpos[:] = self.pos[-1]
        data.xquat[:] = self.quat[-1]
        data.xmat[:] = self.mat[-1]
        # Policy time is counted in integrated steps. Float32 device time
        # drifts over 318160 additions and is retained separately in logs.
        data.time = env.time0 + (env.steps + 1) * env.task.control_dt
        self.end_contacts = contact_view(self.contacts[-1, : self.stats[-1, 4]])[0]

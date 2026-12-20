"""Read-only diagnostic for a handoff lost between two control boundaries.

Instrumented full-batch trials only. Never feed a logged pose into a rollout.
Keep the first loss per world and carton with previously latched transport,
no delivery at either endpoint and no remaining hand in transit. This bounds
what can be inferred: events entirely within a period can go unobserved.
"""

import warp as wp

from .tape import NQ, WIDTH, R

MIN_PAD = wp.constant(wp.float64(0.2))
OPPOSE = wp.constant(wp.float64(-0.72))


@wp.kernel(enable_backward=False)
def _inspect(
    step: int,
    history: wp.array3d[wp.uint8],
    load: wp.array3d[wp.float64],
    witness: wp.array3d[wp.float64],
):
    w, i = wp.tid()
    if step < 1 or witness[w, i, 0] != wp.float64(0):
        return
    previous = int(history[w, step - 1, i])
    active = int(history[w, step, i])
    if (previous & 192) == 0 or (active & 192) != 0 or ((previous | active) & 4) != 0:
        return
    for t in range(80):
        for h in range(2):
            if (previous & (64 << h)) == 0:
                continue
            k = i + 20 * h
            a = load[w, t, 25 + k]
            b = load[w, t, 35 + k]
            p = 65 + 4 * (4 + k)
            dot = wp.float64(0)
            for j in range(3):
                dot += load[w, t, p + j] * load[w, t, p + 40 + j]
            if a <= MIN_PAD or b <= MIN_PAD or dot >= OPPOSE * a * b:
                witness[w, i, 0] = wp.float64(step + 1)
                witness[w, i, 1] = wp.float64(t)
                witness[w, i, 2] = wp.float64(h)
                witness[w, i, 3] = a
                witness[w, i, 4] = b
                witness[w, i, 5] = dot
                witness[w, i, 6] = load[w, t, 15 + i]
                return


@wp.kernel(enable_backward=False)
def _freeze(
    step: int,
    prior: wp.array2d[float],
    witness: wp.array3d[wp.float64],
    states: wp.array3d[float],
    contacts: wp.array4d[float],
    stats: wp.array3d[int],
    pose: wp.array3d[float],
    contact_rows: wp.array4d[float],
    nrow: wp.array2d[int],
):
    w, i = wp.tid()
    if int(witness[w, i, 0]) != step + 1:
        return
    t = int(witness[w, i, 1])
    for k in range(NQ):
        if t == 0:
            pose[w, i, k] = prior[w, k]
        else:
            pose[w, i, k] = states[w, t - 1, k]
    for k in range(NQ, R):
        pose[w, i, k] = states[w, t, k]
    count = wp.min(stats[w, t, 4], contacts.shape[2])
    nrow[w, i] = count
    for j in range(count):
        for c in range(WIDTH):
            contact_rows[w, i, j, c] = contacts[w, t, j, c]


class GripProbe:
    """Only copy incident records after the end of the timing interval."""

    def __init__(self, env):
        n = env.count
        self.prior = wp.empty_like(env.engine.d.qpos)
        self.witness = wp.zeros((n, 10, 7), dtype=wp.float64)
        self.pose = wp.zeros((n, 10, R), dtype=float)
        self.contact_rows = wp.zeros(
            (n, 10, env.engine.tape.contacts.shape[2], WIDTH), dtype=float
        )
        self.counts = wp.zeros((n, 10), dtype=int)

    def clear(self):
        self.witness.zero_()
        self.pose.zero_()
        self.contact_rows.zero_()
        self.counts.zero_()

    def capture(self, env):
        tape = env.engine.tape
        wp.launch(
            _inspect,
            dim=(env.count, 10),
            inputs=[env.slot, env.history, env.score.loads, self.witness],
        )
        wp.launch(
            _freeze,
            dim=(env.count, 10),
            inputs=[
                env.slot,
                self.prior,
                self.witness,
                tape.state,
                tape.contacts,
                tape.stats,
                self.pose,
                self.contact_rows,
                self.counts,
            ],
        )

    def save(self):
        import numpy as np

        w = self.witness.numpy().copy()
        r, c = np.nonzero(w[:, :, 0])
        idx = r, c
        return {
            "grip_witness": w,
            "grip_pose": self.pose.numpy()[idx],
            "grip_contacts": self.contact_rows.numpy()[idx],
            "grip_count": self.counts.numpy()[idx],
        }

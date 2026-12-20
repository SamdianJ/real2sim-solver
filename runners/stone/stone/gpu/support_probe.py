"""Capture support losses without synchronizing or intervening in the solver.

The last 98 periods already record every carton load. Additionally retain
three collision samples around the first loss in each world and one fixed
control, including the pre-integration coordinates and all contact rows.
"""

import numpy as np
import warp as wp

from .record import NQ, WIDTH, I
from .support_checks import FIELDS


@wp.kernel(enable_backward=False)
def _select(
    step: int,
    control: int,
    history: wp.array3d[wp.uint8],
    loads: wp.array3d[wp.float64],
    table: wp.array2d[int],
):
    slot = wp.tid()
    if slot == history.shape[0]:
        if step == control:
            table[slot, 0] = step + 1
            table[slot, 1] = 0
            table[slot, 2] = 1
            table[slot, 3] = 40
        return
    if step == 0 or table[slot, 0] != 0:
        return
    for i in range(10):
        if (int(history[slot, step - 1, i]) & 32) != 0 and (
            int(history[slot, step, i]) & 8
        ) == 0:
            t = int(0)  # noqa: UP018, RUF046
            for k in range(1, 80):
                if loads[slot, k, 15 + i] < loads[slot, t, 15 + i]:
                    t = k
            table[slot, 0] = step + 1
            table[slot, 1] = slot
            table[slot, 2] = i
            table[slot, 3] = t
            return


@wp.kernel(enable_backward=False)
def _store(
    step: int,
    table: wp.array2d[int],
    prior: wp.array2d[float],
    state: wp.array3d[float],
    stats: wp.array3d[int],
    contacts: wp.array4d[float],
    poses: wp.array3d[float],
    counts: wp.array2d[int],
    rows: wp.array4d[float],
):
    slot, j, lane = wp.tid()
    if table[slot, 0] != step + 1:
        return
    w = table[slot, 1]
    t = wp.clamp(table[slot, 3], 1, 78) + j - 1
    n = stats[w, t, 4]
    if lane == 0:
        counts[slot, j] = n
    # The tape holds qpos *after* integrating, but forward kinematics and
    # contacts *before* integrating. Store matching translations AND rotations.
    for k in range(lane, I, 128):
        if k < NQ:
            if t == 0:
                poses[slot, j, k] = prior[w, k]
            else:
                poses[slot, j, k] = state[w, t - 1, k]
        else:
            poses[slot, j, k] = state[w, t, k]
    for idx in range(lane, wp.min(n, contacts.shape[2]) * WIDTH, 128):
        rows[slot, j, idx // WIDTH, idx % WIDTH] = contacts[
            w, t, idx // WIDTH, idx % WIDTH
        ]


class SupportProbe:
    """One slot per world plus a preselected world-zero witness."""

    def __init__(self, env):
        slots = env.count + 1
        self.control = env.begin + env.support.shape[1] // 2
        self.table = wp.zeros((slots, 4), dtype=int)
        self.poses = wp.zeros((slots, 3, I), dtype=float)
        self.counts = wp.zeros((slots, 3), dtype=int)
        self.rows = wp.zeros(
            (slots, 3, env.engine.tape.contacts.shape[2], WIDTH), dtype=float
        )

    def clear(self):
        for x in (self.table, self.poses, self.counts, self.rows):
            x.zero_()

    def capture(self, env):
        tape = env.engine.tape
        n = env.count + 1
        wp.launch(
            _select,
            dim=n,
            inputs=[env.slot, self.control, env.history, env.score.loads, self.table],
        )
        wp.launch(
            _store,
            dim=(n, 3, 128),
            block_dim=128,
            inputs=[
                env.slot,
                self.table,
                env.probe.prior,
                tape.state,
                tape.stats,
                tape.contacts,
                self.poses,
                self.counts,
                self.rows,
            ],
        )

    def save(self, first_end):
        table = self.table.numpy()
        stop = np.array(first_end)
        # The rollout after a same-step reset no longer follows its
        # original stream. Keep only in-episode witnesses and the control.
        chosen = np.flatnonzero(
            (table[:-1, 0] > 0) & ((stop == 0) | (table[:-1, 0] <= stop))
        )
        idx = np.append(chosen, len(stop))
        if table[-1, 0] != self.control + 1:
            raise ValueError("missing control sample")
        return dict(
            zip(
                FIELDS,
                (
                    table[idx],
                    self.poses.numpy()[idx],
                    self.counts.numpy()[idx],
                    self.rows.numpy()[idx],
                ),
                strict=True,
            )
        )

"""Contact-only reference for the six-carton display task.

The policy uses privileged poses and emits the same normalized 12-vector as any
policy. No prescribed motion acts on a carton or on the tray.
"""

from math import atan2, cos, sin

import numpy as np

from .policy import Reference, at, tray_pose


class Display(Reference):
    # All tuning is in SI, expressed relative to the object's measured pose.
    auxiliary_angle = 0.21
    # Third slot from the left stays clear until the last carton is inserted.
    order = (0, 5, 1, 6, 2, 7)
    slots = (0, 1, 3, 4, 5, 2)

    def __init__(self, env, scenario="nominal", trace=False, closure_mm=None):
        super().__init__(env, scenario, trace, closure_mm)
        if self.t.rows == 1:
            self.order = tuple(range(5))
        if scenario == "bridge" or self.t.count < 6:
            self.slots = (0, 1, 2, 3, 4, 5)
        self.brace_xy = None
        self.brace_enabled = scenario != "no_support"

    @property
    def depth(self):
        return self.t.height - 0.017

    def squeeze(self, n):
        if self.closure_mm is not None:
            return self.t.width - 0.001 * self.closure_mm
        return self.t.width - (0.02974 if n == 5 else 0.02174)

    def unfold(self):
        t = self.t
        o, a = tray_pose(self.d)

        def pair(u, z):
            return [[*at(o, a, s * u, 0, z), a, 0.0, 0.004] for s in (-1, 1)]

        pos = t.tray_x / 2 - t.tray_h - 0.035
        yield from self.move("above folds", 1.05, *pair(pos, 0.45))
        yield from self.move("reach inside", 1.2, *pair(pos, 0.085))
        yield from self.move("seat fingers", 0.6, *pair(pos, 0.033))
        # Follow the free edge. Enter only the last 4 mm with the rubber pad,
        # keeping the metal follower clear of the paperboard.
        for th in [0.20, 0.28, 0.39, 0.52, 0.67, 0.82, 0.96, 1.12, 1.26, 1.36, 1.44]:
            px = t.tray_x / 2 - t.tray_h * cos(th) - 0.009
            pz = t.floor + t.board / 2 + t.tray_h * sin(th) + t.pad_length / 2 - 0.004
            yield from self.move(f"spread {th:.2f}", 0.16, *pair(px, pz))
        yield from self.move("back off", 0.45, *pair(0.15, 0.10))
        yield from self.move("clear tray", 1.10, *pair(0.15, 0.46))
        yield from self.move("park left", 0.72, L=[-0.45, -0.05, 0.43, 0, 0, 0.05])
        yield from self.move("wait", 1.0)

    def target(self, n):
        return (self.slots[n] - 2.5) * self.t.slot + (
            0.003 if n < 2 else 0.002 if n == 5 else 0.0
        )

    def pick(self, n, *, gap=0.078, bias=-0.003, depth=None, closure=None, high=False):
        self.index = self.order[n]
        box = self.d.body(f"box{self.index}")
        x, y = box.xpos[:2]
        z = self.depth if depth is None else self.t.height - depth
        entry = x + bias
        squeeze = self.squeeze(n) if closure is None else closure
        yield from self.move("approach", 1.10, R=[entry, y, z + 0.129, 0, 0, gap])
        yield from self.move("above", 0.52, R=[entry, y, z + 0.072])
        yield from self.move("descend", 1.0, R=[entry, y, z])
        yield from self.move("squeeze", 0.48, R=[x, y, z, 0, 0, squeeze])
        yield from self.move("pause", 0.2)
        yield from self.move("lift", 1.0, R=[x, y, z + (0.400 if high else 0.142)])
        if box.xpos[2] < self.t.height / 2 + 0.070:
            self.aborted = True
            return
        yield from self.move("clear stock", 1.13, R=[0.245, y])

    def left_pose(self, angle):
        """Closed tips bear on the exposed side, about 80 mm off the centerline."""
        t = self.t
        x, y = self.brace_xy
        o, a = tray_pose(self.d)
        z = t.height - 0.022 + t.floor
        X = (
            x
            - t.width / 2
            + (t.width + 0.013) * cos(angle)
            - (z - t.floor) * sin(angle)
        )
        Z = t.floor + (t.width + 0.013) * sin(angle) + (z - t.floor) * cos(angle)
        return [*at(o, a, X, y, Z), a, -angle, 0.003]

    def brace(self):
        self.index = self.order[5]
        self.brace_xy = self.env.local[self.order[1], :2] + [0, -0.08]
        p = self.left_pose(0)
        yield from self.move(
            "left approach", 1.21, L=[p[0] + 0.013, p[1], p[2] + 0.117, *p[3:]]
        )
        yield from self.move("hold", 0.82, L=[p[0] + 0.013, p[1], p[2]])
        for angle in np.linspace(0, self.auxiliary_angle, 8):
            yield from self.move("widen", 0.23, L=self.left_pose(angle))

    def withdraw(self):
        release = 0.114
        for angle in np.linspace(release, self.auxiliary_angle, 5)[::-1][1:]:
            yield from self.move("recover", 0.27, L=self.left_pose(angle))
        p = self.left_pose(release)
        yield from self.move("left clear", 0.93, L=[p[0], p[1], p[2] + 0.102])

    def pack(self, n):
        last = n == 5
        high = last and self.scenario != "low_pass"
        if last and self.brace_enabled:
            yield from self.brace()
        yield from self.pick(n, high=high)
        if self.aborted:
            return
        t = self.t
        o, a = tray_pose(self.d)
        x = self.target(n)
        z = self.depth + t.floor + 0.001
        yield from self.move(
            "carry",
            1.65,
            R=[
                *at(o, a, x - 0.0016, 0, z + (0.391 if high else 0.133)),
                a,
                0,
                self.squeeze(n),
            ],
        )
        box = self.d.body(f"box{self.index}")
        if box.xpos[2] < t.height / 2 + 0.064 or self.env.tilt[self.index] > 0.38:
            self.aborted = True
            yield from self.move("lost", 1.0)
            return
        pitch = atan2(box.xmat[2], box.xmat[8])
        yerror = self.env.local[self.index, 1]
        yield from self.move(
            "align",
            2.2 if high else 0.45,
            R=[*at(o, a, x - 0.0016, -yerror, z + 0.111), a, -pitch],
        )
        # Correct the residual from the grasped pose without altering its state.
        rel = np.array([x, 0]) - self.env.local[self.index, :2]
        shift = at(np.zeros(3), a, *rel, 0)[:2]
        here = self.env.drive.target[1, :2]
        yield from self.move("aim", 0.41, R=[*(here + shift), z + 0.103])
        yield from self.move("place", 1.45, R=[None, None, z])
        yield from self.move("settle", 0.18)
        yield from self.move("open", 0.42, R=[None] * 5 + [0.085])
        yield from self.move("retract", 0.98, R=[None, None, z + 0.109])
        if last and self.brace_enabled:
            yield from self.move("retreat", 1.25, R=[0.287, -0.08, 0.457])
            yield from self.withdraw()

    def actions(self):
        if self.t.start == "full":
            yield from self.transfer()
        if self.t.start != "open":
            yield from self.unfold()
        n = {"tip": 0, "bridge": 3, "drop": 5}.get(self.scenario, self.t.count)
        for j in range(n):
            yield from self.pack(j)
            if self.aborted:
                return
        if self.scenario in ("tip", "drop", "bridge"):
            from .slip import failure

            yield from failure(self)
            return
        yield from self.move(
            "home",
            1.25,
            L=[-0.49, -0.21, 0.46, 0, 0, 0.085],
            R=[0.39, -0.25, 0.49, 0, 0, 0.085],
        )
        yield from self.move("observe", self.t.dwell + 0.3)

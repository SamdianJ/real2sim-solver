"""Feedback motion primitives. This module may only read scene state and emit actions."""

from math import atan2, ceil, cos, pi, sin

import numpy as np

from .scene import HOME


def tray_pose(data):
    b = data.body("tray")
    R = b.xmat.reshape(3, 3)
    return b.xpos.copy(), atan2(R[1, 0], R[0, 0])


def at(o, yaw, x, y, z):
    c, s = cos(yaw), sin(yaw)
    return np.array([o[0] + c * x - s * y, o[1] + s * x + c * y, z])


class Reference:
    def __init__(self, env, scenario="nominal", trace=False, closure_mm=None):
        self.env = env
        self.t = env.task
        self.d = env.data
        self.scenario = scenario
        self.trace = trace
        self.closure_mm = closure_mm
        self.phase = ""
        self.index = -1
        self.aborted = False

    def move(self, phase, secs=0.2, L=None, R=None):
        env = self.env
        self.phase = phase
        start = env.drive.target.copy()
        end = start.copy()
        for i, x in enumerate((L, R)):
            if x is None:
                continue
            for j, v in enumerate(x):
                if v is not None:
                    end[i, j] = v
        end[:, 5] = np.clip(end[:, 5], 0, self.t.max_gap)
        delta = end - start
        secs = max(secs, 1.51 * np.max(abs(delta) / env.drive.rates))
        n = max(1, ceil(secs / self.t.control_dt))
        for s in np.arange(1, n + 1) / n:
            pos = start + delta * (s * s * (3 - 2 * s))
            yield (
                ((pos - env.drive.target) / env.drive.increments)
                .ravel()
                .astype(np.float32)
                .clip(-1, 1)
            )
        if self.trace:
            p, yaw = tray_pose(self.d)
            print(
                f"{self.d.time:5.2f} {phase:<18}",
                np.round(p * 1000, 2),
                round(yaw, 3),
                np.round(env.angles, 3),
                np.round(
                    [
                        np.linalg.norm(
                            self.d.geom(k + "_plus_pad").xpos
                            - self.d.geom(k + "_minus_pad").xpos
                        )
                        * 1000
                        - self.t.pad_t * 1000
                        for k in ("left", "right")
                    ],
                    1,
                ),
                np.round(self.d.body(f"box{max(0, self.index)}").xpos * 1000, 1),
                "min",
                round(self.d.contact.dist.min(initial=0) * 1000, 3),
                flush=True,
            )

    def transfer(self):
        t = self.t
        o, ang = tray_pose(self.d)
        _x, _y, z = o
        yaw = ang - pi
        row = -t.tray_x / 2 + 0.017
        pinch = 0.0094 if t.hand == "2f85" else 0.0033
        grab = at(o, ang, row, 0, z + 0.004)
        yield from self.move(
            "feed approach",
            1.4,
            L=[*at(o, ang, row - 0.116, 0, 0.098), yaw, pi / 2, 0.038],
        )
        yield from self.move("under edge", 0.46, L=at(o, ang, row - 0.09, 0, grab[2]))
        yield from self.move("straddle", 0.56, L=grab)
        yield from self.move(
            "pinch tray", 0.64, L=[None, None, None, None, None, pinch]
        )
        yield from self.move("settle pinch", 0.18)
        yield from self.move("raise tray", 0.64, L=[None, None, 0.106])
        yield from self.move(
            "turn",
            1.88,
            L=[row + 0.014, 0, 0.112, -pi, pi / 2, pinch],
            R=[0.134, 0, 0.468, 0, 0, 0.01],
        )
        yield from self.move(
            "lower tray",
            0.85,
            L=[None, None, 0.092, None, pi / 2 - (0.165 if t.hand == "2f85" else 0.20)],
        )
        yield from self.move("guide", 1.18, R=[0.134, 0, 0.049, 0, 0, 0.01])
        yield from self.move(
            "release tray",
            0.5,
            L=[None, None, 0.098, None, None, 0.072],
            R=[None, None, 0.042],
        )
        yield from self.move(
            "heel",
            0.68,
            L=[row + 0.020, None, 0.066, None, 0.90],
            R=[None, None, 0.037],
        )
        yield from self.move(
            "roll out",
            0.48,
            L=[row + 0.012, None, 0.048, None, 0.55],
            R=[None, None, 0.030],
        )
        yield from self.move(
            "withdraw", 0.58, L=[row - 0.145, None, 0.072], R=[None, None, 0.036]
        )
        yield from self.move(
            "clear edge", 0.55, L=[-0.46, None, 0.166], R=[None, None, 0.21]
        )
        yield from self.move("reorient", 1.3, L=[-0.29, 0, 0.235, 0, 0, 0.004])
        yield from self.move("rest", 0.22)

    def unfold(self):
        t = self.t
        o, a = tray_pose(self.d)

        def pair(u, z):
            return [[*at(o, a, s * u, 0, z), a, 0.0, 0.004] for s in (-1, 1)]

        pos = t.tray_x / 2 - t.tray_h - 0.018
        yield from self.move("above folds", 1.05, *pair(pos, 0.45))
        yield from self.move("reach inside", 1.1, *pair(pos, 0.085))
        yield from self.move("seat fingers", 0.46, *pair(pos, 0.030))
        for th in [0.20, 0.33, 0.50, 0.72, 0.94, 1.15, 1.37, 1.52]:
            px = t.tray_x / 2 - t.tray_h * cos(th) - 0.005
            pz = t.floor + t.board / 2 + t.tray_h * sin(th) + t.pad_length / 2 - 0.012
            yield from self.move(f"spread {th:.2f}", 0.135, *pair(px, pz))
        yield from self.move("back off", 0.35, *pair(0.15, 0.08))
        yield from self.move("clear tray", 1.10, *pair(0.15, 0.46))
        yield from self.move("park left", 0.72, L=[-0.45, -0.05, 0.43, 0, 0, 0.05])

    def pack(self, i):
        t = self.t
        self.index = i
        pos = self.d.body(f"box{i}").xpos
        x, y = pos[:2]
        gap = t.width + 0.002
        squeeze = t.width - (0.010 if t.compliant else 0.007)
        if self.closure_mm is not None:
            squeeze = t.width - 0.001 * self.closure_mm
        z = t.height - 0.019
        entry = x - 0.001
        yield from self.move(f"pick {i}", 0.76, R=[entry, y, z + 0.116, 0, 0, gap])
        yield from self.move("approach", 0.44, R=[entry, y, z + 0.049])
        yield from self.move("descend", 0.80, R=[entry, y, z])
        yield from self.move("squeeze", 0.30, R=[x, y, z, 0, 0, squeeze])
        yield from self.move("lift", 0.72, R=[None, None, z + 0.121])
        if pos[2] < t.height / 2 + 0.070:
            self.aborted = True
            yield from self.move(
                "failed lift", 0.40, R=[None, None, None, None, None, gap]
            )
            yield from self.move("back away", 0.48, R=[None, None, z + 0.14])
            return
        o, a = tray_pose(self.d)
        goal = at(o, a, (i - 2) * t.slot, 0, z + 0.121)
        yield from self.move("clear stock", 1.25, R=[0.236, y - 0.006])
        if self.scenario == "tip":
            yield from self.move(
                "angled approach",
                1.16,
                L=[*at(o, a, -0.253, -0.024, 0.120), a - 0.38, -0.62, 0.046],
                R=[*at(o, a, 0.015, 0, z + 0.121), a + 0.60],
            )
        else:
            yield from self.move("carry", 1.20, R=[*goal, a])
        if self.scenario == "tip" and i == 0:
            # Grasp is released with the carton leaning away from vertical.
            # The lower left edge lands in the tray, gravity supplies the fall.
            tilt = -0.272
            pitch_height = (
                t.floor + 0.002 + z * cos(tilt) + t.width / 2 * abs(sin(tilt))
            )
            pivot = at(o, a, -0.045, -0.021, 0.0)
            target = at(
                pivot,
                a + 0.60,
                z * sin(tilt) + t.width / 2 * cos(tilt),
                0,
                pitch_height,
            )
            yield from self.move("off axis", 1.0, R=[*target, a + 0.60, tilt, squeeze])
            yield from self.move("loosen", 0.18, R=[None] * 5 + [gap + 0.025])
            yield from self.move(
                "miss", 0.48, R=[target[0] - 0.042, target[1] - 0.03, z + 0.13]
            )
            yield from self.move("support", 0.74)
            yield from self.move(
                "lift left",
                0.52,
                L=[*at(o, a, -0.268, 0, 0.187), a - 0.38, -0.46, 0.046],
            )
            yield from self.move(
                "lose support", 0.56, L=[*at(o, a, -0.413, 0.01, 0.223)]
            )
            yield from self.move("settle", 1.0)
            return
        yield from self.move("place", 0.84, R=[None, None, z + t.floor + 0.001])
        yield from self.move("wait", 0.16)
        yield from self.move("open", 0.28, R=[None] * 5 + [gap])
        yield from self.move("retract", 0.6, R=[None, None, z + 0.12])

    def topple_stock(self):
        # A failed side pinch at the exposed rear carton. Both fingers sweep
        # left before closure. No generalized forces are applied to the box.
        self.index = 5
        t = self.t
        x, y = self.d.body("box5").xpos[:2]
        z = t.height - 0.019
        yield from self.move(
            "back row", 1.0, R=[x - 0.001, y, 0.46, 0, 0, t.width + 0.002]
        )
        yield from self.move("reach back", 1.32, R=[x - 0.001, y, z])
        yield from self.move(
            "catch corner", 0.64, R=[x - 0.098, y, z - 0.015, 0, -0.32, t.width + 0.009]
        )
        yield from self.move(
            "lose purchase", 0.46, R=[x - 0.135, y, 0.435, 0, -0.34, 0.110]
        )
        yield from self.move("bridge", 2.0)

    def drop(self):
        # Weaken squeeze during a forward transfer. No release impulse.
        self.index = 5
        t = self.t
        x, y = self.d.body("box5").xpos[:2]
        z = t.height - 0.019
        yield from self.move(
            "back row", 1.15, R=[x - 0.001, y, 0.46, 0, 0, t.width + 0.002]
        )
        yield from self.move("reach back", 1.32, R=[x - 0.001, y, z])
        yield from self.move(
            "squeeze",
            0.24,
            R=[x, y, z, 0, 0, t.width - (0.010 if t.compliant else 0.007)],
        )
        yield from self.move("raise high", 1.36, R=[None, None, z + 0.416])
        yield from self.move("approach front", 1.28, R=[0.094, -0.10, z + 0.416, 0.34])
        yield from self.move(
            "slip", 1.0, R=[0.081, -0.31, z + 0.410, 0.90, 0.21, t.width + 0.002]
        )
        yield from self.move("fall", 1.25)

    def actions(self):
        if self.t.start == "full":
            yield from self.transfer()
        if self.t.start != "open":
            yield from self.unfold()
        n = {"tip": 1, "bridge": 3, "drop": 5}.get(self.scenario, self.t.count)
        if self.scenario in ("drop", "bridge") and self.t.rows < 2:
            raise ValueError("drop and bridge need the second row")
        for i in range(n):
            yield from self.pack(i)
            if self.aborted:
                return
        if self.scenario == "tip":
            return
        if self.scenario == "bridge":
            yield from self.topple_stock()
            return
        if self.scenario == "drop":
            yield from self.drop()
            return
        yield from self.move("home", 1.1, *HOME)
        yield from self.move("observe", self.t.dwell + 1.0)

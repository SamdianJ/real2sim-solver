"""Action-only reference for the diagonal-fold scene.

Positions come from the current tray and stock poses (privileged teacher).
Time marks pace the servo waypoints on the expert clock. Neither time nor
the phase label participates in the paper mechanics or the success gate.
"""

from math import cos, sin

import numpy as np

from .gusset import dimensions
from .policy import at, tray_pose
from .slide import Tracked


class PaperTeacher(Tracked):
    # Reference timings are rounded 10 Hz observations, not mechanical events.
    grip_times = (43.3, 61.0, 83.0, 96.5, 116.3, 134.4)
    seat_times = (49.2, 69.4, 90.3, 102.5, 123.0, 145.3)
    engage = 0.003
    clearance = 0.008
    spread_stop = 1.55
    opening_scale = 1.0
    press = 0.005
    push_height = 0.052
    pivot = 0.40
    roll = 0.11
    station = 0.0
    paced = True
    two_hands = True
    do_square = True
    tilt_target = 0.31

    def __init__(self, env, scenario="guided", trace=False, closure_mm=None):
        super().__init__(env, scenario, trace, closure_mm)
        self.spread_angle = self.tilt_target
        self.paced = self.paced and self.t.start == "full"

    def until(self, stamp, minimum):
        return (
            max(minimum, stamp - self.env.steps * self.t.control_dt - 1e-9)
            if self.paced
            else minimum
        )

    def move(self, phase, secs=0.2, L=None, R=None):
        # Carry and turn overlap the right-hand approach as in the video.
        if self.paced and self.index < 0:
            secs = {
                "over stack": 2.38,
                "enter tray": 1.24,
                "engage lip": 0.76,
                "above lip": 0.74,
                "feed approach": 1.14,
                "under edge": 0.40,
                "straddle": 0.50,
                "lower tray": 0.84,
                "guide": 0.34,
                "heel": 0.54,
                "roll out": 0.40,
                "withdraw": 0.50,
                "clear edge": 0.43,
                "rest": 0.08,
            }.get(phase, secs)
            if phase == "turn":
                R = list(R)
                R[2] = 0.215
            elif phase == "lower tray":
                R = [None, None, 0.130]
            elif phase == "reorient":
                o, a = tray_pose(self.d)
                x = self.t.tray_x / 2 - self.t.tray_h - 0.035
                L = [*at(o, a, -x, 0, 0.132), a, 0.0, 0.004]
                R = [*at(o, a, x, 0, 0.132), a, 0.0, 0.004, self.open_roll]
        if self.paced and self.index in self.order:
            n = self.order.index(self.index)
            if phase == "approach":
                secs = self.until(self.grip_times[n] - 1.53, secs)
            elif phase == "above":
                secs = self.until(self.grip_times[n] - 1.0, secs)
            elif phase == "carry":
                secs = self.until(self.seat_times[n] - (5.1 if n == 5 else 2.45), secs)
            elif phase == "left approach":
                secs = self.until(126.7, secs)
            elif phase == "press":
                secs = self.until(150.4, secs)
            elif phase == "home":
                secs = self.until(158.4, secs)
        yield from super().move(phase, secs, L, R)

    def unfold(self):
        t = self.t
        o, a = tray_pose(self.d)
        rx, _, e, _ = dimensions(t)

        def pair(u, z):
            return [[*at(o, a, s * u, 0, z), a, 0.0, 0.004] for s in (-1, 1)]

        pos = t.tray_x / 2 - t.tray_h - 0.035
        if not self.paced:
            yield from self.move("above folds", 1.05, *pair(pos, 0.45))
            yield from self.move("reach inside", 1.2, *pair(pos, 0.085))
        else:
            yield from self.move(
                "reach inside", self.until(18.38, 0.24), *pair(pos, 0.08)
            )
        yield from self.move(
            "seat fingers", 0.37 if self.paced else 0.60, *pair(pos, 0.027)
        )
        # This arc is a wrist trajectory in Cartesian space. The free folded
        # edge may escape, stall, spring ahead or miss the fingers entirely.
        for th in np.linspace(0.15, self.spread_stop, 14):
            px = rx - t.tray_h * cos(th) - e * sin(th) - self.clearance
            pz = (
                t.floor
                + t.board / 2
                + e * (1 - cos(th))
                + t.tray_h * sin(th)
                + t.pad_length / 2
                - self.engage
            )
            left, right = pair(px, pz)
            if not self.two_hands:
                right = pair(pos, 0.03)[1]
            duration = (
                0.20 if th < 0.79 else 0.315 if th < 1.23 else 0.238
            ) * self.opening_scale
            yield from self.move(f"spread {th:.2f}", duration, left, right)
        if self.do_square:
            yield from self.square()
        yield from self.move("back off", 0.45, *pair(0.15, 0.10))
        yield from self.move("clear tray", 1.10, *pair(0.15, 0.46))
        yield from self.move("park left", 0.72, L=[-0.45, -0.05, 0.43, 0, 0, 0.05])
        yield from self.move("wait", self.until(39.60, 0.65))

    def square(self):
        """Touch the inside of each long rail and let it unload freely."""
        t = self.t
        o, a = tray_pose(self.d)

        def pair(x, y, z):
            return [
                [*at(o, a, -s * x, s * y, z), a, -s * self.pivot, 0.004, s * self.roll]
                for s in (1, -1)
            ]

        yield from self.move("withdraw ends", 0.8, *pair(0.158, 0, 0.069))
        yield from self.move(
            "across", self.until(26.75, 1.40), *pair(0.115, 0.07, 0.096)
        )
        yield from self.move("inside long", 1.45, *pair(self.station, 0.076, 0.093))
        yield from self.move(
            "lower long",
            self.until(29.55, 0.8),
            *pair(self.station, 0.084, self.push_height),
        )
        yield from self.move(
            "push long",
            1.3,
            *pair(self.station, t.tray_y / 2 - 0.012 + self.press, self.push_height),
        )
        yield from self.move("hold long", 0.5)
        yield from self.move(
            "ease long",
            self.until(33.60, 1.2),
            *pair(self.station, 0.077, self.push_height),
        )
        yield from self.move("return rail", 1.2, *pair(0.12, 0.071, 0.091))
        yield from self.move(
            "home ends",
            1.30,
            L=[*at(o, a, -0.15, 0, 0.10), a, 0, 0.004, self.open_roll],
            R=[*at(o, a, 0.15, 0, 0.10), a, 0, 0.004, self.open_roll],
        )

    def actions(self):
        """Use identical dynamics and success criteria for all four demonstrations."""
        if self.scenario not in ("tip", "bridge", "drop"):
            yield from super().actions()
            return
        if self.t.start == "full":
            yield from self.transfer()
        if self.t.start != "open":
            yield from self.unfold()
        for j in range({"tip": 0, "bridge": 3, "drop": 5}[self.scenario]):
            yield from self.pack(j)
            if self.aborted:
                return
        yield from {
            "tip": self.tip_incident,
            "bridge": self.bridge_incident,
            "drop": self.drop_incident,
        }[self.scenario]()

    def tip_incident(self, gap=0.056, yaw=0.548, descent=0.003):
        """Shallow pinch, skew contact, then a left-hand catch (f512–527).

        Hold the rescue pose for observation. The right jaw starts to open
        after the push and wait, with no release trigger in the dynamics.
        """
        yield from self.pick(0, depth=-0.011, closure=gap)
        if self.aborted:
            return
        o, a = tray_pose(self.d)

        def pose(x, y, z, q=0.0):
            return [*at(o, a, x, y, z), a + yaw, q, gap, 0.05]

        sx, sy, sz = -0.233, -0.012, 0.081
        yield from self.move(
            "approach tray",
            1.35,
            L=[*at(o, a, sx, sy, sz), a - 0.38, -0.62, 0.005],
            R=pose(-0.002, 0, 0.485),
        )
        x, y, z = -0.1115, -0.063, 0.3629 - descent
        yield from self.move("skew", 2.08, R=pose(x, y, z, -0.286))
        yield from self.move("skew", 0.16)
        yield from self.move(
            "push", 0.56, R=pose(x - 0.066, y - 0.031, z - 0.010, -0.259)
        )
        yield from self.move("wait", 0.36)
        yield from self.move(
            "lift left",
            0.52,
            L=[*at(o, a, sx + 0.019, sy, sz + 0.029), None, None, 0.044],
            R=[None, None, 0.469, None, 0.0, 0.078, 0],
        )
        yield from self.move("catch", 1.2)

    def bridge_incident(self, factor=1.0):
        """Drag the rear top edge without first lifting clear of the stock.

        These are wrist waypoints fitted retrospectively. The putative
        pivot is a reference to the initial position only. It is neither
        a model joint nor a geometric constraint on the carton.
        """
        self.index = self.order[3]
        x, y = self.d.body(f"box{self.index}").xpos[:2]
        z = self.t.height + 0.008
        entry = x - 0.003
        yield from self.move("approach", 1.10, R=[entry, y, z + 0.129, 0, 0, 0.078])
        yield from self.move("above", 0.52, R=[entry, y, z + 0.072])
        yield from self.move("descend", 1.0, R=[entry, y, z])
        yield from self.move("squeeze", 0.48, R=[x, y, z, 0, 0, 0.067])
        yield from self.move("pause", 0.2)
        # The stock can slip during jaw closure. Re-observe at the start
        # of the stroke and keep this single estimate for all six waypoints.
        x, y = self.d.body(f"box{self.index}").xpos[:2]
        radius = self.t.width / 2
        theta, phi = 0.87709, 0.249181
        roll = 0.769584
        for j in range(1, 7):
            u = j / 6
            th = theta * u
            px = (
                x
                - 0.071989 * u * factor
                + (radius * (cos(th) - 1) - z * sin(th)) * factor
            )
            py = y - 0.04382 * u
            pz = radius * sin(th) + z * cos(th) - 0.000682 * u
            gap = 0.051947 + (0.065433 - 0.051947) * max(0, 3 * u - 2)
            yield from self.move(
                "turn out",
                1.00137 / 6,
                R=[
                    px,
                    py,
                    pz,
                    u * phi,
                    -th - 0.012489 * u,
                    gap,
                    0.51 + (roll - 0.51) * u,
                ],
            )
        yield from self.move(
            "up",
            0.55,
            R=[
                px + 0.00382,
                py,
                pz + 0.14,
                phi,
                -theta - 0.012489 + 0.16785,
                0.074,
                roll,
            ],
        )
        yield from self.move("wait", 0.45)
        yield from self.move("back", 0.96, R=[0.34, 0.19, 0.49, 0, 0, 0.085, 0.51])
        yield from self.move("settle", 0.85)

    def drop_incident(self, gap=0.071, dip=-0.71242):
        """Loss in a moving grip, approaching f1533 from the rear of the table.

        Keep the 71 mm free-gap command during the lift, turn and fall.
        Blend a trapezoidal fore-aft velocity with an independently timed
        wrist rotation. The onset of slip and the flight are emergent.
        """
        yield from self.brace()
        yield from self.pick(5, depth=0.010, closure=gap, high=True)
        if self.aborted:
            return
        yield from self.move("fly", 1.8, R=[0.138, 0.158, 0.79, 0.52, 0.0, gap, 0.57])
        drive = self.env.drive
        q = drive.target[1].copy()
        goal = q.copy()
        goal[0] -= 0.02505
        goal[2] += 0.02193
        goal[3] -= 0.51143
        goal[4] = dip
        goal[6] += 0.05777
        n, delay, coast = 14, 4, 7
        self.phase = "turn out"
        for i in range(delay + n + coast):
            s = min(1.0, max(0.0, (i + 1 - delay) / n))
            x = q + (goal - q) * s * s * (3 - 2 * s)
            u = np.zeros((2, 7))
            u[1] = (x - drive.target[1]) / drive.increments
            u[1, 1] = (
                -min(1.0, (i + 1) / 3, (n + delay + coast - i) / 4)
                * 0.63046
                / drive.rates[1]
            )
            if abs(u).max() > 1.000001:
                raise ValueError("forward swing exceeds wrist rates")
            yield u.astype(np.float32).ravel()
        back = drive.target[1].copy()
        back[2] = min(0.812, back[2] + 0.026)
        back[4] -= 0.07
        back[5] = gap
        yield from self.move("slip", 0.4, R=back)
        yield from self.move("settle", 0.8)

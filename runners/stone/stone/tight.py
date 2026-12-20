"""Reference for the squeeze fit seen in the expert recordings.

Five upright cartons occupy the near-full floor. Spread the first two at
the top, remove the left fingers from the gap, then support from outside
while guiding a sixth in. The last squeeze from both sides is an additional
straightening action to test a stricter 4 degree rest criterion.
"""

from math import atan2, cos, sin

import numpy as np

from .display import Display
from .policy import at, tray_pose


class Tight(Display):
    # Controller parameters. All motion passes through PackingEnv.step.
    spread_angle = 0.330
    left_approach = -0.394
    left_guide = -0.24
    left_press = -0.05
    left_finish = -0.03
    right_finish = 0.063
    upper_x = -0.078
    middle_x = -0.061
    lower_x = -0.033
    entry_pitch = -0.06
    exit_pitch = -0.015

    def target(self, n):
        t = self.t
        pitch = t.width + 0.00226
        edge = (t.tray_x - t.board - t.width) / 2 - 0.0035
        if n < 2 or t.count < 6 or self.scenario == "bridge":
            return -edge + n * pitch
        if n < 5:
            return edge - (4 - n) * pitch
        return self.lower_x

    def spread_pose(self, angle):
        t = self.t
        x, y = self.brace_xy
        o, a = tray_pose(self.d)
        z = t.height + 0.011
        x = x - t.width / 2 + (t.width + 0.012) * cos(angle) - z * sin(angle)
        h = t.floor + (t.width + 0.012) * sin(angle) + z * cos(angle)
        return [*at(o, a, x, y, h), a, -angle, 0.002]

    def top_gap(self):
        """Opening between the facing top edges projected on the tray's x axis.

        Privileged rigid poses only. The estimate neglects local compression,
        yaw across the carton depth and occlusion by the grippers.
        """
        axis = self.d.body("tray").xmat.reshape(3, 3)[:, 0]

        def edge(i, sign):
            b = self.d.body(f"box{self.order[i]}")
            top = [sign * self.t.width / 2, 0.0, self.t.height / 2]
            return b.xpos + b.xmat.reshape(3, 3) @ top

        return float((edge(2, -1) - edge(1, 1)) @ axis)

    def spread_correction(self, gap):
        # Small angle approximation dx/dtheta ~ carton height. Bound the
        # increment to keep the left pair from passing the tipping point.
        return float(np.clip((self.t.width + 0.039 - gap) / self.t.height, 0.0, 0.018))

    def brace(self):
        yield from self.start_brace()
        yield from self.finish_brace()

    def start_brace(self):
        """Run to the last nominal spreading action, just before feedback."""
        self.index = self.order[5]
        self.brace_xy = self.env.local[self.order[1], :2] + [0, -0.080]
        p = self.spread_pose(0)
        yield from self.move(
            "left approach", 1.21, L=[p[0], p[1], p[2] + 0.117, *p[3:]]
        )
        yield from self.move("hold", 0.99, L=p)
        for angle in np.linspace(0, self.spread_angle, 8)[1:]:
            yield from self.move("widen", 0.23, L=self.spread_pose(angle))

    def finish_brace(self):
        angle = self.spread_angle
        before = self.top_gap()
        if self.scenario in ("guided", "guided_fan"):
            angle += self.spread_correction(before)
            yield from self.move("trim opening", 0.16, L=self.spread_pose(angle))
        self.insertion = {
            "before_trim_mm": before * 1000,
            "spread_rad": angle,
            "before_clear_mm": self.top_gap() * 1000,
        }
        end = self.spread_pose(angle)
        yield from self.move(
            "left clear", 0.81, L=[end[0] - 0.03, end[1], end[2] + 0.110]
        )
        self.insertion["after_clear_mm"] = self.top_gap() * 1000

    def side(self, angle, offset=0.0, right=False):
        t = self.t
        o, a = tray_pose(self.d)
        sign = 1 if right else -1
        height = t.height - (0.05417 if right else 0.03617)
        x = sign * ((t.tray_x - t.board) / 2 + 0.013 + offset) + height * sin(angle)
        z = t.floor + height * cos(angle) - sign * 0.044 * sin(angle)
        return [*at(o, a, x, -0.01, z), a, angle, 0.003]

    def straighten(self):
        yield from self.move("outside", 0.74, R=self.side(0.22, 0.027, True))
        yield from self.move(
            "recenter",
            1.42,
            L=self.side(self.left_finish),
            R=self.side(self.right_finish, 0, True),
        )
        yield from self.move("relax", 0.30)
        l = self.side(self.left_finish, 0.04)
        r = self.side(self.right_finish, 0.04, True)
        yield from self.move("both out", 0.86, L=l, R=r)
        l[2] += 0.16
        r[2] += 0.16
        yield from self.move("clear", 0.85, L=l, R=r)

    def pack(self, n):
        if n < 5:
            yield from super().pack(n)
            return
        assist = self.scenario not in ("no_support", "no_return")
        spread = self.scenario not in ("no_support", "no_spread")
        if spread:
            yield from self.brace()
        high = self.scenario != "low_pass"
        yield from self.pick(n, high=high)
        if self.aborted:
            return
        if spread:
            gap = self.top_gap()
            self.insertion["before_transfer_mm"] = gap * 1000
            if self.scenario in ("guided", "guided_fan") and gap < self.t.width + 0.012:
                # Stop with the sixth carton still in hand. This is a failed
                # policy ending, never a successful insertion or a Gym reset.
                self.insertion["blocked"] = True
                self.aborted = True
                return
        t = self.t
        o, a = tray_pose(self.d)
        z = self.depth + t.floor + 0.001
        box = self.d.body(f"box{self.index}")

        def pose(x, h, angle, correction=0.0):
            # Express the path in terms of the expected *bottom* center.
            xx = x + self.depth * sin(angle)
            zz = z + h + self.depth * (cos(angle) - 1)
            return [*at(o, a, xx, 0, zz), a, angle + correction, self.squeeze(n)]

        side = self.side(-0.41, 0.06)
        if assist:
            yield from self.move("go outside", 1.18, L=[*side[:2], 0.437, *side[3:]])
        entry = self.entry_pitch if spread else 0.0
        x = self.upper_x if spread else -0.041
        yield from self.move(
            "carry",
            1.83,
            L=side if assist else None,
            R=pose(x, 0.393 if high else 0.133, entry),
        )
        if box.xpos[2] < t.height / 2 + 0.064 or self.env.tilt[self.index] > 0.38:
            self.aborted = True
            yield from self.move("lost", 1.0)
            return
        correction = entry - atan2(box.xmat[2], box.xmat[8])
        yield from self.move("aim", 0.7, R=pose(x, 0.353, entry, correction))
        yield from self.move(
            "align",
            2.0,
            L=self.side(self.left_approach) if assist else None,
            R=pose(self.middle_x if spread else -0.041, 0.185, entry, correction),
        )
        yield from self.move(
            "place",
            2.32,
            L=self.side(self.left_guide) if assist else None,
            R=pose(self.lower_x, 0.0, self.exit_pitch, correction),
        )
        yield from self.move("settle", 0.18)
        yield from self.move("open", 0.42, R=[None] * 5 + [0.085])
        yield from self.move("retract", 0.98, R=[None, None, z + 0.120])
        if assist:
            yield from self.move("retreat", 1.25, R=[0.287, -0.08, 0.457])
            yield from self.move("press", 1.90, L=self.side(self.left_press))
            yield from self.move("relax", 0.30)
            if self.scenario not in ("skip_recenter", "natural", "guided_fan"):
                yield from self.straighten()
            else:
                yield from self.move(
                    "release", 0.86, L=self.side(self.left_press, 0.04)
                )

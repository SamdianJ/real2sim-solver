"""One testable action explanation for the first expert placement.

Start from the earlier observed open-tray pose. Couple a light left push
near the front corner to a small motion of the first carton while held in
the right gripper. The contact solver determines all actual tray motion.
"""

from __future__ import annotations

import numpy as np

from .policy import at, tray_pose
from .reach import Reach


class Slide(Reach):
    # Post-hoc choice after a two-layer search. SI, angles in radians.
    release_offset = (-0.006, -0.045, -0.035)
    left_clearance = 0.025
    left_station = -0.108
    left_height = 0.033
    advance_x = 0.026
    right_motion = (0.010, 0.043, 0.08)
    first_height = 0.006

    def _offset(self, seq, phase):
        if seq is None or seq[0] is None:
            return seq
        x, y, yaw = self.release_offset
        target = list(seq)
        along = target[0]
        target[0] = x + np.cos(yaw) * along
        target[1] = y + np.sin(yaw) * along
        if len(target) > 3 and target[3] is not None:
            target[3] += yaw
        return target

    def support(self, dx=0.0, dy=0.0, height=None):
        position = at(
            self.origin,
            self.rotation,
            -self.t.tray_x / 2 - self.left_clearance + dx,
            self.left_station + dy,
            self.left_height if height is None else height,
        )
        return [*position, self.rotation, -0.4, 0.002, 0.0]

    def move(self, phase, secs=0.2, L=None, R=None):
        if phase in ("turn", "heel", "roll out", "withdraw", "guide"):
            # Re-aim the hand path only. The left wrist still carries the
            # entire tray by clamping the exposed lip.
            L, R = self._offset(L, phase), self._offset(R, phase)
        if self.index == 0:
            if phase == "carry":
                self.origin, self.rotation = tray_pose(self.d)
                L = self.support(-0.03, height=0.155)
            elif phase == "align":
                L = self.support(-0.015)
                secs = 0.8
            elif phase == "aim":
                L = self.support()
            elif phase == "place":
                yield from self.slide(secs, R[2])
                return
            elif phase == "retract":
                L = [-0.39, -0.11, 0.284]
        yield from super().move(phase, secs, L, R)

    def slide(self, secs, height):
        yield from super().move(
            "place", secs, R=[None, None, height + self.first_height]
        )
        dx, dy, yaw = self.right_motion
        p = self.env.drive.target[1]
        yield from super().move(
            "push",
            1.40,
            L=self.support(self.advance_x, dy - 0.008),
            R=[p[0] + dx, p[1] + dy, None, p[3] + yaw],
        )
        yield from super().move("unload", 0.4, L=self.support(-0.03, dy - 0.008))
        # The box is still gripped above the deck. Aim once in the NEW
        # tray frame to compensate for any drift, then lower and release.
        _, angle = tray_pose(self.d)
        box = self.d.body("box0")
        shift = np.array([self.target(0), 0.0]) - self.env.local[0, :2]
        diff = at(np.zeros(3), angle, *shift, 0.0)
        w = self.env.drive.target[1]
        gap = angle - np.arctan2(box.xmat[3], box.xmat[0])
        yield from super().move(
            "center", 0.50, R=[w[0] + diff[0], w[1] + diff[1], None, w[3] + gap]
        )
        yield from super().move("set", 0.46, R=[None, None, height])


class Tracked(Slide):
    """Clear the active lip while keeping the coupler out of the feeder."""

    def _offset(self, seq, phase):
        target = super()._offset(seq, phase)
        if seq is not None and seq[0] is not None and phase == "withdraw":
            # Only withdrawal after rolling the fingers off the free lip.
            target[0] += 0.028
        return target


class TrackedFan(Tracked):
    """A separate presentation target, measured against exterior image widths.

    Retract to the right after opening the jaws. The moving right finger can
    still load a neighbour. Follow with a milder left press and no final squeeze.
    """

    natural_press = -0.16
    exit_right = 0.034
    exit_rise = 0.020

    def move(self, phase, secs=0.2, L=None, R=None):
        if self.index == 7 and phase == "retract":
            p = self.env.drive.target[1]
            yield from super().move(
                "flare",
                0.70,
                R=[p[0] + self.exit_right, None, p[2] + self.exit_rise, None, p[4]],
            )
        yield from super().move(phase, secs, L, R)

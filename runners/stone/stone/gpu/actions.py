"""Device-resident double precision target accumulation and 2F-85 linkage.

The initial target, lookup tables, joint limits and velocity scales are
shared with the CPU Drive. Only the physical actuator buffers are float32.
"""

import numpy as np
import warp as wp

from ..linkage import ADVANCE, DRIVER, GAPS
from ..motion import motor_targets


@wp.func
def _lookup(table: wp.array2d[wp.float64], row: int, value: wp.float64):
    low = int(0)  # noqa: RUF046, UP018 -- mutable loop variable in Warp
    high = table.shape[1] - 1
    if value <= table[row, 0]:
        return table[row + 1, 0]
    if value >= table[row, high]:
        return table[row + 1, high]
    while high - low > 1:
        middle = (low + high) // 2
        if table[row, middle] <= value:
            low = middle
        else:
            high = middle
    slope = (table[row + 1, high] - table[row + 1, low]) / (
        table[row, high] - table[row, low]
    )
    return table[row + 1, low] + (value - table[row, low]) * slope


@wp.kernel(enable_backward=False)
def _targets(
    action: wp.array2d[float],
    drive: wp.array2d[wp.float64],
    knots: wp.array2d[wp.float64],
    pose: wp.array2d[wp.float64],
    motor: wp.array3d[wp.float64],
    bad: wp.array[int],
):
    w, h = wp.tid()
    b = h * 7
    for k in range(7):
        a = action[w, b + k]
        if not wp.isfinite(a):
            wp.atomic_or(bad, w, 1)
            a = 0.0
        pose[w, b + k] = wp.clamp(
            pose[w, b + k] + wp.float64(wp.clamp(a, -1.0, 1.0)) * drive[2, k],
            drive[0, k],
            drive[1, k],
        )
        motor[w, 0, b + k] = motor[w, 1, b + k]
    yaw = pose[w, b + 3]
    pitch = pose[w, b + 4]
    roll = pose[w, b + 6]
    q = _lookup(knots, 0, pose[w, b + 5])
    length = _lookup(knots, 2, q)
    cy, sy = wp.cos(yaw), wp.sin(yaw)
    cp, sp = wp.cos(pitch), wp.sin(pitch)
    cr, sr = wp.cos(roll), wp.sin(roll)
    motor[w, 1, b + 0] = pose[w, b + 0] + length * (cy * sp * cr + sy * sr)
    motor[w, 1, b + 1] = pose[w, b + 1] + length * (sy * sp * cr - cy * sr)
    motor[w, 1, b + 2] = pose[w, b + 2] + length * (cp * cr)
    motor[w, 1, b + 3] = yaw
    motor[w, 1, b + 4] = pitch
    motor[w, 1, b + 5] = roll
    motor[w, 1, b + 6] = q


class DeviceDrive:
    def __init__(self, stepper):
        d = stepper.drive
        self.motor = stepper.targets
        self.n = stepper.n
        self.initial = stepper.initial.reshape(14)
        self.first = motor_targets(stepper.initial, stepper.task)
        self.drive = wp.array(
            np.stack([d.low, d.limit, d.increments]), dtype=wp.float64
        )
        self.knots = wp.array(
            np.stack([GAPS[::-1], DRIVER[::-1], DRIVER, ADVANCE]), dtype=wp.float64
        )
        self.pose = wp.empty((self.n, 14), dtype=wp.float64)
        self.bad = wp.zeros(self.n, dtype=int)
        self.reset()

    def reset(self):
        self.pose.assign(np.tile(self.initial, (self.n, 1)))
        self.motor.assign(np.tile(self.first, (self.n, 2, 1)))
        self.bad.zero_()

    def apply(self, action):
        if (
            action.dtype != wp.float32
            or action.shape != (self.n, 14)
            or action.device != self.pose.device
        ):
            raise ValueError(
                "provide a float32 [world,14] action on the stepper device"
            )
        wp.launch(
            _targets,
            dim=(self.n, 2),
            inputs=[action, self.drive, self.knots, self.pose, self.motor, self.bad],
        )

"""Calibrated head and wrist images, plus a sensor-only Gymnasium wrapper."""

from __future__ import annotations

import gymnasium as gym
import mujoco as mj
import numpy as np
from gymnasium import spaces
from PIL import Image

from .config import PAIRED_CAMERA, SIDES
from .env import PackingEnv
from .linkage import WRIST_CAMERA

# Head sampling ratios fitted from 256x256 tracking. MJCF already specifies fy.
CAMERAS = {
    "calibrated": (128.0, 128.0, 114.54833, 164.50118, 0.0),
    "expert": (128.0, 128.0, 112.11076, 164.65155, 0.0),
    "registered": (128.0, 128.0, *PAIRED_CAMERA[:2], 0.0),
}
for side, (cx, cy, fx, fy, _, _, _, roll) in WRIST_CAMERA.items():
    CAMERAS[side + "_camera"] = (cx, cy, fx, fy, roll)


def sample(image, camera, size=256):
    """Map a pinhole rendering to the anisotropic, off-center RGB sampling grid."""
    cx, cy, fx, fy, roll = CAMERAS[camera]
    c, s = np.cos(roll), np.sin(roll)
    w, h = image.size
    # The roll is defined in square output pixels. Invert it before converting
    # the pixel aspect. The base render always uses a centered projection.
    m = np.diag([fy / fx, 1.0]) @ np.array([[c, s], [-s, c]]) * (h / 256.0)
    offset = np.array([w / 2, h / 2]) - m @ [cx, cy]
    a = np.column_stack([m * (256 / size), offset]).ravel()
    return image.transform(
        (size, size), Image.Transform.AFFINE, a, Image.Resampling.BILINEAR
    )


class CameraBank:
    def __init__(self, m, side=256):
        self.side = side
        self.height = max(side, 128)
        self.render = mj.Renderer(m, height=self.height, width=int(1.65 * self.height))

    def capture(self, d, name):
        self.render.update_scene(d, camera=name)
        return np.asarray(
            sample(Image.fromarray(self.render.render()), name, self.side)
        ).copy()

    def close(self):
        self.render.close()


def proprio_joints(t):
    names = ["x", "y", "z", "yaw", "pitch"] + (["roll"] if t.wrist_roll else [])
    return [s + "_" + k for s in SIDES for k in names + ["rq_right_driver_joint"]]


class SensorEnv(gym.Wrapper):
    """Policies see no object states, contact audit or material parameters.

    A privileged evaluator may still read info. FT signals are simulated raw
    local forces and torques with no bias, calibration noise or time delay.
    """

    def __init__(self, task=None, size=256, head=None, images=True, **kwargs):
        env = PackingEnv(task=task, **kwargs)
        if head is None:
            head = "registered" if env.task.paired_camera else "calibrated"
        if (
            env.task.hand != "2f85"
            or head not in ("calibrated", "expert", "registered")
            or not 32 <= size <= 720
            or (head == "registered" and not env.task.paired_camera)
        ):
            raise ValueError("2F-85, supported head camera and size 32..720 required")
        super().__init__(env)
        self.side = size
        self.images = images
        self.head = head
        self.cameras = None
        self._model = None
        n = env.action_space.shape[0]
        items = {
            "proprio": spaces.Box(-np.inf, np.inf, (n * 3 + 12,), dtype=np.float32)
        }
        if images:
            for k in ("head", "left", "right"):
                items[k] = spaces.Box(0, 255, (size, size, 3), dtype=np.uint8)
        self.observation_space = spaces.Dict(items)

    def read(self):
        d = self.env.data
        joints = [d.joint(name) for name in proprio_joints(self.env.task)]
        x = np.concatenate(
            [*(q.qpos for q in joints), *(q.qvel for q in joints), d.ctrl, d.sensordata]
        ).astype("f")
        y = {"proprio": x}
        if self.images:
            if self.env.model is not self._model:
                if self.cameras is not None:
                    self.cameras.close()
                self._model = self.env.model
                self.cameras = CameraBank(self._model, self.side)
            for name, cam in (
                ("head", self.head),
                ("left", "left_camera"),
                ("right", "right_camera"),
            ):
                y[name] = self.cameras.capture(d, cam)
        return y

    def reset(self, *, seed=None, options=None):
        _, info = self.env.reset(seed=seed, options=options)
        return self.read(), info

    def step(self, action):
        _, reward, term, trunc, info = self.env.step(action)
        return self.read(), reward, term, trunc, info

    def close(self):
        if self.cameras is not None:
            self.cameras.close()
            self.cameras = None
            self._model = None
        self.env.close()

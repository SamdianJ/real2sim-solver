"""Task identities, control clock, geometric definitions and the fitted robot baseline.

All coordinates are in metres. The controller sets the TCP and half-opening of
each robot. The object state is never an input to the demonstration controller.
"""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Task:
    key: str
    env: str
    title: str
    episode: int
    first: int
    last: int
    frame_events: tuple

    @property
    def length(self):
        return self.last - self.first


TASKS = {
    t.key: t
    for t in [
        Task(
            "C18",
            "EgoLidTransfer-v0",
            "Lift and set aside a clear lid",
            10,
            399,
            519,
            (446,),
        ),
        Task("C19", "EgoTapePeel-v0", "Peel a paper seal", 30, 307, 550, (345,)),
        Task(
            "C20",
            "EgoParcelExtract-v0",
            "Extract a wrapped parcel",
            32,
            1938,
            2154,
            (2030,),
        ),
        Task(
            "C21",
            "EgoSprayTrigger-v0",
            "Cycle a spray trigger",
            50,
            437,
            614,
            (484, 517, 551, 589),
        ),
        Task("C22", "EgoFlipCap-v0", "Open a hinged cap", 65, 280, 403, (355,)),
    ]
}
FPS = 30
RATE = 1200
JAW_MAX = 0.0475
LID_GOAL = np.array([0.078, -0.016])
PACK_GOAL = np.array([0.036, -0.200])
CAP_Z = 0.189
HINGE_Y = 0.020
RIM = 0.096
TILE = 0.020
BONDS = 9
LOOSE = 2
TAPE_Z = 0.105
RUPTURE = 0.0025
TOUCH = 0.025
SAFE_FORCE = 40.0
SAFE_OVERLAP = 0.003
HOLD = 6
TOOL_REACH = 0.1376
CONTROL_MIN = np.array([-0.36, -0.38, 0.001, 0.00015])
CONTROL_MAX = np.array([0.36, 0.28, 0.44, JAW_MAX])


def interp(key, f):
    from scipy.interpolate import PchipInterpolator

    a = np.asarray(key, dtype=float)
    return PchipInterpolator(a[:, 0], a[:, 1:], axis=0)(np.clip(f, a[0, 0], a[-1, 0]))


def demo(key):
    """Native time, one sample for reset and one per control interval."""
    t = TASKS[key]
    f = np.arange(t.first, t.last + 1, dtype=float)
    if key == "C18":
        # The left tool supports a free vessel, moving left as the cover comes off.
        right = interp(
            [
                [399, 0.019, -0.007, 0.098, 0.044],
                [416, 0, 0, 0.065, 0.038],
                [427, 0, 0, 0.064, 0.0295],
                [440, 0, 0, 0.064, 0.0293],
                [446, 0.002, 0, 0.079, 0.0293],
                [452, 0.038, 0.009, 0.124, 0.0293],
                [462, 0.076, 0.002, 0.072, 0.0293],
                [475, 0.078, -0.016, 0.013, 0.0293],
                [480, 0.078, -0.016, 0.012, 0.0295],
                [487, 0.078, -0.016, 0.012, 0.041],
                [497, 0.080, -0.017, 0.035, 0.044],
                [519, 0.010, 0.008, 0.135, 0.044],
            ],
            f,
        )
        left = interp(
            [
                [399, 0, 0, 0.027, 0.029],
                [406, 0, 0, 0.027, 0.025],
                [443, 0, 0, 0.027, 0.025],
                [463, -0.052, -0.006, 0.027, 0.025],
                [498, -0.052, -0.006, 0.027, 0.025],
                [519, -0.038, 0.005, 0.027, 0.025],
            ],
            f,
        )
        return np.hstack([right, left])
    if key == "C19":
        return interp(
            [
                [307, 0.136, 0, 0.105, 0.023],
                [313, 0.121, 0, 0.104, 0.013],
                [321, 0.120, 0, 0.101, 0.0002],
                [337, 0.120, 0, 0.106, 0.0002],
                [350, 0.115, 0, 0.126, 0.0002],
                [361, 0.109, 0, 0.145, 0.0002],
                [376, 0.087, 0, 0.164, 0.0002],
                [401, 0.054, 0, 0.186, 0.0002],
                [418, 0.048, 0, 0.195, 0.0002],
                [439, 0.067, 0, 0.184, 0.0002],
                [455, 0.045, 0, 0.200, 0.0002],
                [469, 0.018, 0, 0.228, 0.0002],
                [495, 0.041, 0, 0.208, 0.0002],
                [526, 0.000, 0, 0.245, 0.0002],
                [550, -0.033, 0, 0.275, 0.0002],
            ],
            f,
        )
    if key == "C20":
        return interp(
            [
                [1938, 0.163, 0.014, 0.163, 0.044],
                [1954, 0.036, 0.005, 0.158, 0.0465],
                [1963, 0.007, 0, 0.112, 0.0465],
                [1979, 0.002, 0, 0.042, 0.0465],
                [1988, 0.002, 0, 0.041, 0.043],
                [1998, 0.002, 0, 0.041, 0.033],
                [2010, 0.002, 0, 0.041, 0.033],
                [2017, 0.002, 0, 0.063, 0.033],
                [2029, 0.001, -0.002, 0.147, 0.033],
                [2038, 0.002, -0.027, 0.184, 0.033],
                [2048, 0.020, -0.107, 0.196, 0.033],
                [2058, 0.038, -0.186, 0.153, 0.033],
                [2072, 0.038, -0.200, 0.056, 0.033],
                [2086, 0.038, -0.200, 0.037, 0.033],
                [2094, 0.038, -0.200, 0.037, 0.033],
                [2105, 0.038, -0.200, 0.037, 0.046],
                [2114, 0.052, -0.195, 0.091, 0.046],
                [2134, 0.151, -0.150, 0.135, 0.046],
                [2154, 0.186, -0.188, 0.103, 0.044],
            ],
            f,
        )
    if key == "C21":
        starts = [467, 501, 535, 571]
        ends = [497, 530, 566, 604]
        rows = [[437, -0.012, 0.001, 0.167, 0.044], [461, -0.012, 0.001, 0.167, 0.042]]
        for a, p, b in zip(starts, t.frame_events, ends):
            rows += [
                [a, -0.011, 0, 0.167, 0.036],
                [p - 5, -0.005, 0, 0.167, 0.0275],
                [p, -0.0040, 0, 0.167, 0.0245],
                [b, -0.011, 0, 0.167, 0.037],
            ]
        rows.append([614, -0.011, 0, 0.167, 0.042])
        return interp(rows, f)
    if key == "C22":
        # Finger 1 hooks under the exposed edge. The second stays on the approach side.
        rows = [
            [280, 0.090, -0.074, 0.209, 0.018],
            [303, 0.037, -0.061, 0.177, 0.018],
            [322, 0.009, -0.051, 0.175, 0.018],
            [335, 0.009, -0.046, 0.177, 0.018],
        ]
        for i, a in [
            (341, 0),
            (345, 8),
            (350, 25),
            (356, 55),
            (361, 90),
            (366, 111),
            (370, 116),
        ]:
            u = np.deg2rad(a)
            rows.append(
                [
                    i,
                    0.009,
                    HINGE_Y - 0.043 * np.cos(u) - 0.010 * np.sin(u) - 0.018,
                    CAP_Z + 0.043 * np.sin(u) - 0.010 * np.cos(u),
                    0.018,
                ]
            )
        rows.extend(
            [
                [376, 0.049, 0.001, 0.237, 0.018],
                [385, 0.064, -0.019, 0.258, 0.018],
                [403, 0.133, -0.061, 0.226, 0.018],
            ]
        )
        return interp(rows, f)
    raise KeyError(key)

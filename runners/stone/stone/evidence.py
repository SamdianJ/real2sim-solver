"""Per-mode target carton and unmodified contact-loss measurement."""

import numpy as np

EVENTS = {"tip": (0, 514), "bridge": (6, 2437), "drop": (7, 1533)}


def loss(tr, mode):
    """First break of all right-hand contact after established bilateral loading."""
    box, _frame = EVENTS[mode]
    strong = (tr["normal_N"][:, 1, :, box].min(axis=1) > 0.2) & (tr["index"] == box)
    if mode != "bridge":
        strong &= tr["carried"][:, box]
    loaded = np.flatnonzero(strong)
    if not len(loaded):
        raise ValueError("no paired loading")
    idx = np.flatnonzero((np.arange(len(strong)) > loaded[0]) & ~tr["touch"][:, box, 1])
    if not len(idx):
        raise ValueError("right hand never cleared the object")
    return int(idx[0])

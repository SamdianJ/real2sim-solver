"""Wrist-image measurements used by the opening policy."""

import numpy as np


def widths(rgb, side, threshold=28, offset=0):
    """RGB, input optionally batched. Left wrist only mirrored for the metric."""
    r, g, b = np.moveaxis(np.asarray(rgb, dtype=np.int16), -1, 0)
    m = (b > r + threshold) & (b > g + 0.4 * threshold) & (b > 60)
    if side == "left":
        m = m[..., ::-1]
    long = np.median(m[..., 8:96, 45 + offset : 111 + offset].sum(axis=-2), axis=-1)
    short = np.median(
        m[..., 102 + offset : 138 + offset, 124:211].sum(axis=-1), axis=-1
    )
    return long, short


def events(signal, first, fps, threshold=0.2):
    idx = []
    n = int(np.ceil(0.12 * fps))
    baselines = []
    for channel in signal:
        baseline = float(np.median(channel[:5]))
        if baseline <= 0:
            raise ValueError("invisible surface at reference")
        baselines.append(baseline)
        low = channel <= baseline * threshold
        ids = np.flatnonzero(
            np.convolve(low.astype(int), np.ones(n, int), mode="valid") == n
        )
        if not len(ids):
            return None
        idx.append(int(ids[0]))
    a, b = idx
    return {
        "long_first": first + a,
        "short_first": first + b,
        "lag_s": (b - a) / fps,
        "initial_long_px": baselines[0],
        "initial_short_px": baselines[1],
        "short_at_long_px": float(signal[1][a]),
        "remaining_short_fraction": float(signal[1][a] / baselines[1]),
    }

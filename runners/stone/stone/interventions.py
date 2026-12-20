"""Command-only counterfactuals. Labels select control intervals, never body states."""

import numpy as np

CONTACT = {"success": 7, "tip": 0, "bridge": 6, "drop": 7}


def alternatives(mode, tr):
    """Return lists of normalized actions, one command per row (no reset)."""
    raw = tr["action"][1:]
    phase = tr["phase"][1:]
    box = tr["index"][1:]

    def mask(s):
        return (phase == s) & (box == CONTACT[mode])

    def scale(s, c, r, name):
        a = raw.copy()
        a[np.ix_(mask(s), c)] *= r
        return name, a

    if mode == "tip":
        # Hold the pre-push pose. Lift/release still occurs on the original schedule.
        for r in (0.0, 0.5, 0.8):
            yield scale("push", [7, 8, 9, 10, 11, 13], r, f"stroke_{round(100 * r)}pct")
        yield scale("push", [7, 8], 0.0, "without_xy")
        yield scale("approach tray", [10], 0.20, "reduce_yaw")
        yield scale("skew", [9], 0.60, "higher_entry")
    elif mode == "bridge":
        for r in (0.15, 0.6, 0.85, 0.95):
            yield scale("turn out", [7], r, f"x_{round(100 * r)}pct")
        # Alternative pick: raise vertically before retreating, without
        # changing the location, depth or normal command of the initial pinch.
        a = raw.copy()
        j = np.flatnonzero(mask("turn out"))[0]
        a[j:, 7:] = 0.0
        a[j : j + 25, 9] = 0.22
        yield "vertical_pick", a
        a = raw.copy()
        a[j:, 7:] = 0.0
        yield "hold_pinch", a
    elif mode == "drop":
        for mm in (70, 68, 66, 64, 60):
            yield scale("squeeze", [12], (78 - mm) / 7.0, f"grip_{mm}mm")
        for r in (0.0, 0.5):
            yield scale("turn out", [11], r, f"pitch_{round(100 * r)}pct")
        yield scale("turn out", [8], 0.25, "slower_forward")
    else:
        # Leave the hands clear after unloading. Same time budget as the teacher.
        for name, s in (("no_final_squeeze", "outside"), ("no_straightening", "press")):
            a = raw.copy()
            j = np.flatnonzero(mask(s))[0]
            a[j:] = 0.0
            # Retreat from the left panel, then raise both wrists clear of the load.
            a[j : j + 32, 0] = -0.12
            a[j + 32 : j + 64, 2] = 0.18
            if s == "outside":
                a[j : j + 32, 7] = 0.12
            yield name, a
        a = raw.copy()
        a[mask("widen") | mask("trim opening"), :7] = 0.0
        yield "no_widen", a

"""Recompute full-episode parallel throughput. No CUDA dependency.

Only scheduling options may differ across the two sides of a speed
comparison. A numerical correction, a shared GPU, missing contact telemetry,
a failed task, or a partial round disqualifies the comparison. The raw
rates and all outcomes still appear in the archive.
"""

from itertools import combinations
from statistics import median

SCHEDULING = frozenset(("ccd_threads", "scheduled", "grouped_pairs"))
# The single-world ablation holds the entire collision and integration
# path fixed. Only the MuJoCo constraint solver and Jacobian code differ.
LINEAR = frozenset(
    (
        "components",
        "schur",
        "core",
        "inplace",
        "panels",
        "tiled",
        "symbolic",
        "assembly",
        "baked",
        "final_direction",
    )
)
MATCHED = (
    "gpu",
    "driver",
    "versions",
    "modes",
    "worlds",
    "evaluator",
    "carton_history",
    "control_steps",
    "substeps_per_world",
    "control_hz",
    "dt_ms",
    "cuda_dt_s",
    "scene_sha256",
    "initial_sha256",
    "action_sha256",
    "transitions",
)


def batch_pairs(records):
    """Describe every within-group pair, including the reasons for rejection.

    Call after individual traces have been checked against the archive.
    No mixing of groups. For each group the first sweep defines the reference
    order, followed by the reverse order. Include any additional repetitions.
    """
    return _pairs(records, SCHEDULING)


def _pairs(records, allowed):
    result = []
    for group in dict.fromkeys(v["group"] for v in records):
        runs = [r for r in records if r["group"] == group]
        names = list(dict.fromkeys(r["preset"] for r in runs))
        order = names + names[::-1]
        balanced = bool(
            len(runs) % len(order) == 0
            and [r["preset"] for r in runs] == order * (len(runs) // len(order))
            and [r["repeat"] for r in runs] == list(range(1, len(runs) + 1))
        )
        for base, candidate in combinations(names, 2):
            ab = [r for r in runs if r["preset"] in (base, candidate)]
            reasons = []
            if not balanced:
                reasons.append("order")
            if any(k not in r or r[k] != ab[0].get(k) for r in ab for k in MATCHED):
                reasons.append("input")
            if (
                len(
                    {
                        (r.get("support_steps", 0), r.get("support_capture", False))
                        for r in ab
                    }
                )
                != 1
            ):
                reasons.append("support_logging")
            if any(r["shared_gpu"] is not False for r in ab):
                reasons.append("shared")
            if any(r["valid_worlds"] != r["worlds"] for r in ab):
                reasons.append("invalid")
            if any(r["passed_worlds"] != r["worlds"] for r in ab):
                reasons.append("task")
            if any(
                not r.get("carton_history") or r.get("zero_normal_rows") is None
                for r in ab
            ):
                reasons.append("missing_contacts")
            if any(r.get("zero_normal_rows", 0) for r in ab):
                reasons.append("zero_normal")
            settings = [r.get("settings", {}) for r in ab]
            by_preset = {r["preset"]: r.get("settings") for r in ab}
            diff = sorted(
                k
                for k in set().union(*settings)
                if any(v.get(k) != settings[0].get(k) for v in settings[1:])
            )
            if (
                not all(settings)
                or set(diff) - allowed
                or any(r.get("settings") != by_preset[r["preset"]] for r in ab)
            ):
                reasons.append("settings")
            a, b = (
                median(r["transitions_per_second"] for r in ab if r["preset"] == name)
                for name in (base, candidate)
            )
            result.append(
                {
                    "group": group,
                    "baseline": base,
                    "candidate": candidate,
                    "changed_settings": diff,
                    "keys": [r["period_key"] for r in ab],
                    "baseline_per_s": a,
                    "candidate_per_s": b,
                    "rejected_by": reasons,
                    "speedup": None if reasons else b / a,
                }
            )
    return result


def solver_pairs(records):
    """Require the prescribed solver-only ablation in both orders.

    The stock control still has the same contact corrections. This is
    distinct from the end-to-end, native collision optimizer benchmark.
    """
    results = []
    for group in dict.fromkeys(r["group"] for r in records):
        runs = [r for r in records if r["group"] == group]
        name = runs[1]["preset"] if len(runs) > 1 else None
        if (
            len(runs) != 4
            or name
            not in ("convex", "checked", "precise", "sat", "sat_axis", "sat_bidir")
            or [r["preset"] for r in runs]
            != [name + "_stock", name, name, name + "_stock"]
            or any(r["worlds"] != 1 or r["modes"] != ["paced"] for r in runs)
        ):
            raise ValueError("incomplete solver ablation")
        base, candidate = [r["settings"] for r in runs[:2]]
        flags = [
            "condition_frames",
            "retry_epa",
            "multi_axis",
            "complete_frames",
            "hull_frames",
            "orient_frames",
            "overlap_constraints",
            "prepare_mass",
        ]
        if (
            any(base.get(k) is not True for k in flags)
            or any(
                r["settings"].get("mesh_depth", False) is not (name != "convex")
                or r["settings"].get("submicron", False)
                is not (name in ("precise", "sat", "sat_axis", "sat_bidir"))
                or r["settings"].get("full_sat", False) is not name.startswith("sat")
                or r["settings"].get("axis_retry", False)
                is not (name in ("sat_axis", "sat_bidir"))
                or r["settings"].get("bidirectional", False)
                is not (name == "sat_bidir")
                for r in runs
            )
            or any(base.get(k) is not (k == "final_direction") for k in LINEAR)
            or any(candidate.get(k) is not (k != "final_direction") for k in LINEAR)
            or any(r["mapping"] != runs[0]["mapping"] for r in runs)
        ):
            raise ValueError("mismatched solver ablation")
        # Apply the same task, hardware, history and zero-normal checks
        # as the multi-world speed gate, with a different set of allowed
        # changes. Preserve every rejection and do not mix groups.
        (item,) = _pairs(runs, LINEAR)
        if set(item["changed_settings"]) != LINEAR:
            raise ValueError("non-solver change in ablation")
        results.append(item)
    return results

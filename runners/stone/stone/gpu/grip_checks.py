"""Independent geometry and force checks on pre-integration grip incidents.

The tape contains full-scene geometry IDs even on the visual-discard path.
Reconstruct poses only for diagnosis, never for stepping or task scoring.
In particular, an interruption is not a failed delivery if a subsequent
controlled grasp and handoff qualify under the original rules.
"""

from functools import lru_cache
from hashlib import sha256

import mujoco as mj
import numpy as np

from ..config import ROOT
from .verify_frames import cpu_pair, neighbors, separating_axis, support_errors


@lru_cache(maxsize=1)
def _model():
    return mj.MjModel.from_xml_path(str(ROOT / "scenes/gusset/full.xml"))


def _pad(m, d, rows, name, box):
    pad = m.geom(name).id
    parts = []
    load = np.zeros(3)
    strength = 0.0
    for suffix in ("", "_top", "_minus", "_plus", "_base_minus", "_base_plus"):
        g = m.geom(f"box{box}{suffix}").id
        direct = (rows[:, 0] == pad) & (rows[:, 1] == g)
        reverse = (rows[:, 0] == g) & (rows[:, 1] == pad)
        pair = rows[direct | reverse]
        distance = mj.mj_geomDistance(m, d, pad, g, 0.005, None)
        if not len(pair) and distance >= -1e-6:
            continue
        gap, normal = separating_axis(m, d, pad, g)
        axes = pair[:, 7:10] * np.where(pair[:, 0:1] == pad, 1.0, -1.0)
        dot = axes @ normal
        load += (axes * pair[:, 4:5]).sum(axis=0)
        strength += pair[:, 4].sum()
        # SAT and geomDistance must both confirm an actual intersection.
        # Never infer missed contact from the grip predicate alone.
        deep = max(distance, gap) < -1e-6 and abs(gap - distance) < 2e-6
        if not len(pair):
            kind = "missing" if deep else "uncertain"
        elif (axes == 0).all(axis=1).any():
            kind = "zero"
        elif deep and dot.min() < -0.99:
            kind = "reversed"
        else:
            kind = "present"
        parts.append(
            {
                "geoms": [pad, g],
                "names": [name, m.geom(g).name],
                "cpu_gap_m": distance,
                "sat_gap_m": gap,
                "sat_direction": normal.tolist(),
                "recorded_gap_m": pair[:, 2].tolist(),
                "recorded_dot": dot.tolist(),
                "force_N": pair[:, 4].sum(),
                "kind": kind,
            }
        )
    return parts, strength, load


def inspect(incidents, pose, count, contact):
    if not incidents:
        return []
    m = _model()
    d = mj.MjData(m)
    checks = []
    for entry in incidents:
        record = entry["record"]
        q = pose[record]
        d.qpos[:] = q[:289]
        mj.mj_normalizeQuat(m, d.qpos)
        mj.mj_fwdPosition(m, d)
        deviation = float(abs(d.xpos.ravel() - q[413:]).max())
        if not deviation < 2e-6:
            raise ValueError("grip pose disagrees with pre-step body positions")
        rows = contact[record, : count[record]].astype(float)
        side = ("left", "right")[entry["hand"]]
        box = entry["carton"]
        pads = [_pad(m, d, rows, side + k, box) for k in ("_minus_pad", "_plus_pad")]
        np.testing.assert_allclose(
            [x[1] for x in pads], entry["pad_N"], atol=1e-7, rtol=1e-8
        )
        np.testing.assert_allclose(
            pads[0][2] @ pads[1][2], entry["dot_N2"], atol=1e-7, rtol=1e-8
        )
        checks.append(
            {
                "record": record,
                "pose_max_m": deviation,
                "pairs": pads[0][0] + pads[1][0],
            }
        )
    return checks


def _status(pair, poses):
    direction = np.asarray(pair["sat_direction"])
    if not len(poses):
        return "missing"
    axes = poses[:, 4:7]
    if (axes == 0).all(axis=1).any():
        return "zero"
    if (axes @ direction).min() < -0.99:
        return "reversed"
    return "present"


def pair_check(m, d, q, g, h, pair, before, after):
    gap, normal, cpu = cpu_pair(m, d, q, g, h)
    np.testing.assert_allclose(
        [gap, cpu], [pair["sat_gap_m"], pair["cpu_gap_m"]], atol=1e-10
    )
    np.testing.assert_allclose(normal, pair["sat_direction"], atol=1e-8)
    aligned = False
    plane, surface = support_errors(m, d, g, h, after, normal)
    native_plane, previous = support_errors(m, d, g, h, before, normal)
    if len(after):
        aligned = bool(
            (after[:, 4:7] @ normal).min() > 0.99
            and abs(after[:, 3].min() - gap) < 2e-6
            and max(gap, cpu) < 0
            and plane < 2e-6
            and surface is not None
            and surface < 2e-6
        )
    return {
        "geoms": pair["geoms"],
        "kind": pair["kind"],
        "native_kind": _status(pair, before),
        "native": before.tolist(),
        "result": after.tolist(),
        "aligned": aligned,
        "midplane_error_m": plane,
        "native_midplane_error_m": native_plane,
        "surface_error_m": surface,
        "native_surface_error_m": previous,
    }


def verify_replays(data, arrays):
    """Bind CUDA geometry tests, including unsuccessful ones, to the raw tape."""
    for group in data.get("grip_replays", []):
        if (
            group["versions"]["runtime"] != "4.1.0"
            or group["versions"]["mjwarp"] != "4.1.0"
        ):
            raise ValueError("unexpected grip replay versions")
        sources = group["sources"]
        batch = {r["period_key"]: r for r in data["batched"] if r.get("carton_history")}
        if (
            not sources
            or set(sources) - set(batch)
            or len(set(sources)) != len(sources)
        ):
            raise ValueError("unknown grip source")
        m = _model()
        d = mj.MjData(m)
        records = iter(group["cases"])
        for key in sources:
            row = batch[key]
            poses = arrays[key + "_grip_pose"]
            for loss, condition in zip(
                row["grip_losses"], row["grip_geometry"], strict=True
            ):
                case = next(records, None)
                q = poses[loss["record"], :289]
                if (
                    case is None
                    or key != case["source"]
                    or sha256(q.tobytes()).hexdigest() != case["qpos_sha256"]
                    or any(
                        case[f] != loss[f]
                        for f in ("record", "world", "carton", "time_s")
                    )
                    or case["native_rows"]
                    != case["retained_rows"]
                    + sum(x["before"] for x in case["replaced_pairs"])
                    or case["result_rows"]
                    != case["retained_rows"]
                    + sum(x["after"] for x in case["replaced_pairs"])
                    + sum(len(x["depths_m"]) for x in case["additional_pairs"])
                    or not 0 <= case["changed"] <= case["retained_rows"]
                ):
                    raise ValueError("unbound grip replay")
                changed = {tuple(x["geoms"]): x for x in case["replaced_pairs"]}
                if len(changed) != len(case["replaced_pairs"]):
                    raise ValueError("repeated replacement")
                added = {tuple(x["geoms"]): x for x in case["additional_pairs"]}
                for sample, pair in zip(case["pairs"], condition["pairs"], strict=True):
                    native, actual = (
                        np.asarray(sample[k], float).reshape(-1, 13)
                        for k in ("native", "result")
                    )
                    if not np.isfinite(native).all() or not np.isfinite(actual).all():
                        raise ValueError("nonfinite replay")
                    check = pair_check(m, d, q, *pair["geoms"], pair, native, actual)
                    for f in ("geoms", "native_kind", "kind", "aligned"):
                        if sample[f] != check[f]:
                            raise ValueError(f"invalid grip {f}")
                    for f in (
                        "midplane_error_m",
                        "native_midplane_error_m",
                        "surface_error_m",
                        "native_surface_error_m",
                    ):
                        if check[f] is None:
                            if sample[f] is not None:
                                raise ValueError("undefined witness")
                        else:
                            np.testing.assert_allclose(sample[f], check[f], atol=1e-10)
                    key_pair = tuple(pair["names"])
                    if key_pair in changed:
                        witness = changed[key_pair]
                        if (
                            check["native_kind"] != "reversed"
                            or not check["aligned"]
                            or witness["before"] != len(native)
                            or witness["after"] != len(actual)
                            or witness["world"] != 0
                        ):
                            raise ValueError("invalid witness replacement")
                        axis = np.asarray(pair["sat_direction"])
                        np.testing.assert_allclose(
                            [
                                witness[k]
                                for k in (
                                    "sat_gap_m",
                                    "cpu_gap_m",
                                    "max_dot_before",
                                    "min_dot_after",
                                    "midplane_error_m",
                                    "surface_error_m",
                                )
                            ],
                            [
                                pair["sat_gap_m"],
                                pair["cpu_gap_m"],
                                (native[:, 4:7] @ axis).max(),
                                (actual[:, 4:7] @ axis).min(),
                                check["midplane_error_m"],
                                check["surface_error_m"],
                            ],
                            atol=1e-10,
                        )
                    elif len(native):
                        np.testing.assert_array_equal(native[:, :4], actual[:, :4])
                        if check["native_kind"] != "zero":
                            np.testing.assert_array_equal(native, actual)
                    elif len(actual):
                        if key_pair not in added or not check["aligned"]:
                            raise ValueError("unconfirmed grip contact")
                        np.testing.assert_array_equal(
                            added[key_pair]["depths_m"], actual[:, 3]
                        )
                    targets = sample.get("controls", [])
                    expected = group["controls"] and pair["kind"] in (
                        "missing",
                        "zero",
                        "reversed",
                    )
                    if [v["target_um"] for v in targets] != (
                        [-128, -64, -16, -4, -1, 1, 4, 16, 64, 128] if expected else []
                    ):
                        raise ValueError("translation controls missing")
                    if not targets:
                        continue
                    g, h = pair["geoms"]
                    shifts = neighbors(
                        m,
                        q.astype(float),
                        h,
                        np.asarray(pair["sat_direction"]),
                        pair["sat_gap_m"],
                    )
                    for ctrl, (um, shifted) in zip(targets, shifts, strict=True):
                        t = ctrl["target_um"]
                        expected_gap, _, expected_distance = cpu_pair(
                            m, d, shifted, g, h
                        )
                        np.testing.assert_allclose(
                            (t, ctrl["gap_m"], ctrl["distance_m"]),
                            (um, expected_gap, expected_distance),
                            atol=1e-10,
                            rtol=0,
                        )
                        passed = (
                            t * ctrl["gap_m"] > 0
                            and t * ctrl["distance_m"] > 0
                            and bool(ctrl["result"]) == (t < 0)
                            and (ctrl["dot"] is None or ctrl["dot"] > 0.99)
                        )
                        if passed != ctrl["passed"] or (ctrl["dot"] is None) != (
                            ctrl["result"] == 0
                        ):
                            raise ValueError("incorrect signed control outcome")
        if next(records, None) is not None:
            raise ValueError("additional unbound grip tests")

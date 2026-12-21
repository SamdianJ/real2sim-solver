"""Optional export from the original EgoPair 4.1 archive, not a standalone runner."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

import numpy as np


def sha(data):
    return hashlib.sha256(data).hexdigest()


def export(root, out):
    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    def write(name, doc):
        (out / name).write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n",
                                encoding="utf-8", newline="\n")

    out.mkdir(exist_ok=True, parents=True)
    arm = "arm_records/cups/"
    protocol = read("evidence/cups/protocol.json")
    for name, digest in protocol["sha256"].items():
        if sha((root / name).read_bytes()) != digest:
            raise ValueError("Changed input: " + name)
    for name in ["evidence/cups/protocol.json", "inputs/cups/source.json", arm + "audit.json"]:
        shutil.copyfile(root / name, out / Path(name).name)
    extra = ["evidence/cups/protocol.json", "experiment/gym.json", "experiment/perturbation.json",
             "experiment/cups_failure.npz", "cases/C17/case.en.json", "cases/C17/REPORT.en.md",
             "src/verify_env.py", "src/scene.py", "NOTICE.md", arm + "halfstep.npz", arm + "nocontact.npz"]
    write("inputs.json", {k: sha((root / k).read_bytes()) for k in extra})
    with (root / "experiment/perturbation.csv").open(encoding="utf-8", newline="") as src:
        rows = list(csv.reader(src))
    with (out / "perturbation.csv").open("w", encoding="utf-8", newline="") as dst:
        csv.writer(dst, lineterminator="\n").writerows([rows[0]] + [r for r in rows[1:] if r[0] == "cups"])

    scene = ET.parse(root / "scenes/cups_arms.xml")
    camera = read("inputs/cups/camera.json")
    geoms = ["cup1_wall00", "cup1_bottom", "rh_ffdistal_collision_1", "mat", "desk", "bottle_0"]
    write("model.json", {
        "option": scene.find("option").attrib,
        "cup_initial_m": [scene.find(f".//body[@name='cup{i}']").get("pos") for i in (1, 2)],
        "cup_inertial": scene.find(".//body[@name='cup1']/inertial").attrib,
        "wall_count": [len([g for g in scene.iter("geom") if g.get("name", "").startswith(f"cup{i}_wall")])
                       for i in (1, 2)],
        "sample_geoms": [scene.find(f".//geom[@name='{g}']").attrib for g in geoms],
        "start": scene.find("keyframe/key").attrib,
        "position_actuators": [a.attrib for a in scene.find("actuator")],
        "rim_radius_base_radius_height_m": camera["dimensions"],
        "start_then_goal_xy_m": camera["landmarks"],
    })

    # Re-integrate the archive using its own instrumented arm driver. No source file is changed.
    sys.path.insert(0, str(root / "src"))
    import capture
    import verify_env
    import robust

    if capture.ROOT.resolve() != root or capture.version() != "4.1.0":
        raise ValueError("Unexpected archive or engine")
    plan = np.load(root / arm / "plan.npz")["target"]
    archived = np.load(root / arm / "physics.npz")
    full = np.load(root / arm / "full.npz")
    info = {}
    for name, hz in [("full", 1200), ("halfstep", 2400), ("nocontact", 1200)]:
        model = capture.get_model("cups", "arms", hz, name == "nocontact")
        cmd = capture.controls(model, plan, "arms")
        if hz == 1200:
            np.testing.assert_array_equal(cmd, archived["ctrl"])
        y, log, counters = capture.instrument("cups", model, plan, cmd, full=False)
        ref = np.load(root / arm / f"{name}.npz")
        diff = {k: float(np.abs(y[k] - ref[k]).max()) for k in ["qpos", "qvel", "time", "peak"]}
        if diff["qpos"] >= 1e-6:
            raise ValueError(name)
        info[name] = {
            "steps": len(cmd), "rate_hz": hz, "step_warnings": counters["step_warnings"],
            "ctrl_sha256_le_f64_row_major": sha(cmd.astype("<f8").tobytes()),
            "max_absolute_frame_delta": diff,
        }
        if name == "full":
            info[name].update(
                limit_checks={
                    "joint_position_outside_range": violations(log["qpos_after"][:, :56], model.jnt_range[:56]),
                    "control_outside_range": violations(cmd, model.actuator_ctrlrange),
                    "effort_outside_range": violations(log["actuator_force"], model.actuator_forcerange),
                },
                contact_counts=log["contacts"].sum(axis=0).tolist(),
            )
            np.testing.assert_array_equal(log["qpos_after"], archived["qpos_after"])
    failure = np.load(root / "experiment/cups_failure.npz")
    trial, observed = robust.Stress("cups").trial(812, "medium")
    np.testing.assert_array_equal(observed["qpos"], failure["qpos"])
    info["medium_812"] = {"max_absolute_frame_delta_qpos": 0.0, "success": trial["success"]}
    write("replay.json", info)

    gym = read("experiment/gym.json")
    gym["results"] = {"cups": gym["results"]["cups"]}
    if verify_env.test("cups") != gym["results"]["cups"]:
        raise ValueError("Gym checks differ from original")
    write("gym.json", gym)

    columns = ["run", "frame", "time_s", "peak_N", "right_max_pair_N"]
    columns += [f"c{i}_{field}" for i in (1, 2)
                for field in ["x_m", "y_m", "clearance_mm", "tilt_deg", "thumb_N", "index_N"]]
    with (out / "trace.csv").open("w", encoding="utf-8", newline="") as dst:
        writer = csv.writer(dst, lineterminator="\n")
        writer.writerow(columns)
        for name in ["full", "halfstep", "nocontact", "medium_812"]:
            y = failure if name == "medium_812" else np.load(root / arm / f"{name}.npz")
            x, rot, tilt, _ = capture.body_state("cups", y)
            pair = y["pair"] if "pair" in y else y["digit_load"][:, :, :, :5, 0]
            clearance = x[:, :, 2] - camera["dimensions"][1] * np.sqrt((1 - rot[:, :, 2, 2]**2).clip(0, 1))
            for k, frame in enumerate(full["target_frame"]):
                values = [y["time"][k], y["peak"][k].max(), pair[k, :, 1].sum(0).max()]
                for j in (0, 1):
                    values.extend([*x[k, j, :2], 1e3 * clearance[k, j], np.degrees(tilt[k, j]),
                                   *pair[k, j, 1, :2]])
                writer.writerow([name, frame, *(f"{v:.12g}" for v in values)])


def violations(values, bounds):
    return int(((values < bounds[:, 0]) | (values > bounds[:, 1])).sum())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    export(args.archive.resolve(), args.destination.resolve())

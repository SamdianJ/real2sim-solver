"""Extract public, frame-rate measurements from a separate EgoPair-4.1 release."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
from xml.etree import ElementTree

import numpy as np

root, output = map(Path, sys.argv[1:3])
output.mkdir(exist_ok=False)
sys.path.insert(0, str(root / "src"))
from physics import body_state  # noqa: E402


def write(name, data):
    (output / name).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def sha(p):
    return hashlib.sha256((root / p).read_bytes()).hexdigest()


protocol = json.loads((root / "evidence/box/protocol.json").read_bytes())
assert all(sha(p) == expected for p, expected in protocol["sha256"].items())
for file in ("arm_records/box/audit.json", "inputs/box/source.json", "evidence/box/protocol.json"):
    shutil.copyfile(root / file, output / Path(file).name)
inputs = ["cases/C16/case.en.json", "cases/C16/REPORT.en.md", "src/verify_env.py",
          "experiment/box_failure.npz", "arm_records/box/halfstep.npz", "arm_records/box/nocontact.npz",
          "arm_records/box/frames.csv", "evidence/box/protocol.json"]
write("inputs.json", {k: sha(k) for k in inputs})
xml = ElementTree.parse(root / "scenes/box_arms.xml")
carton = xml.find(".//body[@name='parcel']")
obj = np.load(root / "inputs/box/object.npz")
write("model.json", {
    "option": xml.find("option").attrib,
    "parcel": carton.attrib, "inertial": carton.find("inertial").attrib,
    "collision": [xml.find(f".//geom[@name='{n}']").attrib for n in
                  ("box_shell", "mat", "lh_thdistal_collision_1")],
    "goal_xy_m_yaw_rad": np.median(obj["planar"][-20:], axis=0).tolist(),
    "actuator_limits_rad_Nm": [{k: e.attrib[k] for k in ("joint", "ctrlrange", "forcerange")}
                              for e in xml.find("actuator")],
})
with (root / "experiment/perturbation.csv").open(newline="") as source, \
        (output / "perturbation.csv").open("w", newline="") as out:
    rows = csv.reader(source)
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(next(rows))
    writer.writerows(r for r in rows if r[0] == "box")
with (output / "trace.csv").open("w", newline="") as out:
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["run", "frame", "time_s", "x_m", "y_m", "z_m", "yaw_deg", "tilt_deg",
                     "thumb_N", "other_three_N", "brace_N", "peak_N"])
    for tag in ("full", "halfstep", "nocontact", "medium813"):
        path = "experiment/box_failure.npz" if tag == "medium813" else f"arm_records/box/{tag}.npz"
        with np.load(root / path) as data:
            xyz, _, tilt, yaw = body_state("box", data)
            loads = data["pair"] if "pair" in data else data["digit_load"][:, :, :, :5, 0]
            for i, (time, pair, peak) in enumerate(zip(data["time"], loads[:, 0], data["peak"], strict=True)):
                writer.writerow([tag, i, time, *xyz[i, 0], np.degrees(yaw[i, 0]), np.degrees(tilt[i, 0]),
                                 pair[0, 0], sum(pair[0, 1:4]), sum(pair[1]), peak.max()])

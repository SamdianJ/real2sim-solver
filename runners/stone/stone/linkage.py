"""Dual Robotiq 2F-85 closed chains, adapted from the licensed Menagerie MJCF.

Use local +Z towards the wrist, X across the opening, and an empty pinch as TCP.
The only equalities are internal to each mechanism. See assets/robotiq_2f85/LICENSE.
"""

import xml.etree.ElementTree as ET
from copy import deepcopy
from math import atan, cos, degrees, sin
from pathlib import Path

import numpy as np

from .config import ROOT, SIDES
from .scene import AXES, HOME, LIMITS, fmt, fric, rect, sub

ORIGINAL = ROOT / "assets" / "robotiq_2f85"
MID_OPEN = 0.14247  # from mount flange to mid pad at zero angle
DRIVER = np.linspace(0.0, 0.78, 200)
BETA = 0.04 * DRIVER
GAPS = 0.002 * (
    13.2
    + 37.1 * np.cos(DRIVER)
    - 43.5 * np.sin(DRIVER)
    - 7.5 * np.cos(BETA)
    - 25.77 * np.sin(BETA)
)
ADVANCE = 0.001 * (
    37.1 * np.sin(DRIVER)
    + 43.5 * (np.cos(DRIVER) - 1)
    - 7.5 * np.sin(BETA)
    + 25.77 * (np.cos(BETA) - 1)
)
# Snapshot of wrist.validation() from the camera landmarks. Pixel origin at top left.
# cx,cy,fx,fy,y_mm,z_mm,pitch,roll. The base frame origin is 10.8 mm below mount.
WRIST_CAMERA = {
    "left": (129.641, 124.547, 98.051, 143.265, 90.203, 3.745, 0.356738, -0.011451),
    "right": (136.694, 124.437, 94.130, 134.155, 89.934, 5.077, 0.361907, 0.012809),
}


def targets(pose):
    """Convert commanded free pinch center to the actuator setpoints of the palm."""
    result = pose.copy()
    q = np.interp(pose[:, 5], GAPS[::-1], DRIVER[::-1])
    length = np.interp(q, DRIVER, ADVANCE)
    yaw, pitch = pose[:, 3], pose[:, 4]
    axis = np.stack(
        [np.cos(yaw) * np.sin(pitch), np.sin(yaw) * np.sin(pitch), np.cos(pitch)],
        axis=1,
    )
    if pose.shape[1] == 7:
        roll = pose[:, 6, None]
        axis = axis * np.cos(roll) + np.stack(
            [np.sin(yaw), -np.cos(yaw), np.zeros_like(yaw)], axis=1
        ) * np.sin(roll)
    result[:, :3] += length[:, None] * axis
    result[:, 5] = q
    if pose.shape[1] == 7:
        result = result[:, [0, 1, 2, 3, 4, 6, 5]]
    return result.ravel()


def install(root, asset, world, act, tendons, t, meshdir=None):
    original = ET.parse(ORIGINAL / "2f85.xml").getroot()
    root.find("compiler").set(
        "meshdir", str(Path(meshdir) if meshdir is not None else ORIGINAL / "assets")
    )
    # Preserve the upstream four bars, joint axes, masses, link meshes and spring preload.
    definitions = deepcopy(original.find("default/default"))
    # Joint stops transmit loads, including the one-sided coupler stop in a parallel pinch.
    for joint in definitions.findall(".//joint[@range]"):
        joint.set("solreflimit", fmt((t.solref, 1)))
        joint.set("solimplimit", "0.985 0.999 0.00025")
    root.find("default").append(definitions)
    for el in original.find("asset"):
        asset.append(deepcopy(el))
    contacts = sub(root, "contact")
    eq = sub(root, "equality")
    sensors = sub(root, "sensor")
    for side, home in zip(SIDES, HOME):
        wrist = sub(world, "body", name=side, pos=home[:3], gravcomp=1)
        sub(
            wrist,
            "inertial",
            pos=(0, 0, 0.173),
            mass=0.42,
            diaginertia=(0.00062, 0.00061, 0.0005),
        )
        for j, (label, axis) in enumerate(
            zip(AXES, [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, 1), (0, 1, 0)])
        ):
            key = f"{side}_{label}"
            sub(
                wrist,
                "joint",
                name=key,
                type="slide" if j < 3 else "hinge",
                axis=axis,
                range=LIMITS[j],
                ref=home[j],
                armature=0.12 if j < 3 else 0.015,
            )
            k, c, f = (16000, 294, 115) if j < 3 else (220, 4.5, 12)
            sub(
                act,
                "position",
                name=key,
                joint=key,
                kp=k,
                kv=c,
                ctrlrange=LIMITS[j],
                forcerange=(-f, f),
            )
        if t.wrist_roll:
            key = side + "_roll"
            sub(
                wrist,
                "joint",
                name=key,
                type="hinge",
                axis=(1, 0, 0),
                range=(-1.45, 1.45),
                armature=0.015,
            )
            sub(
                act,
                "position",
                name=key,
                joint=key,
                kp=220,
                kv=4.5,
                ctrlrange=(-1.45, 1.45),
                forcerange=(-12, 12),
            )
        sub(
            wrist,
            "geom",
            name=side + "_wrist",
            type="cylinder",
            size=(0.0375, 0.01875),
            pos=(0, 0, MID_OPEN + 0.01875),
            material="graphite",
        )
        sub(
            wrist,
            "geom",
            name=side + "_collar",
            type="cylinder",
            size=(0.037, 0.014),
            pos=(0, 0, MID_OPEN + 0.0515),
            material="silver",
        )
        _, _, _, fy, cy, cz, theta, _ = WRIST_CAMERA[side]
        cy, cz = 0.001 * cy, MID_OPEN - 0.0108 - 0.001 * cz
        rect(
            wrist,
            side + "_cam_case",
            (0.085, 0.024, 0.029),
            (0, cy, cz + 0.017),
            material="black",
            euler=(-theta, 0, 0),
        )
        rect(
            wrist,
            side + "_bracket",
            (0.016, 0.056, 0.006),
            (0, 0.060, MID_OPEN + 0.021),
            material="steel",
        )
        for j, z in enumerate((0.0015, 0.0355, 0.062)):
            sub(
                wrist,
                "geom",
                type="cylinder",
                name=side + f"_ring{j}",
                pos=(0, 0, MID_OPEN + z),
                size=(0.0377, 0.0014),
                material="steel",
                mass=0,
                contype=0,
                conaffinity=0,
                group=2,
            )
        sub(
            wrist,
            "geom",
            type="cylinder",
            name=side + "_plug",
            pos=(0, 0, MID_OPEN + 0.065),
            size=(0.024, 0.001),
            material="graphite",
            mass=0,
            contype=0,
            conaffinity=0,
            group=2,
        )
        for i in (-1, 1):
            sub(
                wrist,
                "geom",
                name=side + f"_lens{i}",
                type="cylinder",
                size=(0.008, 0.0012),
                pos=(i * 0.03, cy - 0.005, cz + 0.002),
                euler=(-theta, 0, 0),
                material="steel",
                contype=0,
                conaffinity=0,
                group=2,
            )
        sub(
            wrist,
            "camera",
            name=side + "_camera",
            pos=(0, cy, cz),
            xyaxes=(1, 0, 0, 0, cos(theta), -sin(theta)),
            fovy=degrees(2 * atan(128 / fy)),
        )
        sub(wrist, "site", name=side + "_tcp", size=0.002, rgba=(1, 0, 0, 0))
        prefix = side + "_rq_"

        def rename(node, prefix=prefix):
            for entry in node.iter():
                for attr in ("name", "body1", "body2", "joint", "joint1", "joint2"):
                    if attr in entry.attrib:
                        entry.set(attr, prefix + entry.get(attr))
            return node

        chain = rename(deepcopy(original.find("worldbody/body")))
        chain.set("pos", fmt((0, 0, MID_OPEN - 0.007)))
        chain.set("quat", "0 1 0 0")
        wrist.append(chain)
        for body in chain.iter("body"):
            body.set("gravcomp", "1")
            name = body.get("name")[len(prefix) :]
            for geom in body.findall("geom"):
                cls = geom.get("class")
                if cls == "collision":
                    geom.set(
                        "name",
                        side + "_palm" if name == "base" else prefix + name + "_hull",
                    )
                    geom.set("rgba", "0 0 0 0")
                    geom.set("friction", fmt(fric(0.38)))
                elif cls in ("pad_box1", "pad_box2"):
                    body.remove(geom)
            if name in ("right_pad", "left_pad"):
                label = "plus" if name == "right_pad" else "minus"
                rect(
                    body,
                    side + "_" + label + "_pad",
                    (t.pad_breadth, t.pad_t, t.pad_length),
                    (0, -0.0026, 0.01875),
                    priority=5,
                    friction=fric(t.pad_mu),
                    rgba="0 0 0 0",
                    group=3,
                    mass=0,
                )
        sub(
            chain,
            "site",
            name=side + "_sensor",
            pos=(0, 0, -0.007),
            rgba=(0, 0, 0, 0),
            size=0.002,
        )
        for meas in ("force", "torque"):
            sub(sensors, meas, name=side + "_" + meas, site=side + "_sensor")
        for pair in original.find("contact"):
            contacts.append(rename(deepcopy(pair)))
        for link in original.find("equality"):
            item = rename(deepcopy(link))
            item.set("solref", fmt((t.solref, 1)))
            item.set("solimp", "0.99 0.999 0.0003")
            eq.append(item)
        tendons.append(rename(deepcopy(original.find("tendon/fixed"))))
        sub(
            act,
            "position",
            name=side + "_pinch",
            tendon=prefix + "split",
            kp=t.closed_loop_k,
            kv=1.65,
            ctrlrange=(0, 0.8),
            forcerange=(-t.drive_torque, t.drive_torque),
        )

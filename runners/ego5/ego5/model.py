"""Scene factory. The visual and headless builds share the physical scene."""

import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation

from .tasks import (
    BONDS,
    CAP_Z,
    CONTROL_MAX,
    CONTROL_MIN,
    HINGE_Y,
    LOOSE,
    RATE,
    RIM,
    TAPE_Z,
    TASKS,
    TILE,
    TOOL_REACH,
)

ASSETS = Path(__file__).resolve().parent / "assets"
ORANGE = ".92 .275 .035 1"
PAPER = ".82 .56 .24 1"
CREAM = ".93 .89 .81 1"
PET = ".19 .46 .57 .72"
INK = ".064 .076 .102 1"
GREY = ".24 .265 .31 1"
SILVER = ".652 .684 .698 1"
WHITE = ".94 .95 .97 1"
ROSE = ".964 .603 .667 .59"
RED = ".45 .046 .017 1"
CLEAR = ".77 .87 .93 .31"
HIDDEN = "0 0 0 0"


def fmt(x):
    if isinstance(x, (list, tuple, np.ndarray)):
        return " ".join(fmt(v) for v in x)
    if isinstance(x, (float, np.floating)):
        return f"{x:.11g}"
    return str(x)


def add(parent, tag, **attrs):
    return ET.SubElement(
        parent, tag, {k: fmt(v) for k, v in attrs.items() if v is not None}
    )


def quat(r):
    return np.roll(Rotation.from_matrix(r).as_quat(), 1)


def rotate(axis, angle):
    return Rotation.from_euler(axis, angle, degrees=True).as_matrix()


def basis(y, z):
    y, z = np.asarray(y, dtype=float), np.asarray(z, dtype=float)
    z /= np.linalg.norm(z)
    return np.stack((np.cross(y, z), y, z), axis=1)


def geom(p, name, kind, pos, size, col=GREY, category=4, **kw):
    attr = {
        "name": name,
        "type": kind,
        "pos": pos,
        "size": size,
        "rgba": col,
        "contype": category,
        "conaffinity": {0: 0, 1: 15, 2: 15, 4: 3, 8: 3}[category],
        "group": 2 if category == 0 else 0,
    }
    if category == 0:
        attr.update(mass=0)
    attr.update(kw)
    return add(p, "geom", **attr)


def box(p, name, pos, size, col=GREY, category=4, **kw):
    return geom(p, name, "box", pos, size, col, category, **kw)


def cyl(p, name, pos, size, col=GREY, category=4, **kw):
    return geom(p, name, "cylinder", pos, size, col, category, **kw)


def site(p, name, pos, size=0.0004, **kw):
    return add(p, "site", name=name, pos=pos, size=size, rgba=HIDDEN, **kw)


def disk(asset, name, r, h, n=32):
    pts = [
        [r * np.cos(a), r * np.sin(a), z]
        for z in (-h, h)
        for a in np.arange(n) * 2 * np.pi / n
    ]
    add(asset, "mesh", name=name, vertex=np.ravel(pts))


def robot(scene, prefix, R):
    w = scene.world
    src = scene.sdk
    mount = add(w, "body", name=prefix + "stage", gravcomp=1)
    add(mount, "inertial", pos=[0, 0, 0], mass=0.27, diaginertia=[0.0006] * 3)
    for i, axis in enumerate("xyz"):
        limits = [CONTROL_MIN[i], CONTROL_MAX[i]]
        name = prefix + axis
        add(
            mount,
            "joint",
            name=name,
            type="slide",
            axis=np.eye(3)[i],
            range=limits,
            armature=0.02,
        )
        add(
            scene.act,
            "position",
            name=name,
            joint=name,
            kp=12500,
            kv=190,
            ctrlrange=limits,
            forcerange=[-78, 78],
        )
    wrist = add(
        mount,
        "body",
        name=prefix + "wrist",
        pos=R[:, 2] * TOOL_REACH,
        quat=quat(R),
        gravcomp=1,
    )
    base = src.find("worldbody/body")
    add(wrist, "inertial", **base.find("inertial").attrib)
    if scene.pretty:
        add(wrist, "geom", **dict(base.find("geom").attrib, rgba=INK, mass=0, group=2))
    box(
        wrist,
        prefix + "housing",
        [0, 0, -0.027],
        [0.032, 0.050, 0.030],
        HIDDEN if scene.pretty else INK,
        2,
        mass=0,
    )
    site(wrist, prefix + "tcp", [0, 0, -TOOL_REACH])
    for j, finger in enumerate(base.findall("body")):
        label = prefix + str(j)
        node = add(
            wrist,
            "body",
            name=label,
            pos=finger.get("pos"),
            quat=finger.get("quat"),
            gravcomp=1,
        )
        add(node, "inertial", **finger.find("inertial").attrib)
        add(
            node,
            "joint",
            name=label,
            type="slide",
            axis="0 0 -1",
            range=[0, 0.0475],
            armature=0.010,
            damping=0.35,
            solreflimit=".003 1",
        )
        if scene.pretty:
            add(
                node,
                "geom",
                **dict(
                    finger.find("geom").attrib,
                    rgba=".166 .19 .223 1",
                    mass=0,
                    contype=0,
                    conaffinity=0,
                    group=2,
                ),
            )
        t = np.fromstring(finger.get("pos"), sep=" ")
        F = Rotation.from_quat(
            np.roll(np.fromstring(finger.get("quat"), sep=" "), -1)
        ).as_matrix()
        sign = 2 * j - 1
        for k, (y, z, h) in enumerate(
            [
                (0.00179, -0.1376, [0.00766, 0.00179, 0.00914]),
                (0.00535, -0.1203, [0.01368, 0.00280, 0.00865]),
                (0.01015, -0.097, [0.0187, 0.0058, 0.0155]),
                (0.01580, -0.072, [0.031, 0.0072, 0.0098]),
            ]
        ):
            box(
                node,
                label + "_" + str(k),
                F.T @ ([0, sign * y, z] - t),
                h,
                HIDDEN if scene.pretty else INK,
                2,
                quat=quat(F.T),
                mass=0,
                friction=[1.20, 0.003, 0.0001],
                condim=4,
            )
        # The site is a sensing volume only. No extra pad or temporary grasp constraint.
        site(
            node,
            label + "tip",
            F.T @ ([0, sign * 0.00179, -TOOL_REACH] - t),
            [0.0082, 0.0047, 0.010],
            type="box",
            quat=quat(F.T),
        )
        add(scene.sensor, "touch", name=label, site=label + "tip")
        add(
            scene.act,
            "position",
            name=label,
            joint=label,
            kp=1800,
            kv=21,
            ctrlrange=[0, 0.0475],
            forcerange=[-16, 16],
        )
        add(scene.contact, "exclude", body1=prefix + "wrist", body2=label)
    add(scene.contact, "exclude", body1=prefix + "0", body2=prefix + "1")
    add(
        scene.eq,
        "joint",
        name=prefix + "rack",
        joint1=prefix + "0",
        joint2=prefix + "1",
        polycoef="0 1 0 0 0",
        solref=".003 1",
    )


class Scene:
    def __init__(self, key, rate=RATE, pretty=False):
        self.key = key
        self.pretty = pretty
        self.root = ET.Element("mujoco", model=TASKS[key].env)
        add(
            self.root,
            "compiler",
            angle="radian",
            autolimits="true",
            inertiafromgeom="auto",
            meshdir=str(ASSETS).replace(chr(92), "/"),
            balanceinertia="false",
        )
        add(
            self.root,
            "option",
            timestep=1 / rate,
            iterations=40,
            ls_iterations=12,
            tolerance=1e-9,
            integrator="implicitfast",
            solver="Newton",
            cone="elliptic",
            impratio=12,
            gravity=[0, 0, -9.81],
        )
        add(self.root, "size", memory="8M")
        add(self.root, "statistic", extent=1.1, center=[0, 0, 0.11])
        vis = add(self.root, "visual")
        add(vis, "global", offwidth=1920, offheight=1080, azimuth=90, elevation=-41)
        add(vis, "quality", shadowsize=2048, offsamples=4, numslices=36, numstacks=20)
        add(vis, "map", znear=0.005, zfar=10, shadowscale=1.2)
        add(
            vis,
            "headlight",
            ambient=[0.32, 0.32, 0.35],
            diffuse=[0.34, 0.34, 0.34],
            specular=[0.12, 0.12, 0.12],
        )
        defs = add(self.root, "default")
        add(
            defs,
            "geom",
            friction=[0.65, 0.001, 0.0001],
            solref=[0.0036, 1],
            solimp=[0.95, 0.995, 0.001],
            condim=3,
        )
        self.asset = add(self.root, "asset")
        self.world = add(self.root, "worldbody")
        self.contact = add(self.root, "contact")
        self.eq = add(self.root, "equality")
        self.tendon = add(self.root, "tendon")
        self.act = add(self.root, "actuator")
        self.sensor = add(self.root, "sensor")
        self.sdk = ET.parse(ASSETS / "linear_4310.xml")
        if pretty:
            for mesh in self.sdk.findall("asset/mesh"):
                add(self.asset, "mesh", **mesh.attrib)
        # Pose of the bare YAM 4310 at the manipulation site.
        R = {
            "C18": rotate("y", 18),
            "C19": basis([0, 0, 1], [1, 0, 0]),
            "C20": rotate("y", 14),
            "C21": basis([1, 0, 0], [0, 0.965, 0.265]),
            "C22": rotate("y", 90),
        }[key]
        robot(self, "R", R)
        if key == "C18":
            robot(self, "L", rotate("y", -78))
        box(
            self.world,
            "mat",
            [0, 0, -0.012],
            [0.48, 0.348, 0.012],
            ".104 .128 .171 1",
            4,
            friction=[0.70, 0.002, 0.0001],
        )
        getattr(self, key)()
        if pretty:
            from .visual import decorate

            decorate(self)

    def xml(self):
        ET.indent(self.root)
        return ET.tostring(self.root, encoding="unicode")

    def build(self):
        if mj.mj_versionString() != "4.1.0":
            raise RuntimeError("Use the MuJoCo 4.1.0 native runtime")
        return mj.MjModel.from_xml_string(self.xml())

    def C18(self):
        disk(self.asset, "pot_disk", 0.028, 0.027)
        disk(self.asset, "lid_disk", 0.031, 0.009)
        jar = add(self.world, "body", name="pot", pos=[0, 0, 0.02707])
        add(jar, "freejoint", name="vessel")
        geom(jar, "jar", "mesh", [0, 0, 0], None, INK, 1, mass=0.110, mesh="pot_disk")
        lid = add(self.world, "body", name="work", pos=[0, 0, 0.06319])
        add(lid, "freejoint", name="object")
        geom(lid, "lid", "mesh", [0, 0, 0], None, CLEAR, 1, mass=0.014, mesh="lid_disk")

    def C19(self):
        box(self.world, "carton", [0, 0, 0.05185], [0.09, 0.063, 0.05185], ORANGE)
        prev = self.world
        for i in range(BONDS + LOOSE):
            pos = [-0.09, 0, TAPE_Z] if i == 0 else [TILE, 0, 0]
            b = add(prev, "body", name=f"tape{i}", pos=pos)
            add(
                b,
                "joint",
                name=f"fold{i}",
                axis=[0, -1, 0],
                type="hinge",
                stiffness=0.0016,
                damping=0.00010,
                armature=0.00000018,
                range=[-1.60, 2.20],
            )
            # Neighboring tiles pivot at their common edge. The carton stops downward motion.
            box(
                b,
                f"paper{i}",
                [TILE / 2, 0, 0],
                [TILE / 2 - 0.00004, 0.0225, 0.0010],
                PAPER,
                1,
                mass=0.0012,
                contype=1,
                conaffinity=6,
            )
            if i < BONDS:
                site(b, f"paper_site{i}", [TILE, 0, 0])
                site(
                    self.world,
                    f"glue_site{i}",
                    [-0.09 + (i + 1) * TILE, 0, TAPE_Z - 0.004],
                )
                t = add(
                    self.tendon,
                    "spatial",
                    name=f"bond{i}",
                    springlength=[0, 0.004],
                    stiffness=260,
                    rgba=HIDDEN,
                    width=0.0002,
                )
                add(t, "site", site=f"glue_site{i}")
                add(t, "site", site=f"paper_site{i}")
            prev = b
        site(b, "edge", [TILE / 2, 0, 0])

    def C20(self):
        box(self.world, "tray", [0, 0, 0.003], [0.096, 0.080, 0.003], CREAM)
        for s in (-1, 1):
            box(
                self.world,
                f"side{s}",
                [s * 0.094, 0, RIM / 2],
                [0.002, 0.080, RIM / 2],
                ORANGE,
            )
            box(
                self.world,
                f"wall{s}",
                [0, s * 0.078, RIM / 2],
                [0.092, 0.002, RIM / 2],
                ORANGE,
            )
        # The edge of each open flap is a collision boundary too.
        for name, pos, size, axis, a in [
            ("back", [0, 0.095, 0.149], [0.095, 0.0015, 0.056], "x", -17),
            ("front", [0, -0.098, 0.103], [0.095, 0.021, 0.0015], "x", -20),
            ("west", [-0.118, 0, 0.114], [0.030, 0.070, 0.0015], "y", 35),
            ("east", [0.118, 0, 0.114], [0.030, 0.070, 0.0015], "y", -35),
        ]:
            box(self.world, name, pos, size, CREAM, 4, quat=quat(rotate(axis, a)))
        core = add(self.world, "body", name="work", pos=[0, 0, 0.0381])
        add(core, "freejoint", name="object")
        box(
            core,
            "payload",
            [0, 0, 0],
            [0.049, 0.027, 0.032],
            ".90 .84 .79 1",
            1,
            mass=0.094,
        )
        for j, s in enumerate((-1, 1)):
            shell = add(core, "body", name=f"shell{j}", pos=[0, s * 0.033, 0])
            add(
                shell,
                "joint",
                name=f"crush{j}",
                axis=[0, -s, 0],
                type="slide",
                range=[-0.0005, 0.007],
                stiffness=960,
                damping=2.7,
                armature=0.002,
            )
            box(
                shell, f"wrap{j}", [0, 0, 0], [0.053, 0.006, 0.030], ROSE, 1, mass=0.009
            )
        add(self.contact, "exclude", body1="shell0", body2="shell1")

    def C21(self):
        cyl(self.world, "bottle", [0, 0, 0.058], [0.046, 0.058], PET)
        cyl(self.world, "neck", [0, 0, 0.147], [0.014, 0.033], PET)
        geom(
            self.world,
            "shoulder",
            "ellipsoid",
            [0, 0, 0.116],
            [0.046, 0.046, 0.016],
            PET,
        )
        cyl(self.world, "thread", [0, 0, 0.186], [0.017, 0.008], CREAM)
        box(self.world, "sprayer", [-0.009, 0, 0.211], [0.034, 0.014, 0.014], WHITE)
        # The pin is part of the fixed head. A passive torsion spring returns the trigger.
        b = add(self.world, "body", name="work", pos=[-0.0225, 0, 0.194])
        add(
            b,
            "joint",
            name="trigger",
            type="hinge",
            axis=[0, -1, 0],
            range=[-0.012, 0.44],
            stiffness=0.28,
            damping=0.008,
            armature=0.000030,
            solreflimit=".003 1",
        )
        geom(
            b,
            "lever",
            "capsule",
            None,
            [0.0045],
            CREAM,
            1,
            fromto=[-0.004, 0, -0.006, -0.023, 0, -0.047],
            mass=0.012,
            contype=1,
            conaffinity=2,
        )

    def C22(self):
        cyl(self.world, "sauce", [0, 0, 0.058], [0.036, 0.058], RED)
        cyl(self.world, "neck", [0, 0, 0.142], [0.017, 0.027], RED)
        cyl(self.world, "base_cap", [0, 0, CAP_Z - 0.011], [0.020, 0.007], WHITE)
        cyl(self.world, "spout", [0, 0, CAP_Z - 0.0035], [0.006, 0.0025], CREAM, 0)
        b = add(self.world, "body", name="work", pos=[0, HINGE_Y, CAP_Z])
        add(
            b,
            "joint",
            name="hinge",
            type="hinge",
            axis=[-1, 0, 0],
            range=[0, 2.48],
            damping=0.0014,
            frictionloss=0.0048,
            armature=0.000011,
            solreflimit=".003 1",
            solreffriction=".004 1",
            solimpfriction=".995 .999 .0001",
        )
        cyl(b, "cap", [0, -0.020, 0], [0.020, 0.003], WHITE, 1, mass=0.006)
        box(b, "lip", [0, -0.044, 0], [0.010, 0.005, 0.0025], WHITE, 1, mass=0.001)

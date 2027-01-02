"""Appearance, fitted ego cameras and independent inspection views. Units are SI."""

import itertools
import json
from functools import lru_cache

import numpy as np

from .model import (
    ASSETS,
    CLEAR,
    CREAM,
    GREY,
    HIDDEN,
    INK,
    RED,
    SILVER,
    WHITE,
    add,
    box,
    cyl,
    geom,
    quat,
    rotate,
)
from .tasks import TASKS


@lru_cache(maxsize=1)
def cameras():
    return json.loads((ASSETS / "cameras.json").read_text(encoding="utf8"))


def camera_pose(k, i):
    c = cameras()[k]
    _, _, depth, elev, yaw = c["fit"]
    u, v = c["pivot_px"][int(np.clip(i - c["first"], 0, c["last"] - c["first"]))]
    fx = c["fx"]
    R = rotate("z", yaw) @ rotate("x", 90.0 - elev)
    right, up, back = R.T
    centre = np.asarray(c["anchor"]) + depth * (
        back - (u - 960) / fx * right + (v - 540) / fx * up
    )
    return centre, R, float(np.degrees(2 * np.arctan(540 / fx)))


def set_camera(m, key, index):
    pos, R, _ = camera_pose(key, index)
    cid = m.camera("ego").id
    m.cam_pos[cid] = pos
    m.cam_quat[cid] = quat(R)


def look(s, name, eye, target, fovy):
    eye = np.array(eye)
    back = eye - np.array(target)
    back = back / np.linalg.norm(back)
    right = np.cross([0, 0, 1], back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    return add(
        s.world, "camera", name=name, pos=eye, xyaxes=np.r_[right, up], fovy=fovy
    )


def obj(p, name):
    return p.find(".//body[@name='" + name + "']")


def part(p, name):
    return p.find(".//geom[@name='" + name + "']")


def ell(p, pos, size, col, **kw):
    geom(p, None, "ellipsoid", pos, size, col, 0, **kw)


def rect(p, pos, size, col, **kw):
    box(p, None, pos, size, col, 0, **kw)


def tube(p, pos, size, col, **kw):
    cyl(p, None, pos, size, col, 0, **kw)


def line(p, x, y, r, col, **kw):
    geom(p, None, "capsule", None, [r], col, 0, fromto=np.r_[x, y], **kw)


def loop(p, c, r, thick, col, parts=28, **kw):
    points = c + r * np.array(
        [(np.sin(a), np.cos(a), 0) for a in np.linspace(0, 2 * np.pi, parts + 1)]
    )
    for a, b in itertools.pairwise(points):
        line(p, a, b, thick, col, **kw)


def material(s, name, col, spec=0.15, shine=0.3):
    add(s.asset, "material", name=name, rgba=col, specular=spec, shininess=shine)


def mat(s):
    w = s.world
    k = s.key
    part(w, "mat").set("rgba", HIDDEN)
    if k != "C21":
        depth = {"C18": 0.166, "C19": 0.22, "C20": 0.253, "C22": 0.188}[k]
        ys = {"C18": 0.012, "C19": 0.004, "C20": -0.008, "C22": 0}[k]
        rect(w, [0, ys, -0.0025], [0.71, depth, 0.0025], ".161 .190 .244 1")
        rect(w, [0, 0.02, -0.023], [0.80, 0.418, 0.0204], ".93 .91 .89 1")
        rect(w, [0, 0.422, 0.20], [3.8, 0.012, 0.64], ".807 .795 .743 1")
        rect(w, [0, 0.407, 0.012], [3.8, 0.003, 0.012], ".89 .87 .818 1")
        rect(w, [0, -0.413, -0.057], [0.811, 0.006, 0.027], ".765 .738 .70 1")
        for x in (-0.79, 0.79):
            rect(w, [x, 0, -0.176], [0.025, 0.39, 0.139], CREAM)
        rect(w, [0, 0.94, -0.687], [3, 3, 0.018], ".291 .30 .31 1")
        for j in range(5):
            rect(
                w,
                [0, 0.38 + j * 0.004, -0.0023],
                [0.777, 0.0007, 0.0006],
                ".817 .805 .788 1",
            )
    else:
        room(s)


def rail(s, prefix):
    w = obj(s.world, prefix + "wrist")
    # Decorative flange downstream of the moving carriage. No fixture is attached to the target.
    navy = ".097 .142 .187 1"
    bright = ".152 .7 .67 1"
    tube(w, [0, 0, 0.012], [0.029, 0.003], SILVER)
    tube(w, [0, 0, 0.019], [0.030, 0.004], navy)
    tube(
        w,
        [0, 0, 0.0239],
        [0.030, 0.0012],
        bright if prefix == "R" else ".947 .55 .195 1",
    )
    tube(w, [0, 0, 0.029], [0.029, 0.004], navy)
    tube(w, [0, 0, 0.046], [0.024, 0.014], ".73 .77 .806 1")
    tube(w, [0, 0, 0.061], [0.027, 0.002], navy)
    tube(w, [0, 0, 0.072], [0.027, 0.009], ".839 .873 .895 1")
    for a in np.arange(6) * np.pi / 3:
        tube(w, [0.026 * np.sin(a), 0.026 * np.cos(a), 0.016], [0.0014, 0.0011], INK)
    # Short wrist and a visible cable bundle. Change direction outside the work zone.
    side = 1 if prefix == "R" else -1
    if s.key == "C21":
        vec = [0, 0.26, 0.055]
    elif s.key == "C19":
        vec = [0, -0.025, 0.32]
    elif s.key == "C22":
        vec = [-0.036, 0, 0.30]
    elif prefix == "L":
        vec = [0.04, 0, 0.27]
    else:
        vec = [side * 0.305, 0.030, 0.071]
    base = np.array([0, 0, 0.074])
    end = base + vec
    line(w, base, end, 0.021, ".804 .824 .84 1")
    line(w, base + 0.16 * np.array(vec), base + 0.21 * np.array(vec), 0.0216, navy)
    line(w, [0.026, 0.023, 0.002], base + [0.023, 0, 0], 0.0029, INK)
    line(w, base + [0.023, 0, 0], end + [0.023, 0, 0], 0.0029, INK)


def pcb(p, x, y, z, scale=1):
    # A black PCB and a printed IC in each sample container.
    a = np.array([x, y, z])
    R = rotate("z", -37)

    def cub(offset, ext, col):
        rect(
            p,
            a + R @ (np.array(offset) * scale),
            np.array(ext) * scale,
            col,
            quat=quat(R),
        )

    cub([0, 0, 0], [0.012, 0.015, 0.0003], ".069 .096 .105 1")
    cub([0, -0.003, 0.0007], [0.009, 0.008, 0.00035], ".77 .796 .831 1")
    cub([0.001, 0.010, 0.0008], [0.006, 0.004, 0.0005], SILVER)
    cub([-0.006, -0.006, 0.00115], [0.002, 0.002, 0.00008], GREY)
    for i in range(4):
        cub(
            [0.002, -0.006 + i * 0.002, 0.00111],
            [0.004 - i * 0.00044, 0.00038, 0.00004],
            GREY,
        )
    for side in (-1, 1):
        for j in range(8):
            cub(
                [side * 0.011, -0.012 + j * 0.003, 0.0004],
                [0.0013, 0.00065, 0.00015],
                ".90 .65 .224 1",
            )


def jars(s):
    w = s.world
    pot = obj(w, "pot")
    lid = obj(w, "work")
    part(w, "lid").set("rgba", ".75 .85 .94 .145")
    tube(pot, [0, 0, 0.0269], [0.027, 0.0002], ".04 .042 .049 1")
    tube(pot, [0, 0, -0.008], [0.0282, 0.011], ".873 .864 .799 1")
    loop(pot, [0, 0, 0.0276], 0.0266, 0.001, INK, 32)
    pcb(pot, 0, 0, 0.0274)
    for z in (-0.008, -0.004, 0.008):
        loop(lid, [0, 0, z], 0.0301, 0.0008, ".79 .87 .925 .72")
    tube(lid, [0, 0, 0.0083], [0.0296, 0.0005], ".75 .84 .92 .22")
    for x, y in [(0.159, 0.06), (0.243, 0.056)]:
        tube(w, [x, y, 0.014], [0.028, 0.014], INK)
        tube(w, [x, y, 0.033], [0.030, 0.0065], CLEAR)
        pcb(w, x, y, 0.0282, 0.96)
        loop(w, [x, y, 0.038], 0.0296, 0.0008, ".769 .816 .874 .65", 22)
        loop(w, [x, y, 0.026], 0.0296, 0.00065, ".735 .805 .868 .62", 22)
    for x in (-0.26, -0.198):
        tube(w, [x, -0.22, 0.006], [0.03, 0.006], CLEAR)
        loop(w, [x, -0.22, 0.012], 0.03, 0.0008, ".84 .87 .89 .7", 18)


def tape(s):
    w = s.world
    # Deliberately low-contrast torn fibres and centre seam appear as the seal is lifted.
    rect(w, [0, 0, 0.10378], [0.0899, 0.0026, 0.00006], ".208 .154 .108 1")
    rect(w, [0, 0.0036, 0.10378], [0.0898, 0.0016, 0.000055], ".785 .716 .620 1")
    rect(w, [0, -0.0037, 0.10378], [0.0898, 0.0015, 0.000055], ".864 .779 .627 1")
    rng = np.random.default_rng(338)
    for _ in range(60):
        x = rng.uniform(-0.089, 0.089)
        sign = rng.choice([-1, 1])
        rect(
            w,
            [x, sign * rng.uniform(0.004, 0.006), 0.10384],
            [0.0009, rng.uniform(0.0003, 0.0028), 0.000026],
            rng.choice([".845 .756 .618 1", ".611 .425 .229 1", ".944 .853 .698 1"]),
            quat=quat(rotate("z", rng.uniform(-30, 30))),
        )
    for j in range(11):
        b = obj(w, "tape" + str(j))
        part(b, "paper" + str(j)).set(
            "rgba", (".741 .514 .227 1" if j % 2 else ".75 .522 .231 1")
        )
        rect(
            b, [0.010, 0.013, 0.001012], [0.00996, 0.00021, 0.000014], ".788 .55 .247 1"
        )
    for x in (-0.089, 0.089):
        for y in (-0.062, 0.062):
            line(w, [x, y, 0.004], [x, y, 0.102], 0.00085, ".69 .23 .034 1")
    for z in (0.007, 0.099):
        rect(w, [0, -0.0631, z], [0.088, 0.00009, 0.00041], ".792 .211 .019 1")
    # Left vise jaw represents the fixed carton boundary. It cannot pull the paper.
    rect(w, [-0.100, 0, 0.034], [0.009, 0.042, 0.034], GREY)
    rect(w, [-0.105, 0, 0.041], [0.008, 0.040, 0.027], ".52 .57 .623 1")
    rect(w, [-0.144, 0, 0.012], [0.044, 0.025, 0.009], INK)


def parcel(s):
    w = s.world
    for j in (-1, 1):
        rect(w, [j * 0.09194, 0, 0.051], [0.0001, 0.075, 0.0448], CREAM)
        rect(w, [0, j * 0.07594, 0.051], [0.092, 0.0001, 0.0448], CREAM)
    rect(w, [0, 0, 0.00604], [0.00042, 0.074, 0.00005], GREY)
    for j in (-1, 1):
        rect(w, [j * 0.073, 0, 0.00611], [0.00026, 0.075, 0.00006], SILVER)
    for j in (-1, 1):
        rect(w, [j * 0.094, 0, 0.0963], [0.002, 0.078, 0.0003], ".70 .504 .329 1")
    core = obj(w, "work")
    part(core, "payload").set("rgba", HIDDEN)
    tube(core, [0.017, 0, 0], [0.028, 0.0307], ".93 .858 .821 1")
    tube(core, [0.017, 0, 0.0308], [0.0283, 0.0012], ".956 .818 .817 1")
    loop(core, [0.017, 0, 0.032], 0.026, 0.0007, WHITE, 26)
    # The product sits under a translucent folded wrap. Only the two side
    # shell coordinates model its effective compression in the dynamics.
    rng = np.random.default_rng(1284)
    for i in range(24):
        theta = rng.uniform(-170, 170)
        xyz = [
            rng.uniform(-0.041, -0.015),
            rng.uniform(-0.022, 0.022),
            rng.uniform(-0.013, 0.018),
        ]
        ell(
            core,
            xyz,
            [0.018, 0.016, 0.018],
            ".98 .59 .67 .34",
            quat=quat(rotate("z", theta)),
        )
    for i in range(82):
        x = rng.uniform(-0.056, 0.054)
        aspect = 0.76 + 0.24 * (1 - (abs(x) / 0.056) ** 2)
        a = rng.uniform(-2.2, 2.2)
        xyz = [x, 0.032 * aspect * np.sin(a), 0.030 * aspect * np.cos(a)]
        ell(
            core,
            xyz,
            [0.007, 0.006, 0.0035],
            ".975 .684 .753 .38",
            quat=quat(rotate("x", -np.degrees(a))),
        )
    for j in (0, 1):
        part(w, f"wrap{j}").set("rgba", ".93 .60 .67 .20")
    # Air-cell relief follows either the payload or the corresponding passive wrap shell.
    for side in range(2):
        j = 2 * side - 1
        wrap = obj(w, f"shell{side}")
        for x in np.linspace(-0.046, 0.046, 10):
            for z in np.linspace(-0.025, 0.025, 6):
                ell(
                    wrap,
                    [
                        x,
                        j * (0.005 - rng.uniform(0, 0.002)),
                        z + rng.uniform(-0.001, 0.001),
                    ],
                    [0.0048, 0.0022, 0.00465],
                    ".98 .672 .739 .41",
                )
        for x in np.linspace(-0.046, 0.046, 10):
            for y in np.linspace(0.003, 0.029, 4):
                ell(
                    core,
                    [x, y * j, 0.032 + rng.uniform(-0.003, 0.002)],
                    [0.00488, 0.00418, 0.0029],
                    ".989 .701 .737 .37",
                )
    # Removed tape and a cutter, outside the handling corridor.
    for x, y, a in [(0.219, -0.011, -8), (0.211, 0.006, 8)]:
        rect(
            w,
            [x, y, 0.0008],
            [0.043, 0.012, 0.0006],
            ".756 .529 .246 1",
            quat=quat(rotate("z", a)),
        )
    rect(
        w,
        [0.222, -0.092, 0.006],
        [0.069, 0.011, 0.006],
        INK,
        quat=quat(rotate("z", -19)),
    )
    rect(
        w,
        [0.224, -0.091, 0.0123],
        [0.052, 0.002, 0.0005],
        GREY,
        quat=quat(rotate("z", -19)),
    )


def spray(s):
    w = s.world
    tube(w, [0, 0, 0.003], [0.0465, 0.003], ".121 .288 .368 .86")
    lever = obj(w, "work")
    line(
        lever,
        [-0.004, -0.003, -0.006],
        [-0.023, -0.003, -0.047],
        0.0035,
        ".944 .929 .88 1",
    )
    rect(w, [-0.022, 0, 0.196], [0.008, 0.010, 0.0035], CREAM)
    line(w, [-0.022, -0.011, 0.194], [-0.022, 0.011, 0.194], 0.0027, SILVER)
    for z in (0.010, 0.014, 0.096, 0.1, 0.104):
        loop(w, [0, 0, z], 0.046, 0.00072, ".274 .484 .543 .75", 24)
    tube(w, [0, 0, 0.052], [0.044, 0.048], ".15 .409 .504 .58")
    line(w, [-0.016, 0, 0.007], [0, 0, 0.186], 0.0018, ".778 .864 .865 .84")
    tube(w, [0, 0, 0.185], [0.01748, 0.003], ".757 .788 .816 1")
    rect(w, [0.015, 0, 0.21], [0.012, 0.015, 0.014], ".816 .871 .918 1")
    ell(w, [-0.006, 0, 0.218], [0.033, 0.0155, 0.013], ".895 .922 .954 1")
    rect(w, [-0.0416, 0, 0.212], [0.007, 0.013, 0.0135], CREAM)
    tube(w, [-0.0494, 0, 0.213], [0.008, 0.001], INK, quat=quat(rotate("y", 90)))
    # A visible collar substitutes for the other hand. No moving support under the lever.
    for z in (0.025, 0.042):
        tube(w, [0, 0, z], [0.048, 0.005], ".30 .377 .415 1")
    rect(w, [0.055, 0, 0.034], [0.009, 0.027, 0.018], INK)
    line(w, [0.063, 0, 0.034], [0.235, 0.09, 0.017], 0.011, ".659 .674 .701 1")
    line(w, [0.235, 0.09, 0.017], [0.235, 0.09, -0.44], 0.021, INK)


def bottle(s):
    w = s.world
    base = obj(w, "work")
    ell(w, [0, 0, 0.116], [0.036, 0.036, 0.024], RED)
    tube(w, [0, 0, 0.058], [0.03625, 0.034], ".844 .779 .626 1")
    tube(w, [0, 0, 0.060], [0.03652, 0.030], ".64 .112 .047 1")
    tube(w, [0, 0, 0.147], [0.0173, 0.014], ".928 .904 .825 1")
    tube(w, [0, 0, 0.157], [0.0177, 0.0014], GREY)
    tube(w, [0, 0, 0.136], [0.0177, 0.0009], GREY)
    for i in range(7):
        rect(
            w,
            [0, -0.0175, 0.139 + 0.002 * i],
            [0.009 - (i % 3) * 0.0012, 0.0003, 0.00032],
            ".177 .16 .129 1",
        )
    tube(w, [0, 0, 0.1883], [0.003, 0.00045], ".574 .290 .096 1")
    rect(w, [0, 0.019, 0.184], [0.008, 0.003, 0.0044], CREAM)
    rect(base, [0, -0.0035, -0.001], [0.009, 0.005, 0.0028], WHITE)
    line(w, [-0.008, 0.020, 0.189], [0.008, 0.020, 0.189], 0.0025, ".84 .865 .891 1")
    tube(base, [0, -0.02, -0.0036], [0.005, 0.001], ".839 .817 .751 1")
    loop(base, [0, -0.02, -0.0027], 0.019, 0.00087, ".957 .954 .93 1")
    for i in range(6):
        rect(
            base,
            [-0.005 + i * 0.002, -0.017, 0.0031],
            [0.0005, 0.002 - 0.0002 * (i % 2), 0.0001],
            INK,
        )
    x, y = -0.087, 0.068
    c = ".59 .151 .034 1"
    green = ".041 .375 .126 1"
    tube(w, [x, y, 0.065], [0.033, 0.065], c)
    ell(w, [x, y, 0.129], [0.033, 0.033, 0.027], c)
    tube(w, [x, y, 0.154], [0.013, 0.014], c)
    tube(w, [x, y, 0.17], [0.014, 0.010], green)
    tube(w, [x, y, 0.186], [0.007, 0.012], green)
    tube(w, [x, y, 0.201], [0.004, 0.009], green)
    for x in (0.103, 0.163):
        tube(w, [x, 0.022, 0.023], [0.022, 0.023], ".72 .78 .86 .09")
        loop(w, [x, 0.022, 0.046], 0.022, 0.00057, ".746 .779 .831 .55", 22)
        loop(w, [x, 0.022, 0.0011], 0.015, 0.00074, ".813 .851 .881 .59", 22)


def room(s):
    w = s.world
    rng = np.random.default_rng(74)
    rect(w, [0, 1.0, 0], [3, 0.015, 2], ".692 .51 .356 1")
    rect(w, [0.61, 0, 0], [0.018, 1.05, 2.2], ".452 .308 .207 1")
    for i in range(57):
        rect(
            w,
            [0.587, 0, -1.52 + i * 0.055],
            [0.004, 1.02, 0.0285],
            ".754 .55 .330 1",
            quat=quat(rotate("y", -16)),
        )
    for j in range(43):
        rect(w, [-1.0 + j * 0.037, 0.981, 0], [0.0009, 0.001, 2.0], ".589 .412 .302 1")
    for j in range(4):
        line(
            w,
            [0.560, -0.12 + 0.327 * j, -1.7],
            [0.560, -0.12 + 0.327 * j, 1.94],
            0.00175,
            CREAM,
        )
    for j in range(3):
        x, y = -0.147 + 0.048 * j, 0.533 + 0.026 * j
        start = np.array([x, y, -0.42])
        end = np.array([x + 0.039 * (j - 1), y, 0.404 + j * 0.04])
        line(w, start, end, 0.008, ".245 .202 .114 1")
        for t in np.linspace(0.25, 0.95, 5):
            crown = (1 - t) * start + t * end
            for a in rng.uniform(0, 360, 11):
                orient = rotate("z", a)
                mid = crown + orient @ np.array([0.088, 0, 0.036])
                tip = crown + orient @ np.array([0.161, 0, -0.026])
                color = rng.choice(
                    [
                        ".045 .162 .092 1",
                        ".079 .254 .122 1",
                        ".113 .235 .148 1",
                        ".075 .186 .105 1",
                    ]
                )
                ell(
                    w,
                    (crown + mid) * 0.5,
                    [0.055, 0.011, 0.003],
                    color,
                    quat=quat(orient @ rotate("y", -22)),
                )
                ell(
                    w,
                    (mid + tip) * 0.5,
                    [0.055, 0.009, 0.0029],
                    color,
                    quat=quat(orient @ rotate("y", 39)),
                )
    rect(w, [0, 0, -0.468], [2, 2, 0.012], ".373 .303 .208 1")


def decorate(s):
    w = s.world
    k = s.key
    mat(s)
    {"C18": jars, "C19": tape, "C20": parcel, "C21": spray, "C22": bottle}[k](s)
    rail(s, "R")
    if k == "C18":
        rail(s, "L")
    pos, R, fovy = camera_pose(k, TASKS[k].first)
    add(w, "camera", name="ego", pos=pos, quat=quat(R), fovy=fovy)
    eye, focus, angle = {
        "C18": ([0.088, -0.418, 0.167], [0.021, 0, 0.058], 27),
        "C19": ([0.024, -0.56, 0.228], [0.014, 0, 0.149], 29),
        "C20": ([0.35, -0.535, 0.328], [0, -0.049, 0.091], 35),
        "C21": ([-0.086, -0.298, 0.188], [-0.019, 0, 0.183], 23),
        "C22": ([-0.184, -0.156, 0.223], [0, 0, 0.189], 28),
    }[k]
    look(s, "inspection", eye, focus, angle)
    look(s, "overview", [0.33, -0.605, 0.55], [0, -0.018, 0.072], 40)
    add(
        w,
        "light",
        name="key",
        pos=[-0.29, -0.26, 0.87],
        dir=[0.22, 0.23, -0.95],
        type="directional",
        diffuse=[0.52, 0.49, 0.44],
        specular=[0.21, 0.22, 0.25],
        castshadow="true",
    )
    add(
        w,
        "light",
        name="rake",
        pos=[0.64, 0.1, 0.56],
        dir=[-0.69, -0.16, -0.7],
        type="directional",
        diffuse=[0.15, 0.19, 0.24],
        specular=[0.12, 0.15, 0.18],
        castshadow="false",
    )

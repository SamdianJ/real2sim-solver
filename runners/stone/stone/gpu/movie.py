"""Render the same 4.1 command stream on CPU and CUDA from logged states.

This offline tool is deliberately separate from integration. The renderer
uses the full XML on both sides. There is no interpolation of object poses.
Needs the optional imageio-ffmpeg package and the Noto Sans CJK font.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..config import ROOT
from .compare import comparison


@dataclass(frozen=True)
class Shot:
    title: str
    hint: str
    mode: str
    begin: int
    end: int
    rate: float
    view: tuple
    box: int | None = None

    def indices(self):
        inc = max(1, int(self.rate))
        steps = range(self.begin, self.end, inc)
        yield from steps
        yield self.end


SHOTS = (
    Shot(
        "抽出顶托",
        "左腕沿桌面拖动折平的顶托，下层托盘留在原位。",
        "paced",
        80,
        220,
        2,
        (85, -40, 1.0, (-0.53, -0.22, 0.117)),
    ),
    Shot(
        "夹边搬运",
        "夹持边缘，将顶托提离托堆并放到桌面。",
        "paced",
        221,
        375,
        2,
        (96, -37, 1.53, (-0.27, -0.15, 0.20)),
    ),
    Shot(
        "双腕撑开折托",
        "两侧短端受推，斜折角翼带动长边先翻起。显示两组侧壁的平均角度。",
        "paced",
        461,
        583,
        1,
        (82, -43, 0.71, (0, -0.044, 0.056)),
    ),
    Shot(
        "首盒落底交接",
        "交接要求对向夹持与托底承载同时持续至少 8 ms。",
        "paced",
        1136,
        1312,
        2,
        (103, -29, 1.18, (0, -0.016, 0.255)),
        0,
    ),
    Shot(
        "第六盒斜插",
        "左手让出缝隙，右手调整姿态后插入。入盘计数会随倾角与支撑变化。",
        "paced",
        3490,
        3599,
        1,
        (65, -19, 1.19, (0.02, 0, 0.355)),
        7,
    ),
    Shot(
        "整理与撤手",
        "六盒直立、受到托底支撑，双手撤出后还需连续稳定 0.8 s。",
        "paced",
        3706,
        3977,
        3,
        (75, -38, 1.13, (0, 0, 0.205)),
    ),
    Shot(
        "失败一　越沿倾覆",
        "首盒倾斜推入后越过盘沿，左手接住倾倒的盒子。",
        "tip",
        1189,
        1311,
        1,
        (63, -23, 0.85, (-0.14, -0.085, 0.17)),
        0,
    ),
    Shot(
        "失败二　横搭盘沿",
        "后排取盒时发生翻转，盒体横跨桌面与盘沿。",
        "bridge",
        2408,
        2532,
        1,
        (-32, -33, 0.95, (0.15, 0.184, 0.15)),
        6,
    ),
    Shot(
        "失败三　高位滑脱",
        "右腕俯转后失去接触。越桌时终止仿真，未模拟撞地。",
        "drop",
        3458,
        3505,
        0.5,
        (25, -9, 1.98, (0.10, -0.24, 0.252)),
        7,
    ),
)
W, H = 1920, 1080
VIEW = 900, 636
TEXT = "#f5f7f9"
DIM = "#b9c4d1"
COLORS = ("#9abee9", "#80e2cb")


@lru_cache(maxsize=20)
def font(size, bold=False):
    name = "Bold" if bold else "Regular"
    return ImageFont.truetype(f"NotoSansCJK-{name}.ttc", size=size, index=2)


def camera(view):
    az, el, dist, focus = view
    c = mj.MjvCamera()
    mj.mjv_defaultCamera(c)
    c.type = mj.mjtCamera.mjCAMERA_FREE
    c.lookat[:] = focus
    c.distance = dist
    c.azimuth = az
    c.elevation = el
    return c


def load_pair(cpu, gpu, mode):
    result = json.loads((gpu / mode / "result.json").read_text())
    err = comparison(gpu / mode, cpu)
    if not (
        result["passed"]
        and result["valid"]
        and result["scenario"] == mode
        and err["same_length"]
        and result["event_match"]
        and result["termination_match"]
    ):
        raise ValueError(f"expected complete, accepted trajectories for {mode}")
    names = (
        "time",
        "qpos",
        "qvel",
        "ctrl",
        "angles",
        "tray_xyz",
        "box_xyz",
        "tilt_deg",
        "packed",
    )
    pair = []
    for f in (cpu / mode / "trajectory.npz", gpu / mode / "trace.npz"):
        with np.load(f, allow_pickle=False) as a:
            pair.append({k: a[k] for k in names})
    return result["preset"], pair


def measure(shot, tr, i):
    packed = int(tr["packed"][i])
    if shot.box is None:
        a = np.degrees(tr["angles"][i])
        pos = tr["tray_xyz"][i]
        return (
            f"短端  {a[:2].mean():.1f}°     长边  {a[2:].mean():.1f}°     "
            f"托底高度  {pos[2] * 1000:.1f} mm"
        )
    box = shot.box
    tilt = tr["tilt_deg"][i, box]
    z = tr["box_xyz"][i, box, 2]
    return f"盒 {box}    倾角  {tilt:.1f}°     中心高度  {z * 1000:.1f} mm     合格  {packed} / 6"


def compose(renderer, model, data, shot, name, pair, index):
    im = Image.new("RGB", (W, H), "#0e1a27")
    pen = ImageDraw.Draw(im)

    def text(x, y, s, size=28, color=TEXT, bold=False, align="lm"):
        pen.text((x, y), s, font=font(size, bold), fill=color, anchor=align)

    view = camera(shot.view)
    step = index
    t = pair[0]["time"][step]
    num = SHOTS.index(shot) + 1
    tint = COLORS[1] if shot.mode == "paced" else "#ffbd8b"
    text(
        48,
        42,
        f"STONE   /   C10      {num:02d}  —  {len(SHOTS):02d}       {shot.mode.upper()}",
        25,
        tint,
        True,
    )
    text(48, 100, shot.title, 45, TEXT, True)
    text(
        1872,
        44,
        "MUJOCO  4.1.0      ·      25 Hz      ·      80 × 0.5 ms",
        24,
        DIM,
        False,
        "rm",
    )
    text(
        1872,
        103,
        f"任务时间  {t:.2f} s       步  {step}       {shot.rate:g}× 回放",
        31,
        TEXT,
        False,
        "rm",
    )
    coords = []
    for k, tr in enumerate(pair):
        x = (48, 972)[k]
        label = ("CPU    /    MuJoCo", f"GPU    /    Newton + MJWarp    ·    {name}")[k]
        pen.rectangle((x, 149, x + 7, 181), fill=COLORS[k])
        text(x + 24, 163, label, 30, COLORS[k], True)
        data.time = float(t)
        for f in ("qpos", "qvel", "ctrl"):
            getattr(data, f)[:] = tr[f][step]
        # Reconstruct only the transforms used by the display camera.
        mj.mj_fwdPosition(model, data)
        renderer.update_scene(data, camera=view)
        im.paste(Image.fromarray(renderer.render()), (x, 202))
        text(x, 881, measure(shot, tr, step), 28, TEXT)
        coords.append(np.vstack((tr["tray_xyz"][step], tr["box_xyz"][step])))
    pen.line((48, 927, 1872, 927), fill="#394755", width=2)
    delta = np.linalg.norm(coords[0] - coords[1], axis=1) * 1000
    obj = int(delta.argmax())
    tag = f"盒 {obj - 1}" if obj else "托底"
    text(48, 981, shot.hint, 29, TEXT)
    text(
        1872,
        981,
        f"本帧最大位置差    {tag}   {delta[obj]:.3f} mm",
        28,
        tint,
        True,
        "rm",
    )
    text(
        48,
        1039,
        "同一动作序列   /   同一初态   /   原始控制帧节选，位置差统计托底与十个纸盒的刚体原点。",
        23,
        DIM,
    )
    return im, (shot.mode, step, round(t, 3), tag, float(delta[obj]))


def run(cpu, gpu, out):
    import imageio_ffmpeg

    if mj.mj_versionString() != "4.1.0":
        raise RuntimeError("run with the 4.1.0 environment")
    if out.suffix.lower() != ".mp4" or out.exists() or out.with_suffix(".csv").exists():
        raise ValueError("choose a fresh .mp4 and .csv path")
    pairs = {s: load_pair(cpu, gpu, s) for s in dict.fromkeys(v.mode for v in SHOTS)}
    if len({k for k, _ in pairs.values()}) != 1:
        raise ValueError("use the same GPU preset for all clips")
    out.parent.mkdir(parents=True, exist_ok=True)
    model = mj.MjModel.from_xml_path(str(ROOT / "scenes/gusset/full.xml"))
    data = mj.MjData(model)
    stream = imageio_ffmpeg.write_frames(
        str(out),
        (W, H),
        fps=25,
        codec="libx264",
        output_params=[
            "-crf",
            "18",
            "-movflags",
            "+faststart",
            "-threads",
            "4",
            "-g",
            "25",
        ],
        pix_fmt_in="rgb24",
        pix_fmt_out="yuv420p",
        macro_block_size=1,
        quality=None,
        ffmpeg_log_level="error",
    )
    stream.send(None)
    try:
        with (
            mj.Renderer(
                model, width=VIEW[0], height=VIEW[1], max_geom=3000
            ) as renderer,
            out.with_suffix(".csv").open("x", encoding="utf-8", newline="") as log,
        ):
            rows = csv.writer(log)
            rows.writerow(
                ("frame", "mode", "control_step", "sim_s", "object", "max_position_mm")
            )
            n = 0
            for shot in SHOTS:
                preset, pair = pairs[shot.mode]
                for j in shot.indices():
                    im, stats = compose(renderer, model, data, shot, preset, pair, j)
                    frame = im.tobytes()
                    for _ in range(max(1, int(1 / shot.rate))):
                        stream.send(frame)
                        rows.writerow((n, *stats))
                        n += 1
                print(n, shot.title, flush=True)
    finally:
        stream.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cpu", "gpu", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    a = p.parse_args()
    run(a.cpu, a.gpu, a.out)

"""Replay head-camera manipulation in one native MuJoCo 4.1.0 world at a time."""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np
from ego5.engine import expand
from ego5.tasks import FPS, RATE, TASKS, demo
from measure import dump, summary

ROOT = Path(__file__).resolve().parent
CASES = tuple(TASKS)
MODES = (
    "reference",
    "no_contact",
    "miss",
    "fine",
    "fine_cut",
    "detailed",
    "detailed_cut",
)
PASS = {"reference", "fine", "detailed"}
PASSIVE = {
    "C18": "mass",
    "C19": "cohesion",
    "C20": "spring",
    "C21": "spring",
    "C22": "hinge",
}


def scene(key, *, detailed=False, rate=RATE):
    if mj.mj_versionString() != "4.1.0":
        raise RuntimeError(f"Expected MuJoCo 4.1.0, found {mj.mj_versionString()}")
    xml = ROOT / "rollouts" / key / ("scene.xml" if detailed else "headless.xml")
    m = mj.MjModel.from_xml_path(str(xml))
    if rate != RATE:
        m.opt.timestep = float(f"{1 / rate:.11g}")
    d = mj.MjData(m)
    mj.mj_resetDataKeyframe(m, d, m.key("episode_start").id)
    mj.mj_forward(m, d)
    if m.nmocap or np.any(m.eq_type == mj.mjtEq.mjEQ_WELD):
        raise ValueError("Unexpected motion constraint")
    if not np.array_equal(m.actuator_trnid[:, 0], np.arange(m.nu)) or any(
        m.joint(i).name[0] not in "LR" for i in range(m.nu)
    ):
        raise ValueError("Only the grippers and their Cartesian stages may be driven")
    np.testing.assert_allclose(d.ctrl, expand(demo(key)[0]), rtol=0, atol=1e-10)
    return m, d.qpos.copy()


class Recorder:
    """A render-only scratch buffer. The integrated state's warm start is never changed."""

    def __init__(self, model, path):
        from imageio_ffmpeg import write_frames

        self.render = mj.Renderer(model, width=960, height=540, max_geom=1600)
        self.data = mj.MjData(model)
        self.stream = write_frames(
            str(path),
            (960, 540),
            fps=FPS,
            codec="libx264",
            pix_fmt_in="rgb24",
            pix_fmt_out="yuv420p",
            macro_block_size=2,
            output_params=["-movflags", "+faststart"],
        )
        self.stream.send(None)
        self.count = 0

    def frame(self, world, index):
        from ego5.visual import set_camera

        mj.mj_copyData(self.data, world.m, world.d)
        set_camera(world.m, world.key, world.task.first + index)
        mj.mj_forward(world.m, self.data)
        self.render.update_scene(self.data, camera="ego")
        self.stream.send(np.ascontiguousarray(self.render.render()))
        self.count += 1

    def close(self):
        try:
            self.stream.close()
        finally:
            self.render.close()


def simulate(key, mode="reference", out=None, video=False, variation=None):
    """One complete launch. Returns measured metrics, gates and the integrated qpos history."""
    if mode not in MODES:
        raise ValueError(mode)
    if video and out is None:
        raise ValueError("Video requires an output directory")
    detailed = video or mode.startswith("detailed")
    cut = mode in {"no_contact", "fine_cut", "detailed_cut"}
    rate = RATE * (2 if mode.startswith("fine") else 1)
    m, start = scene(key, detailed=detailed, rate=rate)
    if out is not None:
        out = Path(out) / key
        out.mkdir(parents=True, exist_ok=True)
    film = Recorder(m, out / (mode + ".mp4")) if video else None
    try:
        rec, q = summary(
            key,
            out,
            mode,
            rate=rate,
            cut=cut,
            miss=mode == "miss",
            pretty=detailed,
            save=out is not None,
            variation=variation,
            model=m,
            frame_callback=film.frame if film else None,
        )
    finally:
        if film:
            film.close()
    if mode != "miss":
        np.testing.assert_allclose(q[0], start, rtol=0, atol=1e-9)
    rec["geometry"] = "detailed" if detailed else "headless"
    if film:
        rec["video_frames"] = film.count
    if out is not None:
        dump(out / (mode + ".json"), rec)
    return rec, q


def verify(key, mode, rec):
    if (
        rec["invalid"]
        or any(rec["warnings"])
        or rec["peak_external"]
        or rec["peak_off_axis_drive"]
    ):
        raise RuntimeError(f"{key} {mode} invalid dynamics or unsupported assistance")
    if rec["intervals"] != TASKS[key].length * rec["rate"] // FPS:
        raise RuntimeError("Clock mismatch")
    if rec["success"] != (mode in PASS):
        raise RuntimeError(f"{key} {mode} unexpected outcome {rec['gates']}")
    if rec["cut_target_contact"] and rec["metrics"]["right_pair_peak_N"] > 1e-8:
        raise RuntimeError("Ablated object still loaded by the tool")
    if mode in PASS and not rec["temporal_fit"]:
        raise RuntimeError("Event timing check failed")
    if "video_frames" in rec and rec["video_frames"] != TASKS[key].length + 1:
        raise RuntimeError("Video frame clock mismatch")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "cases",
        nargs="*",
        metavar="C18..C22",
        help="Omit to replay five cases in sequence",
    )
    group = p.add_mutually_exclusive_group()
    group.add_argument("--mode", choices=MODES, default="reference")
    group.add_argument(
        "--suite",
        action="store_true",
        help="Reference, controls, step refinement and appearance checks",
    )
    p.add_argument(
        "--out",
        type=Path,
        help="Write raw full-rate NPZ and JSON per case and intervention",
    )
    p.add_argument(
        "--video",
        action="store_true",
        help="Record a 960x540 simulation MP4 with fitted camera",
    )
    args = p.parse_args()
    if args.video and (args.out is None or args.suite):
        p.error("--video requires --out and one mode")
    keys = args.cases or list(CASES)
    if any(k not in CASES for k in keys):
        p.error(f"Choose among {CASES}")
    if args.out and args.out.resolve().is_relative_to((ROOT / "rollouts").resolve()):
        p.error("Choose a new folder outside the archived rollouts")
    for key in keys:
        for mode in MODES if args.suite else [args.mode]:
            rec, _ = simulate(key, mode, args.out, args.video)
            verify(key, mode, rec)
            print(
                json.dumps(
                    {
                        "case": key,
                        "mode": mode,
                        "success": rec["success"],
                        "expected": mode in PASS,
                        "steps": TASKS[key].length,
                        "substeps": rec["intervals"],
                        "solver": rec["solver"],
                        "peak_touch_N": np.round(rec["peak_touch_N"], 5).tolist(),
                        "failed": [k for k, v in rec["gates"].items() if not v],
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()

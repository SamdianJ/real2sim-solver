"""Run strict GPU episodes or use hybrid-solver's rigid-scene-optimize adapter."""

from __future__ import annotations

import argparse
from pathlib import Path

import warp as wp

from ..paper_gym import AVAILABLE
from . import DEFAULT_PRESET, NATIVE_PRESET
from .bridge import PRESETS
from .measure import run


class StoneAdapter:
    scene = "stone"
    mode = "elliptic"
    geometry = "C10/full"
    control_hz = 25

    def __init__(self, device="cuda:0", reference_mode="paced", evaluator="window"):
        from rigid_optimizer import Candidate

        self.device = device
        if reference_mode not in ("success", "paced"):
            raise ValueError("expected a full positive demonstration")
        self.reference_mode = reference_mode
        self.evaluator = evaluator
        self.geometry = f"C10/full/{reference_mode}"
        self.baseline = Candidate("baseline", 0.5)
        self.candidates = [
            Candidate(k, 0.5, "off", ("--preset", k))
            for k in PRESETS
            if k != "baseline" and not PRESETS[k].condition_frames
        ]

    def run(self, candidate, seed, folder, reference, target):
        return run(
            folder,
            mode=self.reference_mode,
            evaluator=self.evaluator,
            settings=candidate.name,
            seed=seed,
            reference=reference,
            target=target,
            device=self.device,
        )

    def profile(self, seed, folder):
        return run(
            folder,
            mode=self.reference_mode,
            settings="baseline",
            seed=seed,
            profile=True,
            device=self.device,
            evaluator=self.evaluator,
        )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("run", "profile", "search"))
    cli.add_argument("--out", required=True, type=Path, help="fresh output folder")
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument(
        "--evaluator", choices=("reference", "window", "verify"), default="window"
    )
    cli.add_argument("--preset", default=DEFAULT_PRESET, choices=tuple(PRESETS))
    cli.add_argument("--modes", nargs="+", choices=AVAILABLE, default=["paced"])
    cli.add_argument(
        "--reference-mode",
        choices=("success", "paced"),
        default="paced",
        help="full action stream for profile/search. paced follows video timing",
    )
    cli.add_argument(
        "--only",
        nargs="+",
        choices=[
            k for k in PRESETS if k != "baseline" and not PRESETS[k].condition_frames
        ],
        help=f"search candidates. Defaults to {NATIVE_PRESET} only",
    )
    cli.add_argument("--repeats", type=int, default=1)
    cli.add_argument(
        "--limit",
        type=int,
        help="debug a prefix with run. Never passes full-task acceptance.",
    )
    cli.add_argument(
        "--probe", action="store_true", help="instrument substeps in run only"
    )
    cli.add_argument("--target", type=float, default=0.8)
    cli.add_argument(
        "--balance",
        action="store_true",
        help="independent GPU momentum audit, run only",
    )
    args = cli.parse_args()
    if args.command != "search" and (args.only or args.repeats != 1):
        cli.error("--only and --repeats are for search")
    if args.command != "run" and args.preset != DEFAULT_PRESET:
        cli.error("choose search candidates with --only. Profiling uses the baseline")
    if args.command == "run" and len(set(args.modes)) != len(args.modes):
        cli.error("duplicate --modes would overwrite a trial")
    if args.command == "run" and args.reference_mode != "paced":
        cli.error("choose replay streams with --modes when using run")
    if args.command != "run" and (
        args.limit is not None
        or args.probe
        or args.balance
        or args.evaluator == "verify"
        or args.modes != ["paced"]
    ):
        cli.error("profile and search use one complete --reference-mode")
    wp.config.log_level = wp.LOG_WARNING
    args.out.mkdir(exist_ok=False, parents=True)
    if args.command == "run":
        success = True
        for mode in args.modes:
            folder = args.out / mode
            folder.mkdir()
            row = run(
                folder,
                mode=mode,
                settings=args.preset,
                device=args.device,
                evaluator=args.evaluator,
                balance=args.balance,
                limit=args.limit,
                profile=args.probe,
            )
            success &= row["passed"] if args.limit is None else row["valid"]
        return 0 if success else 1
    try:
        from rigid_optimizer import Objective, Optimizer
    except ImportError:
        cli.error("add hybrid-solver/skills/rigid-scene-optimize/scripts to PYTHONPATH")
    optimizer = Optimizer(
        StoneAdapter(args.device, args.reference_mode, args.evaluator)
    )
    raw = args.out / "raw"
    if args.command == "profile":
        result = optimizer.profile(
            live=True, seed=0, workdir=raw, target_rtf=args.target
        )
        ok = result.data["passed"]
    else:
        result = optimizer.optimize(
            Objective(control_hz=25, target_rtf=args.target),
            only=args.only or [NATIVE_PRESET],
            seeds=(0,),
            repeats=args.repeats,
            workdir=raw,
        )
        ok = result.selected is not None
    result.export(args.out / "decision")
    print(result.text(), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

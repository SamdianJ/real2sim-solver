"""Instrument the last physical substep of each policy interval, for diagnosis only."""

from contextlib import ExitStack
from unittest.mock import patch

import numpy as np
import warp as wp
from mujoco_warp._src import collision_driver, constraint, forward, solver

PHASES = ("bridge", "forward", "collision", "constraint", "solver", "integration")


class Probe:
    """Re-capture one graph with external CUDA events, outside the timing trials."""

    def __init__(self, engine):
        if engine.settings.parallel:
            raise ValueError("additive phase timings require a serial CUDA stream")
        self.events = {}
        self.samples = []
        self.phases = []

        def mark(label):
            event = wp.Event(enable_timing=True)
            self.events[label] = event
            wp.record_event(event, external=True)

        def surround(module, name, label, once=False):
            native = getattr(module, name)

            def wrapped(*args, **kwargs):
                if once and label + "0" in self.events:
                    return native(*args, **kwargs)
                mark(label + "0")
                result = native(*args, **kwargs)
                mark(label + "1")
                return result

            stack.enter_context(patch.object(module, name, wrapped))

        with wp.ScopedDevice(engine.device), ExitStack() as stack:
            if engine.component_solve is not None:
                stack.enter_context(engine.component_solve.capture(engine.m, engine.d))
            if engine.jacobian is not None:
                stack.enter_context(engine.jacobian.capture())
            if engine.assembly is not None:
                stack.enter_context(engine.assembly.capture())
            if engine.directions is not None:
                stack.enter_context(engine.directions.capture())
            surround(collision_driver, "collision", "collision")
            surround(constraint, "make_constraint", "constraint")
            surround(solver, "solve", "solver")
            surround(solver, "_cholesky_factorize_solve", "initial_factor", once=True)
            surround(forward, "_forward", "dynamics")
            surround(forward, "implicit", "integration")
            with wp.ScopedCapture() as capture:
                mark("step0")
                engine._substep()
                mark("step1")
            engine.probe = capture.graph

    def sample(self, k, elapsed):
        def us(label):
            return 1000.0 * wp.get_event_elapsed_time(
                self.events[label + "0"], self.events[label + "1"]
            )

        total = us("step")
        row = {k: us(k) for k in ("collision", "constraint", "solver", "integration")}
        row["forward"] = (
            us("dynamics") - row["collision"] - row["constraint"] - row["solver"]
        )
        row["bridge"] = total - sum(row.values())
        name = (
            "draw"
            if k <= 220
            else "transfer"
            if k <= 450
            else "open"
            if k <= 990
            else "pack"
            if k <= 3193
            else "insert"
            if k <= 3879
            else "withdraw"
        )
        self.phases.append(name)
        self.samples.append(
            [
                k,
                1e6 * elapsed / 80,
                total,
                us("initial_factor"),
                *(row[p] for p in PHASES),
            ]
        )

    def summary(self, folder):
        raw = np.array(self.samples)
        np.savez_compressed(
            folder / "profile.npz",
            samples=raw,
            phases=self.phases,
            columns=["step", "loop_us", "gpu_us", "initial_factor_us", *PHASES],
        )
        out = []
        for name in ("all", *dict.fromkeys(self.phases)):
            values = raw if name == "all" else raw[np.array(self.phases) == name]
            _, loop, gpu, initial, *means = values.mean(axis=0)
            out.append(
                {
                    "phase": name,
                    "samples": len(values),
                    "loop_us": loop,
                    "gpu_us": gpu,
                    "initial_factor_us": initial,
                    **{
                        p + "_pct": 100 * t / gpu
                        for p, t in zip(PHASES, means, strict=True)
                    },
                }
            )
        return out

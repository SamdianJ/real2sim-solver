"""Optional synchronous diagnosis of bad CUDA steps for the learning example.

A healthy run never writes a fault file. The extra readback is strictly
opt-in and is excluded from benchmarks. Never turn an error into a reset
that is silently accepted by the optimizer.
"""

from pathlib import Path

import numpy as np
import warp as wp

from ..v41 import digest
from .bridge import versions
from .probe_window import _snapshot
from .stats import write


class CaptureFaults:
    def __init__(self, env, folder: Path, *, seed, preset, stages, horizon, updates):
        self.env = env
        self.folder = folder
        self.prior = wp.empty_like(env.engine.d.qpos)
        self.meta = {
            "schema": "C10/RejectedRollout-1",
            "seed": seed,
            "preset": preset,
            "horizon": horizon,
            "updates": updates,
            "worlds": env.count,
            "stages": list(stages),
            "versions": versions(),
            "initial_sha256": list(env.initial_sha256),
            "records": [],
        }

    def rejected(self, message):
        if self.meta["records"]:
            self.meta["error"] = str(message)
            write(self.folder / "rejected.json", self.meta)

    def step(self, j, action):
        env = self.env
        wp.copy(self.prior, env.engine.d.qpos)
        env._advance(action)
        flags = env.errors.numpy()
        score = env.score
        if flags.any():
            samples = score.samples.numpy()
            loads = score.loads.numpy()[:, :, :65]
            for w in np.flatnonzero(flags).tolist():
                self._save(j, action, w, int(flags[w]), samples, loads)
        wp.capture_launch(env.automatic)
        return env.engine.obs, score.reward, score.terminated, score.truncated, env.info

    def _save(self, j, action, w, flags, samples, loads):
        if not self.meta["records"]:
            self.folder.mkdir(parents=True, exist_ok=False)
        record = _snapshot(self.env, self.prior, w, samples, loads)
        path = self.folder / f"fault-{j}-{w}.npz"
        np.savez_compressed(
            path, **record, action=action[w].numpy(), final=self.env.final[w].numpy()
        )
        self.meta["records"].append(
            {
                "step": j,
                "world": w,
                "flags": flags,
                "file": path.name,
                "sha256": digest(path),
            }
        )
        write(self.folder / "rejected.json", self.meta)

"""Paired, synchronized measurements and physical witnesses for Stone."""

from __future__ import annotations

import json
import os
import time
from contextlib import ExitStack
from dataclasses import asdict
from hashlib import sha256
from threading import Event, Thread

import numpy as np
import pynvml as nv
import warp as wp

from ..invariants import fingerprint
from ..paper_gym import episode
from ..rollout import failure_witness
from . import DEFAULT_PRESET
from .bridge import versions
from .env import Batch
from .stats import distances, timing, write

CLOCK = time.perf_counter


class Monitor:
    """Match the adapter policy on NVML compute clients. Log desktop use separately."""

    def __init__(self, device):
        self.device = device
        self.samples = []
        self.stop = Event()
        self.thread = Thread(target=self._monitor, daemon=True)
        self.info = {"gpu": device.name, "monitor_samples": 0, "shared_gpu": None}

    def _monitor(self):
        try:
            nv.nvmlInit()
            handles = [
                nv.nvmlDeviceGetHandleByIndex(i) for i in range(nv.nvmlDeviceGetCount())
            ]
            own = os.getpid()
            # This worker only runs on one device. Require a unique PID match.
            live = [
                h
                for h in handles
                if own in {p.pid for p in nv.nvmlDeviceGetComputeRunningProcesses(h)}
            ]
            if len(live) != 1:
                return
            h = live[0]
            self.info.update(
                gpu=nv.nvmlDeviceGetName(h), driver=nv.nvmlSystemGetDriverVersion()
            )
            while not self.stop.is_set():
                clients = {p.pid for p in nv.nvmlDeviceGetComputeRunningProcesses(h)}
                if own in clients:
                    self.samples.append(
                        {
                            "t": CLOCK(),
                            "shared": len(clients) > 1,
                            "graphics": len(
                                nv.nvmlDeviceGetGraphicsRunningProcesses(h)
                            ),
                            "load_pct": nv.nvmlDeviceGetUtilizationRates(h).gpu,
                            "memory_MiB": nv.nvmlDeviceGetMemoryInfo(h).used / 2**20,
                            "clock_MHz": nv.nvmlDeviceGetClockInfo(h, nv.NVML_CLOCK_SM),
                            "temperature_C": nv.nvmlDeviceGetTemperature(
                                h, nv.NVML_TEMPERATURE_GPU
                            ),
                        }
                    )
                self.stop.wait(0.5)
        except nv.NVMLError as exc:
            self.info["monitor_error"] = str(exc)
        finally:
            try:
                nv.nvmlShutdown()
            except nv.NVMLError:
                pass

    def close(self):
        self.stop.set()
        self.thread.join()

    def finish(self, folder, t0, t1):
        self.close()
        samples = [s for s in self.samples if t0 <= s["t"] <= t1]
        for s in samples:
            s["t"] -= t0
        write(folder / "monitor.json", samples)
        if samples and "monitor_error" not in self.info:
            self.info.update(
                monitor_samples=len(samples),
                shared_gpu=any(s["shared"] for s in samples),
                shared_samples=sum(s["shared"] for s in samples),
                clock_median_MHz=float(np.median([s["clock_MHz"] for s in samples])),
                peak_usage_MiB=max(s["memory_MiB"] for s in samples),
            )
        return self.info


def snapshot(b, i=0):
    e = b.worlds[i]
    a, d = e.audit, e.data
    return {
        "time": e.steps * e.task.control_dt,
        "tray_xyz": d.xpos[a.tray_body].copy(),
        "box_xyz": d.xpos[a.box_ids].copy(),
        "qpos": d.qpos.copy(),
        "qvel": d.qvel.copy(),
        "tilt_deg": np.degrees(e.tilt),
        "touch": b.touch(i),
        "lifted": a.lifted.copy(),
        "delivered": a.delivered.copy(),
        "carried": a.carried.copy(),
        "packed": e.npacked,
        "stable": e.streak * e.task.control_dt,
        "open": e.open,
        "angles": e.angles.copy(),
        "diagonal": d.qpos[a.diag_ids].copy(),
        "seam_m": d.ten_length[a.seam_ids].copy(),
        "peak_N": a.interval_peak,
        "overlap_mm": 1e3 * a.interval_depth,
        "force_max": a.interval_max.copy(),
        "ft_local": d.sensordata.copy(),
        "ctrl": d.ctrl.copy(),
    }


def status(mode, doc, info, tr, events):
    expected = [(e["event"], e["box"]) for e in doc["mechanism_events"]]
    actual = [(e["event"], e["box"]) for e in events]
    matched = actual == expected and info["outcome"] == doc["info"]["outcome"]
    if mode in ("paced", "success"):
        return bool(matched and info["is_success"] and info["packed"] == 6)
    return bool(matched and expected and not info["is_success"])


def run(
    folder,
    mode="paced",
    settings=DEFAULT_PRESET,
    *,
    reference=None,
    profile=False,
    target=None,
    device="cuda:0",
    limit=None,
    seed=0,
    evaluator="window",
    balance=False,
):
    doc, ep, actions, ref = episode(mode)
    if seed != ep["seed"] or doc.get("mujoco") != "4.1.0":
        raise ValueError("the matched reference uses seed 0 and MuJoCo 4.1.0")
    if limit is not None:
        if not 1 <= limit <= len(actions):
            raise ValueError("invalid step limit")
        actions = actions[:limit]
    start = CLOCK()
    with (
        Batch(1, settings=settings, device=device, evaluator=evaluator) as b,
        ExitStack() as cleanup,
    ):
        s = b.engine
        e = b.worlds[0]
        if profile:
            from .profile import Probe

            probe = Probe(s)
        b.reset()
        for a in actions[:5]:
            b.step(a[None])
        obs, _ = b.reset()
        if balance:
            from .momentum import Momentum

            b.keep_samples = True
            closure = Momentum(b)
        frames = [snapshot(b)]
        times, errors, peaks, rewards, sensors = [], [], [], [], [obs[0]]
        monitor = Monitor(s.device)
        wp.synchronize_device(s.device)
        monitor.thread.start()
        cleanup.callback(monitor.close)
        begin = last = CLOCK()
        for k, a in enumerate(actions, 1):
            x, r, term, trunc, infos = b.step(a[None])
            if balance:
                closure.record(b)
            info = infos[0]
            frames.append(snapshot(b))
            sensors.append(x[0])
            rewards.append(r[0])
            errors.append([info["gpu_flags"], info["recorder_flags"]])
            peaks.append(
                [
                    info["peak_contacts"],
                    info["peak_constraints"],
                    info["peak_iterations"],
                ]
            )
            wp.synchronize_device(s.device)
            if target is not None:
                wait = begin + k * e.task.control_dt / target - CLOCK()
                if wait > 0:
                    time.sleep(wait)
            now = CLOCK()
            times.append(now - last)
            if profile:
                probe.sample(k, now - last)
            last = now
            if k % 500 == 0:
                print(
                    mode, settings, k, info["packed"], round(now - begin, 2), flush=True
                )
            if term[0] or trunc[0]:
                break
        telemetry = monitor.finish(folder, begin, last)
        tr = {k: np.array([f[k] for f in frames]) for k in frames[0]}
        events = failure_witness(tr)
        periods = np.asarray(times)
        errors, peaks = np.array(errors), np.array(peaks)
        np.savez_compressed(
            folder / "trace.npz",
            **tr,
            action=actions[: len(times)],
            proprio=sensors,
            reward=rewards,
            flags=errors,
            peaks=peaks,
            period_s=periods,
        )
        overflow = int(np.count_nonzero(errors.any(axis=1)))
        valid = bool(
            not overflow
            and info["integrity"]
            and not e.audit.applied_force
            and np.isfinite(tr["qpos"]).all()
            and np.isfinite(tr["qvel"]).all()
            and np.isfinite(sensors).all()
            and e.audit.samples == e.steps * s.steps
        )
        end_matches = bool(term[0]) == bool(ref["terminated"][-1]) and bool(
            trunc[0]
        ) == bool(ref["truncated"][-1])
        passed = (
            valid
            and limit is None
            and len(times) == doc["steps"]
            and end_matches
            and status(mode, doc, info, tr, events)
        )
        raw_dt = float(s.m.opt.timestep.numpy()[0])
        if raw_dt != float(np.float32(e.model.opt.timestep)):
            raise RuntimeError("GPU timestep differs from the configured physics step")
        row = {
            "passed": passed,
            "valid": valid,
            "scenario": mode,
            "preset": settings,
            "evaluator": evaluator,
            "versions": versions(),
            "setup_s": begin - start,
            "engine_build_s": s.build_s,
            "settings": asdict(s.settings),
            "mapping": s.bridge.mapping,
            "control_hz": 25,
            "dt_ms": float(e.model.opt.timestep) * 1000,
            "cuda_dt_s": raw_dt,
            "steps": e.audit.samples,
            "control_steps": e.steps,
            "reduction": "off",
            "collision_updates": e.audit.samples
            if s.m.opt.run_collision_detection
            else 0,
            "boundary_forwards": e.steps,
            "instrumented": bool(profile or balance or evaluator == "verify"),
            "terminated": bool(term[0]),
            "truncated": bool(trunc[0]),
            "termination_match": end_matches,
            "demonstration_cut": bool(
                len(times) == doc["steps"] and not (term[0] or trunc[0])
            ),
            "event_match": status(mode, doc, info, tr, events),
            "reference_steps": doc["steps"],
            "overflow": overflow,
            "gpu_flags": int(np.bitwise_or.reduce(errors[:, 0])),
            "recorder_flags": int(np.bitwise_or.reduce(errors[:, 1])),
            "peak_contacts": int(peaks[:, 0].max()),
            "peak_constraints": int(peaks[:, 1].max()),
            "peak_iterations": int(peaks[:, 2].max()),
            "measured_task_s": e.steps * e.task.control_dt,
            "info": info,
            "events": events,
            "initial_sha256": sha256(b.start.state.tobytes()).hexdigest(),
            "scene_sha256": fingerprint(e.task),
            "action_sha256": sha256(actions[: e.steps].tobytes()).hexdigest(),
            "audit": e.audit.report(),
            **telemetry,
            **timing(periods),
        }
        if target is not None:
            late = (
                periods.cumsum()
                - np.arange(1, len(periods) + 1) * e.task.control_dt / target
            )
            row.update(
                on_time_pct=float(100 * (late <= 0).mean()),
                max_late_ms=float(1000 * np.maximum(late, 0).max()),
            )
        if reference is not None:
            base = json.loads((reference / "result.json").read_text())
            paired = all(
                base[k] == row[k]
                for k in ("initial_sha256", "scene_sha256", "action_sha256", "steps")
            )
            row["paired"] = paired
            if paired:
                with np.load(reference / "trace.npz", allow_pickle=False) as other:
                    row.update(distances(tr, other))
            else:
                row["valid"] = False
                row["passed"] = False
        if profile:
            row["phases"] = probe.summary(folder)
        if s.directions is not None:
            total, skipped = map(int, s.directions.counts.numpy()[0])
            row["newton_iterations"] = total
            row["unused_directions_skipped"] = skipped
        if s.frames is not None:
            row["sat_frame_completions"] = int(s.frames.counts.numpy()[0])
            row["hull_frame_completions"] = int(s.frames.hull_counts.numpy()[0])
        if s.search_counts is not None:
            row["recovered_pairs"] = int(s.search_counts.recovered.numpy()[0])
            row["replaced_pairs"] = int(s.search_counts.replaced.numpy()[0])
        if balance:
            row["momentum"] = closure.finish(folder)
            if not row["momentum"]["finite"] or (
                s.frames is not None and row["momentum"]["zero_normal_rows"]
            ):
                row["valid"] = row["passed"] = False
        write(folder / "result.json", row)
    print(
        mode,
        settings,
        "passed",
        row["passed"],
        "RTF",
        round(row["rtf"], 3),
        "P95",
        round(row["p95_period_ms"], 2),
        "shared",
        row["shared_gpu"],
        flush=True,
    )
    return json.loads((folder / "result.json").read_text())

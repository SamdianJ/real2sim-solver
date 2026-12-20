"""A version-checked Newton coordinate bridge with native Stone dynamics.

Newton 1.9's MJCF importer accepts scalar joint stiffness only. Build the
kinematic layout from a scalarized in-memory copy, verify the exported
coordinate maps and use the *original* compiled MJCF for all dynamics.
Never feed the metadata-only export back into the physical solver.
"""

from __future__ import annotations

import dataclasses
import warnings
import xml.etree.ElementTree as ET

import mujoco as mj
import mujoco_warp as mw
import newton
import numpy as np
import warp as wp

from ..scene import build_xml


@dataclasses.dataclass(frozen=True)
class Settings:
    direct: bool = False  # native MJWarp substeps, sync Newton at policy rate
    sensor_boundary: bool = False
    warm_only: bool = False
    discard_visuals: bool = False
    resident: bool = False
    loop: bool = False
    parallel: bool = False
    split_ccd: bool = False
    separate_mesh: bool = False
    overlap_constraints: bool = False
    ccd_threads: int = 64
    condition_frames: bool = False
    retry_epa: bool = False
    multi_axis: bool = False
    mesh_depth: bool = False
    submicron: bool = False
    full_sat: bool = False
    axis_retry: bool = False
    bidirectional: bool = False
    complete_frames: bool = False
    hull_frames: bool = False
    orient_frames: bool = False
    prepare_mass: bool = False
    components: bool = False
    schur: bool = False
    core: bool = False
    inplace: bool = False
    panels: bool = False
    tiled: bool = False
    symbolic: bool = False
    scheduled: bool = False
    grouped_pairs: bool = False
    assembly: bool = False
    deterministic: bool = False
    baked: bool = False
    final_direction: bool = True
    early_exit: bool = False
    line_threads: int = 32
    nconmax: int = 384
    njmax: int = 1280
    tolerance: float | None = None
    broadphase: str = "NXN"

    def __post_init__(self):
        if self.loop and not self.resident:
            raise ValueError("conditional graphs require resident temporary arrays")
        if self.parallel and not (
            self.resident and self.sensor_boundary and self.warm_only and not self.loop
        ):
            raise ValueError(
                "parallel streams require resident, boundary-only, warm substeps without the outer graph loop"
            )
        if self.schur and not self.components:
            raise ValueError("Schur reduction requires the component solver")
        if self.split_ccd and not self.parallel:
            raise ValueError("split convex collision requires parallel streams")
        if self.separate_mesh and not self.split_ccd:
            raise ValueError("independent mesh stream requires split convex collision")
        if self.overlap_constraints and not self.parallel:
            raise ValueError("overlapping constraints require parallel streams")
        if self.ccd_threads not in (1, 2, 4, 8, 16, 32, 64):
            raise ValueError("unsupported narrow-phase block size")
        if self.condition_frames and not self.separate_mesh:
            raise ValueError("contact frame test requires the three native CCD streams")
        if self.retry_epa and not self.condition_frames:
            raise ValueError("EPA retry requires conditioned contact frames")
        if self.mesh_depth and not self.multi_axis:
            raise ValueError("mesh depth checks require the instrumented EPA launcher")
        if self.submicron and not self.mesh_depth:
            raise ValueError("submicron checks require mesh depth confirmation")
        if self.full_sat and not self.mesh_depth:
            raise ValueError("full SAT requires mesh depth confirmation")
        if self.bidirectional and not (
            self.full_sat and self.axis_retry and self.submicron
        ):
            raise ValueError(
                "two-sided depth correction requires complete SAT and directed contact search"
            )
        if self.axis_retry and not self.multi_axis:
            raise ValueError("SAT-directed retry requires principal-axis searches")
        if self.multi_axis and not (self.retry_epa and self.orient_frames):
            raise ValueError(
                "multi-axis confirmation requires EPA retry and a final orientation check"
            )
        if self.hull_frames and not self.complete_frames:
            raise ValueError("large hull handling requires contact frame completion")
        if self.orient_frames and not self.complete_frames:
            raise ValueError("orientation checks require contact frame completion")
        if self.complete_frames and not self.retry_epa:
            raise ValueError("frame completion requires conditioned EPA")
        if self.prepare_mass and not self.parallel:
            raise ValueError("early mass factorization requires parallel streams")
        if self.core and not self.schur:
            raise ValueError("the fast core solver requires Schur reduction")
        if self.inplace and not self.core:
            raise ValueError("in-place factorization requires the fast core solver")
        if self.panels and not self.inplace:
            raise ValueError("register panels require in-place factorization")
        if self.tiled and not self.panels:
            raise ValueError("tiled elimination requires the register panels")
        if self.symbolic and not self.tiled:
            raise ValueError("structural Schur planning requires tiled elimination")
        if self.scheduled and not (self.symbolic and self.assembly):
            raise ValueError("scheduled elimination requires symbolic sparse assembly")
        if self.grouped_pairs and not self.split_ccd:
            raise ValueError("pair grouping requires separate convex streams")
        if self.assembly and not self.inplace:
            raise ValueError("sparse initialization requires a fresh in-place Hessian")
        if self.deterministic and (self.components or self.parallel or self.resident):
            raise ValueError(
                "deterministic diagnostics require native MJWarp buffers and reductions"
            )
        if self.baked and not self.components:
            raise ValueError("baked contact paths require a component fault register")
        if not self.final_direction and not (self.resident and self.schur):
            raise ValueError("conditional directions require resident Schur storage")
        if self.early_exit and self.final_direction:
            raise ValueError("early exit requires conditional directions")
        if self.line_threads not in (32, 64, 128, 256, 512):
            raise ValueError("invalid Stone linesearch block width")
        if self.sensor_boundary and not self.direct:
            raise ValueError("boundary sensors require the direct substep path")
        if self.tolerance is not None and not (0 < self.tolerance < 1):
            raise ValueError("invalid tolerance")
        if self.nconmax <= 0 or self.njmax <= 0:
            raise ValueError("invalid capacity")


PRESETS = {
    "baseline": Settings(),
    "direct": Settings(direct=True),
    "boundary": Settings(direct=True, sensor_boundary=True),
    "warm": Settings(direct=True, sensor_boundary=True, warm_only=True),
    "compact": Settings(
        direct=True, sensor_boundary=True, warm_only=True, nconmax=256, njmax=896
    ),
}


PRESETS["headless"] = dataclasses.replace(PRESETS["compact"], discard_visuals=True)
PRESETS["stable"] = dataclasses.replace(
    PRESETS["headless"], line_threads=256, deterministic=True
)
PRESETS["islands"] = dataclasses.replace(PRESETS["headless"], components=True)


PRESETS["schur"] = dataclasses.replace(PRESETS["islands"], schur=True)


PRESETS["resident"] = dataclasses.replace(PRESETS["schur"], resident=True)
PRESETS["loop"] = dataclasses.replace(PRESETS["resident"], loop=True)
PRESETS["streams"] = dataclasses.replace(PRESETS["resident"], parallel=True)
PRESETS["core"] = dataclasses.replace(PRESETS["resident"], core=True)
PRESETS["parallel"] = dataclasses.replace(PRESETS["streams"], core=True)
PRESETS["paths"] = dataclasses.replace(PRESETS["core"], baked=True)
PRESETS["combined"] = dataclasses.replace(PRESETS["parallel"], baked=True)
PRESETS["guard"] = dataclasses.replace(PRESETS["combined"], final_direction=False)
for threads in (64, 128, 256, 512):
    PRESETS[f"ls{threads}"] = dataclasses.replace(
        PRESETS["guard"], line_threads=threads
    )

PRESETS["early"] = dataclasses.replace(PRESETS["ls256"], early_exit=True)
PRESETS["split"] = dataclasses.replace(PRESETS["ls256"], split_ccd=True)
PRESETS["inplace"] = dataclasses.replace(PRESETS["ls256"], inplace=True)
PRESETS["panels"] = dataclasses.replace(PRESETS["inplace"], panels=True)
PRESETS["batch"] = dataclasses.replace(PRESETS["panels"], split_ccd=True)
PRESETS["sparse"] = dataclasses.replace(PRESETS["panels"], assembly=True)
PRESETS["fused"] = dataclasses.replace(PRESETS["batch"], assembly=True)
PRESETS["inertia"] = dataclasses.replace(PRESETS["fused"], prepare_mass=True)
PRESETS["tiles"] = dataclasses.replace(PRESETS["fused"], tiled=True)
PRESETS["pipeline"] = dataclasses.replace(PRESETS["inertia"], tiled=True)
PRESETS["triple"] = dataclasses.replace(PRESETS["pipeline"], separate_mesh=True)
PRESETS["warp32"] = dataclasses.replace(PRESETS["triple"], ccd_threads=32)
PRESETS["overlap"] = dataclasses.replace(PRESETS["triple"], overlap_constraints=True)
PRESETS["overlap32"] = dataclasses.replace(PRESETS["warp32"], overlap_constraints=True)
# The native CCD kernel has one independent thread per candidate. Smaller
# blocks distribute the few highly divergent pairs over more SMs. GJK, EPA,
# manifold clipping and the number of candidates remain native.
for threads in (1, 2, 4, 8, 16):
    PRESETS[f"ccd{threads}"] = dataclasses.replace(
        PRESETS["overlap32"], ccd_threads=threads
    )
PRESETS["symbolic"] = dataclasses.replace(PRESETS["ccd2"], symbolic=True)
PRESETS["symbolic32"] = dataclasses.replace(PRESETS["warp32"], symbolic=True)
PRESETS["conditioned"] = dataclasses.replace(PRESETS["symbolic"], condition_frames=True)
PRESETS["conditioned32"] = dataclasses.replace(PRESETS["warp32"], condition_frames=True)
PRESETS["robust"] = dataclasses.replace(PRESETS["conditioned"], retry_epa=True)
PRESETS["resolved"] = dataclasses.replace(PRESETS["robust"], complete_frames=True)
# At high world counts there are enough independent convex candidates to
# fill the SMs without splitting a warp into many small blocks. Only the
# launch width differs from the validated single-world path.
for threads in (8, 16, 32, 64):
    PRESETS[f"batch{threads}"] = dataclasses.replace(
        PRESETS["resolved"], ccd_threads=threads
    )
PRESETS["hulls"] = dataclasses.replace(PRESETS["resolved"], hull_frames=True)
PRESETS["hulls64"] = dataclasses.replace(PRESETS["batch64"], hull_frames=True)
PRESETS["convex"] = dataclasses.replace(
    PRESETS["hulls"], orient_frames=True, multi_axis=True
)
PRESETS["convex64"] = dataclasses.replace(PRESETS["convex"], ccd_threads=64)
PRESETS["scheduled"] = dataclasses.replace(PRESETS["convex64"], scheduled=True)
PRESETS["cohort64"] = dataclasses.replace(PRESETS["scheduled"], grouped_pairs=True)
for old, new in (
    ("convex", "checked"),
    ("convex64", "checked64"),
    ("cohort64", "grouped"),
):
    PRESETS[new] = dataclasses.replace(PRESETS[old], mesh_depth=True)

# Hold the collision implementation, graph streams, buffers, actuator
# path and precision fixed. This is the stock Newton linear algebra
# control for convex, separate from the unmodified end-to-end baseline.
PRESETS["convex_stock"] = dataclasses.replace(
    PRESETS["convex"],
    components=False,
    schur=False,
    core=False,
    inplace=False,
    panels=False,
    tiled=False,
    symbolic=False,
    assembly=False,
    baked=False,
    final_direction=True,
)
PRESETS["checked_stock"] = dataclasses.replace(PRESETS["convex_stock"], mesh_depth=True)
for old, new in (
    ("checked", "precise"),
    ("checked64", "precise64"),
    ("grouped", "precise_grouped"),
    ("checked_stock", "precise_stock"),
):
    PRESETS[new] = dataclasses.replace(PRESETS[old], submicron=True)
    PRESETS[new.replace("precise", "sat")] = dataclasses.replace(
        PRESETS[new], full_sat=True
    )
    PRESETS[new.replace("precise", "sat_axis")] = dataclasses.replace(
        PRESETS[new], full_sat=True, axis_retry=True
    )
    PRESETS[new.replace("precise", "sat_bidir")] = dataclasses.replace(
        PRESETS[new.replace("precise", "sat_axis")], bidirectional=True
    )


def versions():
    return {
        "mujoco": mj.__version__,
        "runtime": mj.mj_versionString(),
        "mjwarp": mw.__version__,
        "newton": newton.__version__,
        "warp": wp.__version__,
    }


def require_cuda(device):
    v = versions()
    if tuple(v.values()) != ("4.1.0", "4.1.0", "4.1.0", "1.9.0", "1.20.1"):
        raise RuntimeError(f"untested solver ABI {v}. Install requirements-gpu.txt")
    wp.init()
    if not wp.is_cuda_available() or not wp.get_device(device).is_cuda:
        raise RuntimeError(
            "Stone GPU requires CUDA. Use StonePackingGusset-v0 for CPU."
        )


def check_coefficients(src, model):
    """Audit the physical model on the selected device, after translation."""
    fields = (
        "jnt_stiffness",
        "jnt_stiffnesspoly",
        "qpos_spring",
        "tendon_stiffness",
        "tendon_damping",
        "tendon_lengthspring",
        "tendon_frictionloss",
        "dof_armature",
        "dof_damping",
        "dof_frictionloss",
        "eq_type",
        "eq_data",
        "eq_solimp",
        "eq_solref",
        "geom_bodyid",
        "geom_contype",
        "geom_conaffinity",
        "geom_friction",
        "geom_solref",
        "geom_solimp",
        "pair_friction",
        "pair_solref",
        "pair_solimp",
        "body_mass",
        "body_inertia",
        "actuator_gainprm",
        "actuator_biasprm",
        "sensor_type",
    )
    for name in fields:
        device = getattr(model, name).numpy()
        reference = getattr(src, name).astype(device.dtype, copy=False)
        np.testing.assert_array_equal(device.ravel(), reference.ravel(), err_msg=name)
    return {"verified_model_arrays": list(fields), "coefficient_cast_exact": True}


def layout(task, count, device):
    root = ET.fromstring(build_xml(task))
    for j in root.iter("joint"):
        if len(j.get("stiffness", "").split()) > 1:
            j.set("stiffness", "0")
    src = newton.ModelBuilder(up_axis=newton.Axis.Z)
    src.add_mjcf(
        ET.tostring(root, encoding="unicode"),
        ctrl_direct=True,
        parse_visuals=False,
        parse_cameras=False,
        parse_sites=True,
    )
    builder = newton.ModelBuilder(up_axis=newton.Axis.Z)
    builder.replicate(src, copy_count=count)
    return builder.finalize(device=device)


def check_mapping(src, solver):
    export = solver.mj_model
    for name in ("nq", "nv", "nu", "njnt", "nbody", "ntendon", "neq", "npair"):
        if getattr(src, name) != getattr(export, name):
            raise RuntimeError(f"Newton changed {name}")
    for name in (
        "body_parentid",
        "jnt_type",
        "jnt_bodyid",
        "jnt_qposadr",
        "jnt_dofadr",
        "actuator_trntype",
        "actuator_trnid",
    ):
        np.testing.assert_array_equal(
            getattr(src, name), getattr(export, name), err_msg=name
        )
    for name in ("qpos0", "actuator_ctrlrange", "actuator_gainprm"):
        np.testing.assert_allclose(
            getattr(src, name),
            getattr(export, name),
            atol=1e-6,
            rtol=1e-6,
            err_msg=name,
        )
    for i in range(src.nbody):
        if not export.body(i).name.endswith(src.body(i).name):
            raise RuntimeError(f"body order differs at {i}")
    np.testing.assert_array_equal(
        solver.mjc_actuator_to_newton_idx.numpy(), np.arange(src.nu)
    )
    np.testing.assert_array_equal(
        solver.mjc_actuator_ctrl_source.numpy(), np.ones(src.nu, int)
    )
    return {
        "nonlinear_joints": int(
            np.count_nonzero(np.any(src.jnt_stiffnesspoly != 0, axis=-1))
        ),
        "imported_nonlinear_joints": int(
            np.count_nonzero(np.any(export.jnt_stiffnesspoly != 0, axis=-1))
        ),
        "sensors": int(src.nsensor),
        "imported_sensors": int(export.nsensor),
        "nbody": src.nbody,
        "nq": src.nq,
        "nv": src.nv,
        "nu": src.nu,
        "neq": src.neq,
        "ntendon": src.ntendon,
        "npair": src.npair,
        "geometry": src.ngeom,
    }


class Bridge:
    """Newton Control, Model and State with MJWarp owning the integration state.

    Pin Newton 1.9 because the two coordinate-bridge methods are internal.
    Calling notify_model_changed() would re-export lossy data. Rebuild the
    bridge for a different model instead.
    """

    def __init__(self, env, count, settings, device):
        src = env.model
        self.model = layout(env.task, count, device)
        with warnings.catch_warnings():
            # update_data_interval=0 keeps warm starts and the physical state
            # in MJWarp. Revisit on upgrading Newton.
            warnings.filterwarnings(
                "ignore", message="SolverMuJoCo update_data_interval is deprecated.*"
            )
            solver = newton.solvers.SolverMuJoCo(
                self.model,
                update_data_interval=0,
                disable_sensors=False,
                kinematic_switchable_roots=False,
                # The layout export has a different collision mask. Let
                # Newton size its temporary contact pool automatically.
                nconmax=None,
                njmax=settings.njmax,
                use_mujoco_contacts=True,
                run_qacc_smooth=not settings.warm_only,
            )
        self.mapping = check_mapping(src, solver)
        self.solver = solver
        if settings.discard_visuals:
            from .geometry import headless

            src, initial, geom_ids = headless(env)
        else:
            initial, geom_ids = env.data, np.arange(src.ngeom, dtype=np.int32)
        self.geom_ids = wp.array(geom_ids, dtype=int)
        self.mapping["integrated_geoms"] = src.ngeom
        self.mapping["metadata_naconmax"] = solver.mjw_data.naconmax
        solver.mj_model = src
        solver.mjw_model = self.m = mw.put_model(src)
        if settings.deterministic:
            self.m.opt.deterministic = int(mw.DeterminismType.ALL)
        self.mapping.update(check_coefficients(src, self.m))
        solver.mjw_data = self.d = mw.put_data(
            src, initial, nworld=count, nconmax=settings.nconmax, njmax=settings.njmax
        )
        self.mapping["naconmax"] = self.d.naconmax
        self.mapping["njmax"] = self.d.njmax
        self.m.opt.run_qacc_smooth = not settings.warm_only
        self.m.block_dim.linesearch_iterative = settings.line_threads
        self.m.block_dim.convex_ccd = settings.ccd_threads
        self.m.opt.broadphase = mw.BroadphaseType[settings.broadphase]
        if settings.tolerance is not None:
            self.m.opt.tolerance.fill_(settings.tolerance)
        self.mapping["cpu_tolerance"] = float(src.opt.tolerance)
        self.mapping["gpu_tolerance"] = float(self.m.opt.tolerance.numpy()[0])
        self.mapping["gpu_iterations"] = int(self.m.opt.iterations)
        self.mapping["gpu_determinism"] = int(self.m.opt.deterministic)
        self.streams = None
        if settings.parallel:
            from .streams import Streams

            self.streams = Streams(
                self.m,
                self.d,
                split=settings.split_ccd,
                separate_mesh=settings.separate_mesh,
                prepare_mass=settings.prepare_mass,
                overlap_constraints=settings.overlap_constraints,
                grouped_pairs=settings.grouped_pairs,
            )
        if (
            not self.m.opt.run_collision_detection
            or src.opt.integrator != mj.mjtIntegrator.mjINT_IMPLICITFAST
        ):
            raise RuntimeError("expected per-step MJWarp contacts and implicitfast")
        self.control = self.model.control()
        self.ctrl = self.control.mujoco.ctrl.reshape((count, src.nu))
        wp.copy(self.ctrl, self.d.ctrl)
        self.state = self.model.state()
        self._prev = self.model.state()
        self.sync()
        xyz = self.state.body_q.numpy().reshape(count, -1, 7)[:, :, :3]
        self.mapping["reset_fk_max_m"] = float(
            np.max(abs(xyz - env.data.xpos[None, 1:]))
        )
        if self.mapping["reset_fk_max_m"] > 2e-6:
            raise RuntimeError("Newton FK mismatch at reset")
        if settings.direct:
            # ctrl_direct and identity permutation are checked above. The
            # solver reads the exact buffer owned by the Newton Control.
            self.d.ctrl = self.ctrl

    def sync(self):
        self.solver._update_newton_state(
            self.model, self.state, self.d, state_prev=self._prev
        )

    def integrate(self, settings, dt):
        if not settings.direct:
            self.solver.step(self._prev, self.state, self.control, None, dt)
        elif self.streams is not None:
            self.streams.step(self.m, self.d)
        elif settings.sensor_boundary:
            # Our F/T outputs are read only at 25 Hz. No control callback or
            # force depends on these sensors, and forward() runs at every read.
            from mujoco_warp._src import forward

            forward._forward(self.m, self.d, skip_sensor=True)
            forward.implicit(self.m, self.d)
        else:
            self.solver._mujoco_warp_step()

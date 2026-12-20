"""Capture MJWarp smooth dynamics alongside independent contact work.

The 4.1 path here applies to the unmodified Stone mechanical topology. A
boundary forward always runs all sensors through native MJWarp. Only the 80
intermediate dynamics calls can be reordered. Device-side fences in the graph
make collision wait for current geoms, constraints wait for current kinematics,
and Newton wait for both the forces and the contact Jacobian.
"""

from unittest.mock import patch

import warp as wp
from mujoco_warp._src import (
    collision_convex,
    collision_driver,
    constraint,
    derivative,
    forward,
    smooth,
    solver,
    types,
)

from .components import LOCK


class ConvexStreams:
    """Run disjoint groups of original 4.1 GJK/EPA kernels concurrently.

    The groups read the same broad-phase candidates. EPA counters,
    vertices, faces and clipping workspaces must be separate because the
    native launcher normally reuses those offsets between shape types.
    The native contact append and overflow bits are atomic. Constraints
    must wait on all groups before reading any contacts.
    """

    def __init__(self, m, d, separate_mesh=False):
        if (
            m.opt.broadphase != types.BroadphaseType.NXN
            or m.nflex
            or m.has_sdf_geom
            or m.flg_surfacevel
            or m.callback.contactfilter
            or m.opt.deterministic
            or m.opt.enableflags
            or m.opt.disableflags
        ):
            raise ValueError("expected the native C10 convex collision path")
        convex, primitives = collision_driver._collision_table_pairs(m)
        geom = types.GeomType
        count = collision_convex._convex_scratch_dims
        index = collision_convex.upper_trid_index
        if any(
            m.geom_pair_type_count[index(len(geom), a.value, b.value)]
            for a, b in primitives
        ):
            raise ValueError("unexpected primitive geometry pair")
        independent = [(geom.BOX, geom.MESH)]
        if separate_mesh:
            independent.append((geom.MESH, geom.MESH))
        self.other = [x for x in convex if x not in independent]
        full = count(m, convex)
        parts = [count(m, [pair]) for pair in independent] + [count(m, self.other)]
        if (
            min(p[0] for p in parts) == 0
            or sum(p[0] for p in parts) != full[0]
            or any(p[1:] != full[1:] for p in parts)
        ):
            raise ValueError("splitting collision types changed native CCD settings")
        self.grouping = None
        self.main = collision_driver.prepare_collision_context(m, d)
        self.peers = []
        for pair in independent:
            peer = collision_driver.prepare_collision_context(m, d)
            for name in ("collision_pair", "collision_pairid", "collision_worldid"):
                setattr(peer, name, getattr(self.main, name))
            self.peers.append((wp.Stream(device=d.qpos.device), peer, [pair]))

    def step(self, m, d):
        d.ncollision.zero_()
        d.nacon.zero_()
        if self.grouping is None:
            collision_driver.nxn_broadphase(m, d, self.main)
        else:
            self.grouping.find(m, d, self.main)
        for stream, peer, pairs in self.peers:
            with wp.ScopedStream(stream, sync_enter=True, sync_exit=False):
                collision_convex.convex_narrowphase(m, d, peer, pairs)
        collision_convex.convex_narrowphase(m, d, self.main, self.other)
        for stream, _, _ in self.peers:
            wp.get_stream().wait_stream(stream)


class PreparedMass:
    """Factor M - dt * d(smooth force)/dv while contacts are being solved.

    On C10 the full damped mass matrix consists of 23 tree blocks. The
    right-hand side Ma needs the current solve, the matrix does not. All
    coefficients (including tendon and actuator damping) are recomputed
    at each substep by native MJWarp kernels.
    """

    def __init__(self, m, d):
        if (
            m.opt.integrator != types.IntegratorType.IMPLICITFAST
            or m.body_freeadr.size
            or m.opt.enableflags
            or m.opt.disableflags
            or m.nflex
            or m.has_fluid
            or m.nhistory
            or d.qLD.shape[1] != m.qLD_block_total
            or [(t.size, t.adr.size) for t in m.M_tiles] != [(10, 20), (14, 2), (40, 1)]
        ):
            raise ValueError(
                "expected 23 damped mass blocks and no isolated free bodies"
            )
        self.side = wp.Stream(device=d.qpos.device)
        self.matrix = wp.empty_like(d.M)
        self.factor = wp.empty_like(d.qLD)
        self.diagonal = wp.empty_like(d.qLDiagInv)
        self.acceleration = wp.empty_like(d.qacc)

    def begin(self, m, d):
        with wp.ScopedStream(self.side, sync_enter=True, sync_exit=False):
            derivative.deriv_smooth_vel(m, d, self.matrix)
            smooth._factor_blocks(m, d, self.matrix, self.factor, self.diagonal)

    def contacts(self, m, d):
        # Warp pauses the outer graph to build the conditional Newton loop.
        # All side streams must have rejoined by then. The initial constraint
        # forces and gradient are independent of the damped inertia factors.
        with LOCK:
            native = solver._update_gradient
            joined = False

            def gradient(model, data, *args, **kwargs):
                nonlocal joined
                result = native(model, data, *args, **kwargs)
                if model is m and data is d and not joined:
                    wp.get_stream().wait_stream(self.side)
                    joined = True
                return result

            with patch.object(solver, "_update_gradient", gradient):
                solver.solve(m, d)
            if not joined:
                raise RuntimeError("missing join before the conditional Newton loop")

    def solve(self, m, d, *, joined=False):
        if not joined:
            wp.get_stream().wait_stream(self.side)
        smooth.solve_LD(m, d, self.factor, self.diagonal, self.acceleration, d.efc.Ma)
        return self.acceleration


class Streams:
    def __init__(
        self,
        m,
        d,
        *,
        split=False,
        separate_mesh=False,
        prepare_mass=False,
        overlap_constraints=False,
        grouped_pairs=False,
    ):
        # Body and adhesion transmissions read contact data during the
        # smooth branch. Exclude these and all untested force callbacks.
        if (
            m.nflex
            or m.nacttrnbody
            or m.nplastic
            or m.opt.enableflags
            or m.opt.disableflags
            or m.callback.control
            or m.callback.passive
            or m.opt.run_rne_postconstraint
            or not m.opt.run_collision_detection
            or not forward.needs_eq_com_vel(m)
            or not smooth.skip_qacc_smooth(m, d)
            or m.opt.integrator != types.IntegratorType.IMPLICITFAST
            or (m.nv, m.ntendon, m.neq, m.nu) != (268, 124, 18, 14)
        ):
            raise ValueError("requires the regular C10 implicitfast mechanical scene")
        self.contacts = wp.Stream(device=d.qpos.device)
        self.constraints = (
            wp.Stream(device=d.qpos.device) if overlap_constraints else self.contacts
        )
        self.convex = ConvexStreams(m, d, separate_mesh) if split else None
        if grouped_pairs:
            from .cohorts import Cohorts

            self.convex.grouping = Cohorts(m, d)
        self.mass = PreparedMass(m, d) if prepare_mass else None

    def make_constraint(self, m, d):
        if self.contacts is self.constraints:
            constraint.make_constraint(m, d)
            return
        # In MJWarp 4.1 the equalities, friction and limits require com_vel
        # but no contacts. Keep their native order. Fence all CCD producers
        # immediately before the first contact read, including the nacon count.
        with LOCK:
            native = wp.launch
            init = constraint._efc_contact_init(
                m.opt.cone, m.is_sparse, True, m.flg_adhesion
            )
            joined = False

            def dispatch(*args, **kwargs):
                nonlocal joined
                fn = args[0] if args else kwargs.get("kernel")
                inputs = kwargs.get("inputs", ())
                if fn is init and len(inputs) == 15 and inputs[7] is d.nacon:
                    if joined or inputs[8] is not d.contact.dist:
                        raise RuntimeError("unexpected 4.1 contact initialization")
                    wp.get_stream().wait_stream(self.contacts)
                    joined = True
                return native(*args, **kwargs)

            with patch.object(wp, "launch", dispatch):
                constraint.make_constraint(m, d)
            if not joined:
                raise RuntimeError("missing wait before reading collision results")

    def step(self, m, d):
        smooth.kinematics(m, d)
        with wp.ScopedStream(self.contacts, sync_enter=True, sync_exit=False):
            if self.convex is not None:
                self.convex.step(m, d)
            else:
                collision_driver.collision(m, d)
        smooth.com_pos(m, d)
        smooth.camlight(m, d)
        smooth.tendon(m, d)
        smooth.com_vel(m, d)
        with wp.ScopedStream(self.constraints, sync_enter=True, sync_exit=False):
            self.make_constraint(m, d)
            wp.launch(
                forward._check_overflow_builder(int(m.opt.warn_overflow)),
                dim=d.nworld,
                inputs=[d.nefc, d.nworld, d.naconmax, d.njmax, d.nacon, d.ncollision],
                outputs=[d.overflow],
            )
        smooth.crb(m, d)
        smooth.tendon_armature(m, d)
        smooth.transmission(m, d)
        forward.fwd_velocity(m, d, skip_com_vel=True)
        forward.fwd_actuation(m, d)
        forward.fwd_acceleration(m, d, factorize=True)
        if self.mass is not None:
            self.mass.begin(m, d)
        wp.get_stream().wait_stream(self.constraints)
        if self.mass is None:
            solver.solve(m, d)
            forward.implicit(m, d)
        else:
            self.mass.contacts(m, d)
            forward._advance(m, d, self.mass.solve(m, d, joined=True))

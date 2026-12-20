"""Vectorize ContactAudit over an 80-substep CUDA recording.

A max over a control period cannot prove a handoff: opposing normals and
deck forces have to coincide. Keep every row in time order. History comes
from the previous scored interval (or a verified prefix on reset). The
reference interpreter remains available, including a same-recording check.
"""

from copy import copy, deepcopy

import numpy as np

from ..prefix import STATIC
from .record import T, X


def shadow(a):
    other = copy(a)
    for k, v in vars(a).items():
        if k not in STATIC:
            setattr(other, k, deepcopy(v))
    return other


def compare(a, reference):
    for k, v in vars(a).items():
        if k in STATIC:
            continue
        want = getattr(reference, k)
        if isinstance(v, list) or v is None or want is None or isinstance(v, str):
            if v != want:
                raise AssertionError((k, v, want))
        elif np.asarray(v).dtype.kind in "biu":
            np.testing.assert_array_equal(v, want, err_msg=k)
        else:
            np.testing.assert_allclose(v, want, atol=1e-9, rtol=2e-6, err_msg=k)


def _previous(initial, sequence):
    return np.concatenate([initial[None], sequence[:-1]], axis=0)


def _duration(active, initial, dt):
    """Consecutive duration, including any run spanning the control boundary."""
    steps = np.arange(1, len(active) + 1).reshape((-1,) + (1,) * (active.ndim - 1))
    reset = np.maximum.accumulate(np.where(active, 0, steps), axis=0)
    ticks = np.cumsum(np.r_[0.0, np.full(len(active), dt)])
    # Add dt repeatedly in the reference order for tests against 8 and 160 ms.
    out = ticks[steps - reset]
    if np.any(initial):
        first = np.full(active.shape, dt)
        first[0] += initial
        out = np.where(reset == 0, first.cumsum(axis=0), out)
    return out


def _latch(on, off, initial):
    """Set on a witnessed event, clear on loss. Clearing wins a tie."""
    steps = np.arange(1, len(on) + 1).reshape((-1,) + (1,) * (on.ndim - 1))
    last_on = np.maximum.accumulate(np.where(on, steps, 0), axis=0)
    last_off = np.maximum.accumulate(np.where(off, steps, 0), axis=0)
    return (last_on > last_off) | ((last_on == 0) & (last_off == 0) & initial)


def _integrate(accum, x):
    """Accumulate in chronological order, avoiding a reset at the boundary."""
    v = np.concatenate([accum[None], x], axis=0)
    accum[:] = np.cumsum(v, axis=0)[-1]


def _structure(f, a):
    q = f.state[:-1, :T]
    ten = f.state[:-1, T:X]
    a.samples += len(q)
    if a.t.reach_limit:
        lever = f.mat[:-1, a.palms, 2::3] * a.t.tool_to_wrist
        lengths = np.linalg.norm(f.pos[:-1, a.palms] + lever - a.shoulders, axis=-1)
        a.arm_lengths = lengths[-1].copy()
        np.maximum(a.peak_arm_lengths, lengths.max(axis=0), out=a.peak_arm_lengths)
        a.arm_exceeded |= bool(a.peak_arm_lengths.max() > a.t.reach_limit)
    a.peak_loop_error = max(a.peak_loop_error, np.abs(f.eq[:-1, a.connections]).max())
    a.peak_sync_error = max(a.peak_sync_error, np.abs(f.eq[:-1, a.sync]).max())
    a.max_substep_crush = max(a.max_substep_crush, q[:, a.face_q].max())
    a.max_seam = max(a.max_seam, ten[:, a.seam_ids].max())
    a.max_join = max(a.max_join, ten[:, a.join_ids].max())
    a.max_bend = max(a.max_bend, abs(q[:, a.flex_ids]).max())
    a.max_lower = max(a.max_lower, q[:, a.lower_q].max())
    diag = q[:, a.diag_ids]
    a.min_diagonal = min(a.min_diagonal, diag.min())
    a.max_diagonal = max(a.max_diagonal, diag.max())
    angles = q[:, np.r_[a.wq, a.reserve_hinges]]
    a.min_angle = min(a.min_angle, angles.min())
    a.max_angle = max(a.max_angle, angles.max())


class Loads:
    """Group actual active contact rows by both substep and labelled pair."""

    def __init__(self, f, a, time):
        self.n = len(time)
        c = f.contacts[:-1]
        count = f.stats[:-1, 4]
        valid = np.arange(c.shape[1])[None, :] < count[:, None]
        depth = np.where(valid, -c[:, :, 2], -np.inf)
        j = int(depth.argmax())
        k, l = divmod(j, c.shape[1])
        a.interval_depth = max(a.interval_depth, depth[k, l])
        if a.interval_depth > a.depth:
            a.depth = a.interval_depth
            a.deepest = [a.model.geom(int(g)).name for g in c[k, l, :2]] + [
                float(time[k])
            ]
        self.c = c
        self.k, self.l = np.nonzero(valid & (c[:, :, 3] >= 0))
        self.u = c[self.k, self.l, 0].astype(np.int32)
        self.v = c[self.k, self.l, 1].astype(np.int32)
        self.fn = c[self.k, self.l, 4]
        self.code = a.a[self.u, self.v]
        keep = np.ones(len(self.k), dtype=bool)
        self.force = self.group(keep, self.code, self.fn, a._bins)
        force = self.force
        a.force = force[-1].copy()
        a.interval_max = force.max(axis=0)
        a.interval_peak = self.fn.max(initial=0.0)
        a.peak_contact = max(a.peak_contact, a.interval_peak)
        for label, field in enumerate(
            (
                "peak_palm",
                "peak_arm_collision",
                "peak_hand_table",
                "peak_rim",
                "peak_ground",
            ),
            2,
        ):
            setattr(a, field, max(getattr(a, field), a.interval_max[label]))
        a.peak_tray_pad = max(a.peak_tray_pad, a.interval_max[7:11].max())
        self.deck = force[:, 15 : 15 + a.n]
        a.min_support = self.deck.min(axis=0)
        a.interval_no_support = bool((force[:, 1] < 0.1).any())
        a.interval_touch = bool(
            (force[:, 2] > 0.01).any()
            or (force[:, 7:11].sum(axis=1) > 0.01).any()
            or (force[:, 15 + a.n :].sum(axis=1) > 0.01).any()
        )
        a.interval_paper_load = bool(a.interval_max[5] > 0.01 or self.deck.max() > 0.01)
        self.links = np.zeros((len(time), 2, a.n))
        a.link_force.fill(0.0)
        if a.interval_max[2] > 0.01:
            on = force[self.k, 2] > 0.01
            ix = a.link_index[self.u, self.v]
            keep = on & (ix >= 0)
            self.links = self.group(keep, ix[keep], self.fn[keep], 2 * a.n).reshape(
                -1, 2, a.n
            )
            a.link_force[:] = self.links[-1]
            a.interval_links = self.links.max(axis=0)
            np.maximum(a.max_link_force, a.interval_links, out=a.max_link_force)
            reserve = (
                on
                & (self.code == 2)
                & ((a.support_mask[self.u] == 2) | (a.support_mask[self.v] == 2))
            )
            for k in np.unique(self.k[reserve]):
                load = float(self.fn[reserve & (self.k == k)].sum())
                a.reserve_peak_touch = max(a.reserve_peak_touch, load)
                if load > 0.01:
                    a.reserve_touch_s += a.t.dt

    def group(self, keep, label, load, bins):
        ix = self.k[keep] * bins + label
        return np.bincount(ix, weights=load, minlength=self.n * bins).reshape(
            self.n, bins
        )

    def pads(self, a, lo, size):
        mask = (self.code >= lo) & (self.code < lo + size)
        c = self.c[self.k[mask], self.l[mask]]
        ix = self.code[mask] - lo
        sign = np.where(a.pad_geoms[self.u[mask]], 1.0, -1.0)
        normal = c[:, 7:10] * (sign * c[:, 4])[:, None]
        z = (c[:, 4:7] * sign[:, None] * c[:, 9::3]).sum(axis=1)
        xyz = np.zeros((self.n, size, 3))
        np.add.at(xyz, (self.k[mask], ix), normal)
        return xyz, self.group(mask, ix, z, size)


def _tray(f, a, loads):
    a.tray_fz = 0.0
    force = loads.force
    pressure = force[:, 7:11]
    touch = pressure.sum(axis=1) > 0.1
    if not touch.any():
        a.tray_continuous_s = a.tray_lift_s = 0.0
        a.tray_from = None
        return
    t = a.t
    u, v = loads.u, loads.v
    on = (a.support_mask[u] + a.support_mask[v]) == 3
    panel = a.panel[u, v]
    keep = panel > 0
    contact = loads.group(keep, panel[keep] - 1, loads.fn[keep], 8).reshape(-1, 2, 4)
    angles = f.state[:-1, a.wq]
    loaded = (
        (contact > 0.15) & (angles[:, None, :] > 0.32) & (angles[:, None, :] < 1.35)
    )
    a.open_contact |= (loaded & touch[:, None, None]).any(axis=0)
    grip = pressure.reshape(-1, 2, 2)
    paired = grip.min(axis=2) > 0.2
    held = paired.any(axis=1)
    normal, z = loads.pads(a, 7, 4)
    dot = (normal[:, ::2] * normal[:, 1::2]).sum(axis=2)
    opposed = (dot < -0.50 * grip.prod(axis=2)) & paired
    vertical = (z.reshape(-1, 2, 2) * opposed[:, :, None]).sum(axis=(1, 2))
    pos = f.pos[:-1, a.tray_body]
    support = loads.group(on, np.zeros(on.sum(), int), loads.fn[on], 1)[:, 0]
    # Draw work uses the y component including shear on the two front pads.
    front = (panel == 1) | (panel == 5)
    draw = np.zeros(loads.n)
    if front.any() and a.tray_peak_lift_s < 0.01:
        c = loads.c[loads.k[front], loads.l[front]]
        sign = np.where(a.pad_geoms[u[front]], 1.0, -1.0)
        tangential = c[:, 4:7] * sign[:, None] * c[:, 8::3]
        for j in np.unique(loads.k[front]):
            draw[j] = -tangential[loads.k[front] == j].sum()
    # The two tray events have interdependent latches. Iterate only this
    # small chronological series after reducing all per-contact quantities.
    for j, p in enumerate(pos):
        a.tray_fz = 0.0
        if touch[j]:
            if (
                t.draw_required
                and t.start == "full"
                and a.tray_peak_lift_s < 0.01
                and draw[j] > 0.1
                and f.mat[j, a.tray_body, 8] > 0.995
                and abs(p[2] - a.initial_deck_z) < 0.017
                and support[j] > 0.1
            ):
                dy = float(p[1] - f.state[j, a.tray_y])
                a.draw_m += dy
                a.draw_work += dy * float(draw[j])
                a.draw_time += t.dt
                a.draw_peak = max(a.draw_peak, float(draw[j]))
                if (
                    a.draw_m > 0.05
                    and a.draw_work > 0
                    and a.draw_time > 0.15
                    and f.pos[j, a.reserve_body, 1] - p[1] > 0.05
                    and p[1] - t.tray_x / 2 < t.table_y - t.table_depth / 2 - 0.018
                ):
                    a.drawn = True
            if held[j]:
                a.tray_pinched = True
                if a.tray_from is None:
                    a.tray_from = p[:2].copy()
                a.tray_continuous_s += t.dt
                a.max_tray_s = max(a.max_tray_s, a.tray_continuous_s)
                distance = np.linalg.norm(p[:2] - a.tray_from)
                a.max_tray_travel = max(a.max_tray_travel, distance)
                a.tray_fz = float(vertical[j])
                raised = (
                    p[2] > max(0.055, a.initial_deck_z + 0.037) and support[j] < 0.01
                )
                if raised and a.tray_fz > 0.4 * a.tray_weight:
                    a.tray_lift_s += t.dt
                    a.tray_peak_lift_s = max(a.tray_peak_lift_s, a.tray_lift_s)
                    a.tray_impulse += a.tray_fz * t.dt
                    a.tray_air_s += t.dt
                else:
                    a.tray_lift_s = 0.0
                if (
                    raised
                    and distance > 0.14
                    and a.tray_continuous_s > 0.18
                    and a.tray_lift_s > 0.12
                ):
                    a.tray_moved = True
            if (
                a.tray_moved
                and p[2] < 0.015
                and (
                    (loaded[j, 0, 0] and loaded[j, 1, 1])
                    or (loaded[j, 0, 1] and loaded[j, 1, 0])
                )
            ):
                a.pair_load_s += t.dt
                a.pair_impulse += t.dt * contact[j, :, :2].sum(axis=1)
                a.open_lead = max(
                    a.open_lead, float(angles[j, 2:].mean() - angles[j, :2].mean())
                )
                a.open_together = a.pair_load_s >= 0.04 - 1e-10
        if not held[j]:
            a.tray_continuous_s = a.tray_lift_s = 0.0
            a.tray_from = None


def _first(time, events, field):
    active = events.any(axis=0)
    field[active] = time[events[:, active].argmax(axis=0)]


def _boxes(f, a, loads, time):
    t, n = a.t, a.n
    pads = loads.force[:, 15 + n :].reshape(-1, 2, 2, n)
    a.peak_pad = max(a.peak_pad, pads.max())
    grip = pads.min(axis=2) > 0.2
    squeeze = grip.any(axis=1)
    a.interval_pinched = squeeze.any(axis=0)
    a.ever_pinched |= a.interval_pinched
    if not squeeze.any():
        a.fz.fill(0.0)
        if a.active.any() or a.in_transit.any():
            # No squeeze across this window. Release at its first substep.
            lost = a.in_transit.any(axis=0) & ~a.delivered
            a.transport_losses += lost
            a.first_loss[lost & (a.first_loss < 0)] = time[0]
            a.active.fill(False)
            a.hold_time.fill(0.0)
            a.by_hand.fill(0.0)
            a.deck_time.fill(0.0)
            a.in_transit.fill(False)
        return
    pos = f.pos[:-1, a.box_ids]
    bottom = pos[:, :, 2] - 0.5 * (
        abs(f.mat[:-1, a.box_ids, 6:9]) @ [t.width, t.depth, t.height]
    )
    a.max_lift = np.maximum(a.max_lift, np.where(squeeze, bottom, 0).max(axis=0))
    norm, z = loads.pads(a, 15 + n, 4 * n)
    normals = norm.reshape(-1, 2, 2, n, 3)
    dot = (normals[:, :, 0] * normals[:, :, 1]).sum(axis=3)
    paired = grip & (dot < -0.72 * pads[:, :, 0] * pads[:, :, 1])
    vertical = z.reshape(-1, 2, 2, n).sum(axis=2)
    fz = vertical.sum(axis=1) * squeeze.any(axis=1)[:, None]
    a.fz[:] = fz[-1]
    air = (
        paired
        & (vertical > 0.42 * t.mass * 9.81)
        & (bottom[:, None, :] > t.tray_h + t.floor + 0.002)
    )
    new = air & ~_previous(a.active, air)
    stamps = np.maximum.accumulate(
        np.where(new, np.arange(1, len(time) + 1)[:, None, None], 0), axis=0
    )
    anchor = pos[np.maximum(stamps - 1, 0), np.arange(n), :2]
    origin = np.where((stamps > 0)[:, :, :, None], anchor, a.hold_start)
    length = np.linalg.norm(origin - pos[:, None, :, :2], axis=-1)
    duration = _duration(air, a.by_hand, t.dt)
    confirmed = air & (length > 0.095) & (duration > 0.16)
    transit = _latch(confirmed, ~paired, a.in_transit)
    prior = _previous(a.in_transit, transit)
    transfer = prior & paired & (loads.deck[:, None, :] > 0.3 * t.mass * 9.81)
    joint = _duration(transfer, a.deck_time, t.dt)
    delivered = joint.max(axis=1) >= 0.008 - 1.0e-10
    held = air.any(axis=1)
    reached = _latch(delivered, held, a.delivered)
    old = _previous(a.delivered, reached)
    lost = (prior & ~paired).any(axis=1) & ~old
    _first(time, lost & (a.first_loss < 0), a.first_loss)
    a.transport_losses += lost.sum(axis=0)
    _first(time, delivered & ~old, a.delivery_times)
    a.deck_time = joint[-1].copy()
    a.longest_transfer = np.maximum(a.longest_transfer, joint.max(axis=(0, 1)))
    left = pads[:, 0].sum(axis=1) + loads.links[:, 0]
    brace = air[:, 1].any(axis=1) & ((left > 0.2) & ~air[:, 1] & (old | delivered)).any(
        axis=1
    )
    for _ in range(int(brace.sum())):
        a.left_brace_s += t.dt
    a.delivered = reached[-1].copy()
    a.in_transit = transit[-1].copy()
    a.active = air[-1].copy()
    a.by_hand = duration[-1].copy()
    a.hold_start = origin[-1].copy()
    a.hold_time = a.by_hand.max(axis=0)
    a.max_hold = np.maximum(a.max_hold, duration.max(axis=(0, 1)))
    _first(time, held & ~a.lifted, a.time_first_lift)
    a.lifted |= held.any(axis=0)
    _integrate(a.total_air_s, held * t.dt)
    _integrate(a.fz_impulse, held * fz * t.dt)
    a.air_min_weight_ratio = np.minimum(
        a.air_min_weight_ratio, np.where(held, fz / (9.81 * t.mass), np.inf).min(axis=0)
    )
    a.haul = np.maximum(a.haul, (length * air).max(axis=(0, 1)))
    a.carried |= confirmed.any(axis=(0, 1))


def evaluate(f, a):
    env = f.env
    if not (
        a.t.pile_layers
        and a.t.rail_cells
        and a.t.gussets
        and a.t.lower
        and a.t.start == "full"
        and a.reserve_body is not None
    ):
        raise ValueError("vector audit supports only the complete Stone task")
    samples = env.task.substeps
    time = env.time0 + (env.steps * samples + np.arange(1, samples + 1)) * env.task.dt
    _structure(f, a)
    loads = Loads(f, a, time)
    _tray(f, a, loads)
    _boxes(f, a, loads, time)

"""Read-only trajectory witnesses. No solver settings or controls are changed here."""

import math

import numpy as np

from .config import SIDES, WALLS


class ContactAudit:
    """Collect every physics step, including contacts shorter than one policy interval.

    With an elliptic cone the first row of each active contact is the normal
    reaction in newtons. No constraint rows belonging to limits are counted.
    """

    def __init__(self, model, data, task):
        self.model, self.data, self.t = model, data, task
        n = task.ncartons
        self.n = n
        self.a = np.zeros((model.ngeom, model.ngeom), dtype=np.int32)

        # 0=unclassified, 1=table support, 2=hand vs task, 3=hand vs hand
        # 4=hand vs table, 5=panel vs box, 6=payload vs ground
        # 7..10=pad vs tray, 11..14=hand vs corresponding wall
        # 15..=deck supports and individual pad/carton pairs
        def mark(a, b, idx):
            self.a[a, b] = self.a[b, a] = idx

        gid = lambda name: model.geom(name).id
        tray = [gid("deck")] + [gid(k + "_panel") for k in WALLS]
        if task.gussets:
            from .gusset import CORNERS

            tray.extend(gid(a + "_" + b + "_tab") for a, b in CORNERS)
            self.seam_ids = np.array(
                [model.tendon(a + "_" + b + "_seam").id for a, b in CORNERS]
            )
            self.diag_ids = np.array(
                [model.joint(a + "_" + b + "_diag").qposadr[0] for a, b in CORNERS]
            )
            self.max_seam = 0.0
            self.min_diagonal = math.inf
            self.max_diagonal = -math.inf
            # Time-integrated witnesses independent of the phase labels or teacher.
            self.pair_load_s = 0.0
            self.pair_impulse = np.zeros(2)
            self.open_lead = 0.0
            self.free_open_s = 0.0
            self.longest_free_open_s = 0.0
        if task.rail_cells:
            from .paper import connectors, nodes

            tray.extend(gid(part) for _, part in nodes(task))
            self.join_ids = np.array(
                [model.tendon(k).id for k, _, _ in connectors(task)]
            )
            self.flex_ids = np.array(
                [model.joint(k).qposadr[0] for _, k in nodes(task)]
            )
            self.max_join = 0.0
            self.max_bend = 0.0
        boxes = [gid(f"box{i}") for i in range(n)]
        hands = []
        pads = []
        for side in SIDES:
            root = model.body(side).id
            members = np.flatnonzero(
                (model.body_rootid[model.geom_bodyid] == root)
                & (model.geom_contype != 0)
            )
            hands.append(members.tolist())
            pads.extend(gid(side + s) for s in ("_minus_pad", "_plus_pad"))
        self.link_index = np.full_like(self.a, -1)
        for side, ids in enumerate(hands):
            for geom in ids:
                if geom in pads:
                    continue
                for i, box in enumerate(boxes):
                    self.link_index[geom, box] = self.link_index[box, geom] = (
                        n * side + i
                    )
        self.pad_geoms = np.zeros(model.ngeom, bool)
        self.pad_geoms[pads] = True
        self.reserve_body = None
        prefixes = task.tray_prefixes[1:]
        self.reserve_ids = np.array([model.body(p + "tray").id for p in prefixes], int)
        self.reserve_hinges = np.array(
            [model.joint(p + w).qposadr[0] for p in prefixes for w in WALLS], int
        )
        self.reserve_peak_xy = np.zeros(len(prefixes))
        self.reserve_peak_tilt = 0.0
        self.reserve_peak_touch = 0.0
        self.reserve_touch_s = 0.0
        self.initial_deck_z = 0.0
        self.support_mask = np.zeros(model.ngeom, dtype=np.int8)
        self.support_mask[tray] = 1
        self.support_mask[gid("table")] = 2
        if prefixes:
            self.reserve_body = int(self.reserve_ids[0])
        for prefix in prefixes:
            for name in ("deck",) + tuple(w + "_panel" for w in WALLS):
                reserve = gid(prefix + name)
                self.support_mask[reserve] = 2
                mark(gid("ground"), reserve, 6)
                for k in hands[0] + hands[1]:
                    mark(k, reserve, 2)
        for k in hands[0]:
            for j in hands[1]:
                mark(k, j, 3)
        for k in hands[0] + hands[1]:
            mark(k, gid("table"), 4)
            for j in tray + boxes:
                mark(k, j, 2)
        mark(gid("table"), tray[0], 1)
        for k in tray + boxes:
            mark(gid("ground"), k, 6)
        for j, b in enumerate(boxes):
            mark(tray[0], b, 15 + j)
            for w in tray[1:]:
                mark(w, b, 5)
        for i, p in enumerate(pads):
            for g in tray:
                mark(p, g, 7 + i)
            for j, b in enumerate(boxes):
                mark(p, b, 15 + n * (i + 1) + j)
        if task.compliant:
            for i, b in enumerate(boxes):
                for suffix in ("_top", "_minus", "_plus") + (
                    ("_base_minus", "_base_plus") if task.lower else ()
                ):
                    g = gid(f"box{i}" + suffix)
                    self.a[g, :] = self.a[b, :]
                    self.a[:, g] = self.a[:, b]
                    self.link_index[g, :] = self.link_index[b, :]
                    self.link_index[:, g] = self.link_index[:, b]
        # Keep a second label channel so pad/hinge witnesses retain panel identity.
        self.panel = np.zeros_like(self.a)
        for i, p in enumerate(pads):
            for j, w in enumerate(tray[1:5]):
                self.panel[p, w] = self.panel[w, p] = 1 + (i // 2) * 4 + j
        self.tray_body = model.body("tray").id
        self.box_ids = np.array([model.body(f"box{i}").id for i in range(n)])
        self.wq = np.array([model.jnt_qposadr[model.joint(k).id] for k in WALLS])
        self.lifted = np.zeros(n, bool)
        self.max_lift = np.zeros(n)
        self.hold_time = np.zeros(n)
        self.max_hold = np.zeros(n)
        self.hold_start = np.zeros((2, n, 2))
        self.active = np.zeros((2, n), bool)
        self.by_hand = np.zeros((2, n))
        self.in_transit = np.zeros((2, n), bool)
        self.deck_time = np.zeros((2, n))
        self.longest_transfer = np.zeros(n)
        self.transport_losses = np.zeros(n, dtype=int)
        self.haul = np.zeros(n)
        self.total_air_s = np.zeros(n)
        self.fz_impulse = np.zeros(n)
        self.air_min_weight_ratio = np.full(n, np.inf)
        self.fz = np.zeros(n)
        self.time_first_lift = np.full(n, -1.0)
        self.first_violation = None
        self.face_q = (
            np.array(
                [
                    model.jnt_qposadr[model.joint(f"box{i}_{label}").id]
                    for i in range(n)
                    for label in ("minus", "plus")
                ],
                int,
            )
            if task.compliant
            else None
        )
        self.max_crush = 0.0
        self.lower_q = (
            np.array(
                [
                    model.jnt_qposadr[model.joint(f"box{i}_base_{label}").id]
                    for i in range(n)
                    for label in ("minus", "plus")
                ],
                int,
            )
            if task.lower
            else None
        )
        self.max_lower = 0.0
        self.reserve_displacement = 0.0
        self.carried = np.zeros(n, bool)
        self.delivered = np.zeros(n, bool)
        self.delivery_times = np.full(n, -1.0)
        self.max_substep_crush = 0.0
        self.tray_continuous_s = 0.0
        self.max_tray_s = 0.0
        self.max_tray_travel = 0.0
        self.tray_weight = model.body_subtreemass[self.tray_body] * 9.81
        self.tray_lift_s = 0.0
        self.tray_peak_lift_s = 0.0
        self.tray_impulse = 0.0
        self.tray_air_s = 0.0
        self.tray_fz = 0.0
        self.first_loss = np.full(n, -1.0)
        self.tray_from = None
        self.left_brace_s = 0.0
        self.link_force = np.zeros((2, n))
        self.max_link_force = np.zeros((2, n))
        self.ever_pinched = np.zeros(n, bool)
        self.tray_pinched = False
        self.tray_moved = False
        self.drawn = False
        self.draw_m = 0.0
        self.draw_work = 0.0
        self.draw_peak = 0.0
        self.draw_time = 0.0
        self.tray_y = model.jnt_qposadr[model.joint("tray").id] + 1
        self.open_contact = np.zeros((2, 4), bool)
        self.open_together = False
        self.depth = 0.0
        self.deepest = None
        self.peak_contact = 0.0
        self.peak_pad = 0.0
        self.peak_arm_collision = 0.0
        self.peak_rim = 0.0
        self.peak_ground = 0.0
        self.peak_palm = 0.0
        self.peak_hand_table = 0.0
        self.applied_force = False
        self.peak_loop_error = 0.0
        self.peak_sync_error = 0.0
        self.sync = np.zeros(0, dtype=int)
        if model.neq:
            # Two 3D connect constraints plus one joint constraint, per hand.
            self.sync = np.array([6, 13])
            self.connections = np.setdiff1d(np.arange(14), self.sync)
        self.time_origin = 0.0
        self.peak_tray_pad = 0.0
        self.arm_lengths = np.zeros(2)
        self.peak_arm_lengths = np.zeros(2)
        self.shoulders = np.array(
            [
                [
                    task.shoulder_x + sgn * 0.5 * task.shoulder_span,
                    task.shoulder_y,
                    task.shoulder_z + sgn * 0.00455,
                ]
                for sgn in (-1, 1)
            ]
        )
        self.palms = np.array([model.body(side).id for side in SIDES])
        self.arm_exceeded = False

        self.peak_box_tilt = 0.0
        self.bad = False
        self.min_angle = math.inf
        self.max_angle = -math.inf
        self.samples = 0
        self._bins = 15 + 5 * n
        self.force = np.zeros(self._bins)
        self.start_interval()

    def start_interval(self):
        self.interval_max = np.zeros(self._bins)
        self.interval_depth = 0.0
        self.interval_touch = False

        self.interval_links = np.zeros((2, self.n))
        self.interval_no_support = False
        self.min_support = np.full(self.n, math.inf)
        self.interval_peak = 0.0
        self.interval_pinched = np.zeros(self.n, bool)
        if self.t.gussets:
            self.interval_paper_load = False

    def __call__(self):
        d = self.data
        self.samples += 1
        if self.t.reach_limit:
            lever = d.xmat[self.palms, 2::3] * self.t.tool_to_wrist
            offset = d.xpos[self.palms] + lever - self.shoulders
            self.arm_lengths = np.sqrt((offset * offset).sum(axis=1))
            np.maximum(
                self.peak_arm_lengths, self.arm_lengths, out=self.peak_arm_lengths
            )
            self.arm_exceeded |= bool(self.peak_arm_lengths.max() > self.t.reach_limit)
        if d.qfrc_applied.any() or d.xfrc_applied.any():
            self.applied_force = True
        if self.sync.size:
            if d.ne != 14 + (6 * self.t.rail_cells if self.t.panel_tc else 0):
                self.bad = True
            else:
                self.peak_loop_error = max(
                    self.peak_loop_error, np.abs(d.efc_pos[self.connections]).max()
                )
                self.peak_sync_error = max(
                    self.peak_sync_error, np.abs(d.efc_pos[self.sync]).max()
                )
        if self.face_q is not None:
            self.max_substep_crush = max(
                self.max_substep_crush, d.qpos[self.face_q].max()
            )
        if self.t.gussets:
            self.max_seam = max(self.max_seam, d.ten_length[self.seam_ids].max())
            diag = d.qpos[self.diag_ids]
            self.min_diagonal = min(self.min_diagonal, diag.min())
            self.max_diagonal = max(self.max_diagonal, diag.max())
        if self.t.rail_cells:
            self.max_join = max(self.max_join, d.ten_length[self.join_ids].max())
            self.max_bend = max(self.max_bend, np.abs(d.qpos[self.flex_ids]).max())
        if self.lower_q is not None:
            self.max_lower = max(self.max_lower, d.qpos[self.lower_q].max())
        c = d.contact
        if d.ncon:
            depth = -c.dist.min()
            if depth > self.depth:
                self.depth = depth
                i = c.dist.argmin()
                self.deepest = [self.model.geom(g).name for g in c.geom[i]] + [
                    float(d.time)
                ]
            self.interval_depth = max(self.interval_depth, depth)
            # No contact margins are used, but ignore inactive rows if present.
            adr = c.efc_address
            g = c.geom
            if adr.min() < 0:
                active = adr >= 0
                adr = adr[active]
                g = g[active]
            fn = d.efc_force[adr]
            u, v = g.T
            code = self.a[u, v]
            force = np.bincount(code, weights=fn, minlength=self._bins)
            peak = fn.max(initial=0.0)
            self.interval_peak = max(self.interval_peak, peak)
            self.peak_contact = max(self.peak_contact, peak)
        else:
            force = np.zeros(self._bins)
        self.force = force
        np.maximum(self.interval_max, force, out=self.interval_max)
        self.peak_arm_collision = max(self.peak_arm_collision, force[3])
        self.peak_rim = max(self.peak_rim, force[5])
        self.peak_ground = max(self.peak_ground, force[6])
        self.peak_palm = max(self.peak_palm, force[2])
        self.peak_hand_table = max(self.peak_hand_table, force[4])
        self.peak_tray_pad = max(self.peak_tray_pad, max(force[7:11]))
        n = self.n
        deck = force[15 : 15 + n]
        np.minimum(self.min_support, deck, out=self.min_support)
        if force[1] < 0.1:
            self.interval_no_support = True
        self.interval_touch |= bool(
            force[2] > 0.01 or force[7:11].sum() > 0.01 or force[15 + n :].sum() > 0.01
        )
        q = d.qpos[self.wq]
        if self.t.gussets and not self.interval_paper_load:
            self.interval_paper_load = bool(force[5] > 0.01 or deck.max() > 0.01)
        self.min_angle = min(self.min_angle, q.min())
        self.max_angle = max(self.max_angle, q.max())
        if self.t.pile_layers and self.reserve_body is not None:
            reserve_q = d.qpos[self.reserve_hinges]
            self.min_angle = min(self.min_angle, reserve_q.min())
            self.max_angle = max(self.max_angle, reserve_q.max())
            if force[2] > 0.01:
                mask = (code == 2) & (
                    (self.support_mask[u] == 2) | (self.support_mask[v] == 2)
                )
                load = float(fn[mask].sum())
                self.reserve_peak_touch = max(self.reserve_peak_touch, load)
                if load > 0.01:
                    self.reserve_touch_s += self.t.dt
        self.link_force.fill(0.0)
        if force[2] > 0.01:
            idx = self.link_index[u, v]
            valid = idx >= 0
            self.link_force[:] = np.bincount(
                idx[valid], weights=fn[valid], minlength=2 * n
            ).reshape(2, n)
            np.maximum(self.link_force, self.max_link_force, out=self.max_link_force)
            np.maximum(self.link_force, self.interval_links, out=self.interval_links)
        self.tray_fz = 0.0
        if force[7:11].sum() > 0.1:
            # A high stock pile cannot earn lift credit for supporting a
            # loaded top tray. Distinguish support by the feeder/table from
            # support by opposing fingertips, regardless of phase labels.
            p = d.xpos[self.tray_body]
            near = 0.0 < p[2] < 0.035
            raised = p[2] > 0.055
            if self.t.pile_layers:
                touching = (self.support_mask[u] + self.support_mask[v]) == 3
                support = float(fn[touching].sum())
                near = abs(p[2] - self.initial_deck_z) < 0.017 and support > 0.1
                raised = (
                    p[2] > max(0.055, self.initial_deck_z + 0.037) and support < 0.01
                )
            if (
                self.t.draw_required
                and self.t.start == "full"
                and self.tray_peak_lift_s < 0.01
            ):
                # Before the first lift, require loaded tangential travel at
                # the front flap, with the upper deck flat and near the table.
                # xpos is pre-step, qpos post-step. Positive draw is toward -Y.
                p = d.xpos[self.tray_body]
                take = np.isin(self.panel[u, v], [1, 5])
                if take.any() and near and d.xmat[self.tray_body, 8] > 0.995:
                    frame = c.frame if len(adr) == d.ncon else c.frame[active]
                    axes = frame[take].reshape(-1, 3, 3)
                    rows = adr[take, None] + np.arange(3)
                    sign = np.where(self.pad_geoms[u[take]], 1.0, -1.0)
                    draw = -float(
                        (d.efc_force[rows] * sign[:, None] * axes[:, :, 1]).sum()
                    )
                    if draw > 0.1:
                        dy = float(p[1] - d.qpos[self.tray_y])
                        self.draw_m += dy
                        self.draw_work += dy * draw
                        self.draw_time += self.t.dt
                        self.draw_peak = max(self.draw_peak, draw)
                        edge = self.t.table_y - self.t.table_depth / 2
                        separated = (
                            self.reserve_body is None
                            or d.xpos[self.reserve_body, 1] - p[1] > 0.05
                        )
                        if (
                            self.draw_m > 0.05
                            and self.draw_work > 0
                            and self.draw_time > 0.15
                            and separated
                            and p[1] - self.t.tray_x / 2 < edge - 0.018
                        ):
                            self.drawn = True
            grip = force[7:11].reshape(2, 2)
            if grip.min(axis=1).max() > 0.2:
                self.tray_pinched = True
                p = d.xpos[self.tray_body]
                if self.tray_from is None:
                    self.tray_from = p[:2].copy()
                self.tray_continuous_s += self.t.dt
                self.max_tray_s = max(self.max_tray_s, self.tray_continuous_s)
                distance = np.linalg.norm(p[:2] - self.tray_from)
                self.max_tray_travel = max(self.max_tray_travel, distance)
                # Require an opposing pair that carries appreciable vertical
                # load during the free part of the transfer.
                select = (code >= 7) & (code < 11)
                frame = c.frame if len(adr) == d.ncon else c.frame[active]
                axes = frame[select].reshape(-1, 3, 3)
                rows = adr[select, None] + np.arange(3)
                sign = np.where(self.pad_geoms[u[select]], 1.0, -1.0)
                on_tray = d.efc_force[rows] * sign[:, None]
                normal = np.zeros((4, 3))
                np.add.at(normal, code[select] - 7, axes[:, 0, :] * on_tray[:, 0, None])
                dot = (normal[::2] * normal[1::2]).sum(axis=1)
                opposes = (dot < -0.50 * grip.prod(axis=1)) & (grip.min(axis=1) > 0.2)
                z = np.bincount(
                    code[select] - 7,
                    weights=(axes[:, :, 2] * on_tray).sum(axis=1),
                    minlength=4,
                )
                self.tray_fz = float(z.reshape(2, 2)[opposes].sum())
                if raised and self.tray_fz > 0.4 * self.tray_weight:
                    self.tray_lift_s += self.t.dt
                    self.tray_peak_lift_s = max(self.tray_peak_lift_s, self.tray_lift_s)
                    self.tray_impulse += self.tray_fz * self.t.dt
                    self.tray_air_s += self.t.dt
                else:
                    self.tray_lift_s = 0.0
                if (
                    raised
                    and distance > 0.14
                    and self.tray_continuous_s > 0.18
                    and self.tray_lift_s > 0.12
                ):
                    self.tray_moved = True
            contact = np.bincount(self.panel[u, v], weights=fn, minlength=9)[
                1:
            ].reshape(2, 4)
            loaded = (contact > 0.15) & (q > 0.32) & (q < 1.35)
            self.open_contact |= loaded
            if self.t.gussets:
                # Opposite short ends on the work surface, after removing the tray.
                # Loading a lip while carrying the tray must not count as erection.
                ready = (self.t.start != "full" or self.tray_moved) and d.xpos[
                    self.tray_body, 2
                ] < 0.015
                if ready and (
                    (loaded[0, 0] and loaded[1, 1]) or (loaded[0, 1] and loaded[1, 0])
                ):
                    self.pair_load_s += self.t.dt
                    self.pair_impulse += self.t.dt * contact[:, :2].sum(axis=1)
                    self.open_lead = max(
                        self.open_lead, float(q[2:].mean() - q[:2].mean())
                    )
                    self.open_together = self.pair_load_s >= 0.04 - 1e-10
            elif loaded.any(axis=0).sum() >= 2 and loaded.any(axis=1).all():
                self.open_together = True
        if force[7:11].reshape(2, 2).min(axis=1).max() <= 0.2:
            self.tray_continuous_s = 0.0
            self.tray_lift_s = 0.0
            self.tray_from = None
        self.fz.fill(0.0)
        pads = force[15 + n :].reshape(2, 2, n)
        peak = pads.max()
        self.peak_pad = max(self.peak_pad, peak)
        if peak > 0.1:
            grip = pads.min(axis=1) > 0.2
            squeeze = grip.any(axis=0)
            self.interval_pinched |= squeeze
            self.ever_pinched |= squeeze
            if squeeze.any():
                pos = d.xpos[self.box_ids]
                rot = d.xmat[self.box_ids, 6:9]
                bottom = pos[:, 2] - 0.5 * (
                    np.abs(rot) @ [self.t.width, self.t.depth, self.t.height]
                )
                self.max_lift = np.maximum(self.max_lift, np.where(squeeze, bottom, 0))
                # In world coordinates the positive force acts on geom2. Reconstruct
                # the 3 Cartesian contact components directly from elliptic rows.
                take = code >= 15 + n
                idx = code[take] - 15 - n
                frame = c.frame if len(adr) == d.ncon else c.frame[active]
                axes = frame[take].reshape(-1, 3, 3)
                rows = adr[take, None] + np.array([0, 1, 2])
                sign = np.where(self.pad_geoms[u[take]], 1.0, -1.0)
                on_box = d.efc_force[rows] * sign[:, None]
                fz = (axes[:, :, 2] * on_box).sum(axis=1)
                vertical = (
                    np.bincount(idx, weights=fz, minlength=4 * n)
                    .reshape(2, 2, n)
                    .sum(axis=1)
                )
                self.fz[:] = vertical.sum(axis=0)
                # The two loaded pad normals must actually oppose one another.
                normal = axes[:, 0, :] * on_box[:, 0, None]
                total = np.zeros((4 * n, 3))
                np.add.at(total, idx, normal)
                normals = total.reshape(2, 2, n, 3)
                dot = (normals[:, 0] * normals[:, 1]).sum(axis=2)
                oppose = dot < -0.72 * pads[:, 0] * pads[:, 1]
                # Controlled handover to the tray: simultaneous opposite pad normals
                # and deck reaction. A toss with an otherwise valid terminal pose fails.
                lost = (self.in_transit & ~(grip & oppose)).any(
                    axis=0
                ) & ~self.delivered
                self.first_loss[lost & (self.first_loss < 0)] = d.time
                self.transport_losses += lost
                self.in_transit &= grip & oppose
                transfer = self.in_transit & (deck > 0.3 * self.t.mass * 9.81)
                self.deck_time = np.where(transfer, self.deck_time + self.t.dt, 0.0)
                self.longest_transfer = np.maximum(
                    self.longest_transfer, self.deck_time.max(axis=0)
                )
                delivered = self.deck_time.max(axis=0) >= 0.008 - 1e-10
                self.delivery_times[delivered & ~self.delivered] = d.time
                self.delivered |= delivered
                air = (
                    grip
                    & oppose
                    & (vertical > 0.42 * self.t.mass * 9.81)
                    & (bottom > self.t.tray_h + self.t.floor + 0.002)
                )
                left_load = pads[0].sum(axis=0) + self.link_force[0]
                if air[1].any() and np.any(
                    (left_load > 0.2) & ~air[1] & self.delivered
                ):
                    self.left_brace_s += self.t.dt
                # A new lift invalidates any earlier delivery of this object.
                self.delivered[air.any(axis=0)] = False
                new = air & ~self.active
                if new.any():
                    i, j = np.nonzero(new)
                    self.hold_start[i, j] = pos[j, :2]
                self.active = air
                held = air.any(axis=0)
                self.by_hand = np.where(air, self.by_hand + self.t.dt, 0.0)
                self.hold_time = self.by_hand.max(axis=0)
                if held.any():
                    self.time_first_lift[held & ~self.lifted] = d.time
                    self.lifted |= held
                    self.total_air_s[held] += self.t.dt
                    self.fz_impulse[held] += self.fz[held] * self.t.dt
                    self.air_min_weight_ratio[held] = np.minimum(
                        self.air_min_weight_ratio[held],
                        self.fz[held] / (9.81 * self.t.mass),
                    )
                    self.max_hold = np.maximum(self.max_hold, self.hold_time)
                    length = np.linalg.norm(self.hold_start - pos[None, :, :2], axis=2)
                    travel = (length * air).max(axis=0)
                    self.haul = np.maximum(self.haul, travel)
                    confirmed = air & (length > 0.095) & (self.by_hand > 0.16)
                    self.in_transit |= confirmed
                    self.carried |= confirmed.any(axis=0)
            else:
                self._release()
        elif self.active.any() or self.in_transit.any():
            self._release()

    def _release(self):
        lost = self.in_transit.any(axis=0) & ~self.delivered
        self.transport_losses += lost
        self.first_loss[lost & (self.first_loss < 0)] = self.data.time
        self.active.fill(False)
        self.hold_time.fill(0.0)
        self.by_hand.fill(0.0)
        self.deck_time.fill(0.0)
        self.in_transit.fill(False)

    def finish_interval(self):
        d = self.data
        if self.face_q is not None:
            self.max_crush = max(self.max_crush, d.qpos[self.face_q].max())
        if self.reserve_body is not None:
            home = (self.t.feed_x, self.t.tray_start[1] + self.t.feed_stagger)
            if self.t.pile_layers:
                distances = np.linalg.norm(d.xpos[self.reserve_ids, :2] - home, axis=1)
                np.maximum(self.reserve_peak_xy, distances, out=self.reserve_peak_xy)
                self.reserve_displacement = max(
                    self.reserve_displacement, distances.max()
                )
                self.reserve_peak_tilt = max(
                    self.reserve_peak_tilt,
                    math.acos(np.clip(d.xmat[self.reserve_ids, 8].min(), -1, 1)),
                )
            self.reserve_displacement = max(
                self.reserve_displacement,
                np.linalg.norm(d.xpos[self.reserve_body, :2] - home),
            )
        if self.first_violation is None and not self.integrity:
            self.first_violation = float(d.time)

    @property
    def integrity(self):
        return bool(
            not self.bad
            and not self.arm_exceeded
            and not self.applied_force
            and self.depth <= 0.0016
            and self.peak_arm_collision <= 20
            and self.peak_loop_error <= 0.001
            and self.peak_sync_error <= 0.015
            and self.peak_hand_table <= 60
            and self.peak_contact <= 120
            and self.peak_pad <= 65
            and self.peak_palm <= 60
            and self.peak_tray_pad <= 60
            and self.min_angle >= -0.025
            and self.max_angle <= 1.75
            and self.max_substep_crush <= self.t.face_stroke + 0.0005
            and self.reserve_displacement < 0.06
            and self.max_lower <= self.t.lower_stroke + 0.0005
            and (
                not self.t.gussets
                or (
                    self.max_seam <= 0.003
                    and self.min_diagonal >= -0.4
                    and self.max_diagonal <= math.pi + 0.05
                )
            )
            and (
                not self.t.rail_cells
                or (self.max_join <= 0.0025 and self.max_bend <= 0.8)
            )
            and not self.data.warning.number.any()
        )

    @property
    def setup(self):
        return bool(
            (
                self.t.start != "full"
                or (self.tray_moved and (not self.t.draw_required or self.drawn))
            )
            and (self.t.start == "open" or self.open_together)
            and (
                not self.t.gussets
                or self.t.start == "open"
                or self.longest_free_open_s >= 0.16 - 1e-10
            )
        )

    def report(self):
        ratio = np.divide(
            self.fz_impulse,
            9.81 * self.t.mass * self.total_air_s,
            where=self.total_air_s > 0,
            out=np.zeros(self.n),
        )
        return {
            "samples": self.samples,
            **(
                {
                    "opposed_short_end_load_s": float(self.pair_load_s),
                    "short_end_normal_impulse_Ns": self.pair_impulse.tolist(),
                    "peak_long_edge_lead_deg_under_load": float(
                        np.rad2deg(self.open_lead)
                    ),
                    "free_open_empty_s": float(self.longest_free_open_s),
                }
                if self.t.gussets
                else {}
            ),
            **(
                {
                    "max_seam_mm": float(self.max_seam * 1000),
                    "min_diagonal_rad": float(self.min_diagonal),
                    "max_diagonal_rad": float(self.max_diagonal),
                }
                if self.t.gussets
                else {}
            ),
            **(
                {
                    "max_panel_join_mm": float(self.max_join * 1000),
                    "max_panel_bend_rad": float(self.max_bend),
                }
                if self.t.rail_cells
                else {}
            ),
            "integrity": self.integrity,
            "reach_limit_m": self.t.reach_limit,
            "reach_exceeded": self.arm_exceeded,
            "peak_shoulder_wrist_m": self.peak_arm_lengths.tolist()
            if self.t.reach_limit
            else None,
            "pre_roll_s": self.time_origin,
            "peak_connect_component_mm": float(1e3 * self.peak_loop_error),
            "peak_driver_diff_rad": float(self.peak_sync_error),
            "external_force_detected": self.applied_force,
            "peak_hand_table_N": float(self.peak_hand_table),
            "longest_pad_and_floor_support_s": self.longest_transfer.tolist(),
            "interruptions_before_delivery": self.transport_losses.tolist(),
            "first_loss_before_delivery_s": self.first_loss.tolist(),
            "longest_supported_tray_lift_s": self.tray_peak_lift_s,
            "mean_tray_air_Fz_over_weight": float(
                self.tray_impulse / (self.tray_weight * self.tray_air_s)
            )
            if self.tray_air_s
            else None,
            "first_violation_at_s": self.first_violation,
            "reserve_max_xy_mm": float(self.reserve_displacement * 1000),
            **(
                {
                    "initial_deck_z_mm": 1000 * self.initial_deck_z,
                    "reserve_peak_by_layer_mm": (1000 * self.reserve_peak_xy).tolist(),
                    "reserve_max_tilt_deg": math.degrees(self.reserve_peak_tilt),
                    "reserve_peak_hand_N": self.reserve_peak_touch,
                    "reserve_hand_s": self.reserve_touch_s,
                }
                if self.t.pile_layers
                else {}
            ),
            "max_lower_indentation_mm": float(self.max_lower * 1000),
            "max_indentation_mm": float(self.max_substep_crush * 1000),
            "controlled_delivery": self.delivered.tolist(),
            "delivery_time_s": self.delivery_times.tolist(),
            "simultaneous_brace_s": self.left_brace_s,
            "peak_nonpad_hand_carton_N": self.max_link_force.tolist(),
            "max_uninterrupted_tray_pinch_s": self.max_tray_s,
            "tray_haul_m": self.max_tray_travel,
            "max_indentation_at_control_samples_mm": float(self.max_crush * 1000),
            "mean_grasped_air_Fz_over_weight": ratio.tolist(),
            "first_lift_s": self.time_first_lift.tolist(),
            "max_depth_mm": float(self.depth * 1000),
            "worst_contact": self.deepest,
            "peak_point_N": float(self.peak_contact),
            "peak_pad_carton_N": float(self.peak_pad),
            "peak_pad_tray_N": float(self.peak_tray_pad),
            "peak_hands_N": float(self.peak_arm_collision),
            "peak_palm_stem_N": float(self.peak_palm),
            "peak_rim_carton_N": float(self.peak_rim),
            "peak_ground_N": float(self.peak_ground),
            "fold_limits_rad": [float(self.min_angle), float(self.max_angle)],
            "tray_pinched": self.tray_pinched,
            "tray_carried": self.tray_moved,
            "tray_drawn": self.drawn,
            "loaded_draw_m": self.draw_m,
            "loaded_draw_s": self.draw_time,
            "draw_y_work_J": self.draw_work,
            "draw_y_peak_N": self.draw_peak,
            "bimanual_opening": self.open_together,
            "wall_contact_by_hand": self.open_contact.tolist(),
            "grasped": self.ever_pinched.tolist(),
            "max_bottom_m": self.max_lift.tolist(),
            "max_gripped_air_s": self.max_hold.tolist(),
            "max_haul_m": self.haul.tolist(),
            "carried": self.carried.tolist(),
            "warnings": self.data.warning.number.tolist(),
        }

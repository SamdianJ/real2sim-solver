"""Fail fast on a mechanically invalid model, even when the XML compiles."""

from __future__ import annotations

import hashlib

import mujoco as mj
import numpy as np

from .config import SIDES, WALLS
from .scene import build_xml, contact_pairs


def fingerprint(task):
    """Path-independent MJCF plus the content of all referenced meshes."""
    xml = build_xml(task, meshdir="assets")
    digest = hashlib.sha256(xml.encode())
    if task.hand == "2f85":
        from .linkage import ORIGINAL

        for f in sorted((ORIGINAL / "assets").glob("*.stl")):
            digest.update(f.name.encode())
            digest.update(f.read_bytes())
    return digest.hexdigest()


def check_model(m, task):
    linked = task.hand == "2f85"
    hands = {m.body(name).id for name in SIDES}
    trays = {m.body(p + "tray").id for p in task.tray_prefixes}
    boxes = {m.body(f"box{i}").id for i in range(task.ncartons)}
    roots = m.body_rootid
    joint_roots = roots[m.jnt_bodyid]

    def need(valid, why):
        if not valid:
            raise ValueError(why)

    need(
        m.opt.cone == mj.mjtCone.mjCONE_ELLIPTIC and np.all(m.geom_condim == 3),
        "Audit requires an elliptic cone with three force components",
    )
    need(m.nmocap == 0 and m.nplugin == 0, "No mocap or plugins")
    if task.pile_layers or task.pair_keys:
        allowed = {
            frozenset((m.geom(a).id, m.geom(b).id)): mu
            for a, b, mu in contact_pairs(task)
        }
        actual = [
            frozenset(pair) for pair in zip(m.pair_geom1, m.pair_geom2, strict=True)
        ]
        need(
            set(allowed) == set(actual)
            and m.npair == len(allowed)
            and np.all(m.pair_dim == 3)
            and np.all(m.pair_margin == 0)
            and np.all(m.pair_gap == 0)
            and np.allclose(
                m.pair_friction,
                [[allowed[p], allowed[p], 0.001, 0.0001, 0.0001] for p in actual],
                rtol=1e-9,
            )
            and np.allclose(m.pair_solimp, [0.95, 0.995, 0.0007, 0.5, 2.0], rtol=1e-9)
            and np.allclose(m.pair_solref, [task.solref, 1], rtol=1e-9)
            and np.all(m.pair_solreffriction == 0),
            "Unexpected contact pair or friction",
        )
    else:
        need(m.npair == 0, "Unexpected explicit contact pair")
    extra = 2 * task.rail_cells if task.panel_tc else 0
    need(
        m.neq == (6 if linked else 0) + extra
        and m.nu == (12 if linked and not task.wrist_roll else 14),
        "Unexpected number of couplings or drives",
    )
    need(np.allclose(m.opt.gravity, [0, 0, -9.81]), "Unexpected gravity")
    need(
        not (int(m.opt.disableflags) & int(mj.mjtDisableBit.mjDSBL_CONTACT)),
        "Contacts disabled",
    )
    for body in boxes | trays:
        need(
            m.jnt_type[m.body_jntadr[body]] == mj.mjtJoint.mjJNT_FREE,
            "Payload must have a free joint",
        )
        need(
            np.all(m.body_gravcomp[roots == body] == 0), "Payload gravity compensation"
        )
        if body in boxes:
            need(
                abs(m.body_subtreemass[body] - task.mass) < 1e-7,
                "Unexpected carton mass",
            )
        # One free joint followed by passive compression or hinge coordinates.
        free = m.body_jntadr[body]
        need(m.jnt_stiffness[free] == 0 and not m.jnt_limited[free], "Non-free payload")
    contact_ids = [
        m.geom(k).id
        for k in (
            "table",
            "deck",
            "west_panel",
            "east_panel",
            "north_panel",
            "south_panel",
        )
    ]
    seams = {}
    if task.gussets:
        from .gusset import CORNERS

        for first, second in CORNERS:
            stem = first + "_" + second
            contact_ids.append(m.geom(stem + "_tab").id)
            seams[m.tendon(stem + "_seam").id] = [
                m.site(stem + "_" + tip).id for tip in ("leaf", "rail")
            ]
    if task.rail_cells:
        from .paper import connectors, nodes

        contact_ids.extend(m.geom(part).id for _, part in nodes(task))
        for key, side1, side2 in connectors(task):
            seams[m.tendon(key).id] = [m.site(side1).id, m.site(side2).id]
    if task.pile_layers:
        for prefix in task.tray_prefixes[1:]:
            contact_ids.extend(
                m.geom(prefix + k).id for k in ("deck", *(w + "_panel" for w in WALLS))
            )
        mass = task.base_mass + 2 * task.wall_density * task.tray_h * (
            task.tray_x + task.tray_y - 2 * task.tray_h - 0.010
        )
        need(
            np.allclose(m.body_subtreemass[list(trays)], mass, rtol=1e-8),
            "Unexpected pile load",
        )
    for side in SIDES:
        contact_ids.extend(
            m.geom(side + "_" + s + "_pad").id for s in ("minus", "plus")
        )
    for i in range(task.ncartons):
        names = (
            [""]
            + (["_top", "_minus", "_plus"] if task.compliant else [])
            + (["_base_minus", "_base_plus"] if task.lower else [])
        )
        contact_ids.extend(m.geom(f"box{i}" + s).id for s in names)
    need(
        np.all(m.geom_contype[contact_ids] == 1)
        and np.all(m.geom_conaffinity[contact_ids] == 1),
        "Missing environmental contact surface",
    )
    for i in range(m.neq):
        kind = int(m.eq_type[i])
        a, b = m.eq_obj1id[i], m.eq_obj2id[i]
        need(
            a >= 0 and b >= 0 and kind in (mj.mjtEq.mjEQ_CONNECT, mj.mjtEq.mjEQ_JOINT),
            "Illegal attachment",
        )
        if i >= 6 and extra:
            name = m.equality(i).name
            need(
                kind == mj.mjtEq.mjEQ_CONNECT
                and m.eq_objtype[i] == mj.mjtObj.mjOBJ_SITE
                and m.eq_active0[i]
                and "_join" in name
                and seams.get(m.tendon(name).id) == [a, b]
                and np.all(roots[m.site_bodyid[[a, b]]] == m.body("tray").id),
                "Panel seam outside tray or not between paired sites",
            )
            continue
        ids = roots if kind == mj.mjtEq.mjEQ_CONNECT else joint_roots
        need(ids[a] == ids[b] and ids[a] in hands, "Equality outside a single hand")
    for sig in m.exclude_signature:
        a, b = divmod(int(sig), 65536)
        need(roots[a] == roots[b] and roots[a] in hands, "Cross-body contact exclusion")
    owners = []
    for i in range(m.ntendon):
        start = m.tendon_adr[i]
        s = slice(start, start + m.tendon_num[i])
        if i in seams:
            ids = m.wrap_objid[s]
            web = "_join" in m.tendon(i).name
            from .gusset import tension

            restraint = tension(task, web)
            limited = restraint["limited"] == "true"
            need(
                np.all(m.wrap_type[s] == mj.mjtWrap.mjWRAP_SITE)
                and np.array_equal(ids, seams[i])
                and np.all(roots[m.site_bodyid[ids]] == m.body("tray").id)
                and bool(m.tendon_limited[i]) == limited
                and (
                    not limited
                    or (
                        np.allclose(m.tendon_range[i], restraint["range"])
                        and np.allclose(
                            m.tendon_solref_lim[i], restraint["solreflimit"]
                        )
                        and np.allclose(
                            m.tendon_solimp_lim[i, :3], restraint["solimplimit"]
                        )
                    )
                )
                and np.all(m.tendon_lengthspring[i] == 0)
                and np.isclose(m.tendon_stiffness[i], 0 if web else task.seam_k)
                and np.isclose(m.tendon_damping[i], 0 if web else task.seam_c),
                "Seam must be a passive connector within one tray",
            )
            owners.append(m.body("tray").id)
            continue
        need(
            np.all(m.wrap_type[s] == mj.mjtWrap.mjWRAP_JOINT),
            "Only internal fixed tendons are used",
        )
        owner = set(joint_roots[m.wrap_objid[s]])
        need(len(owner) == 1 and owner <= hands | trays, "Cross-body tendon")
        if owner <= trays:
            need(not m.tendon_limited[i], "Tray tendon acting as a mechanical stop")
        owners.append(owner.pop())
    for prefix in task.tray_prefixes:
        for wall in WALLS:
            key = prefix + wall
            j = m.joint(key).id
            need(
                bool(m.jnt_limited[j]) == bool(task.wall_limit), "Unexpected flap limit"
            )
            if task.wall_limit:
                need(
                    np.allclose(m.jnt_range[j], [0.035, task.wall_limit], rtol=1e-9),
                    "Flap range changed",
                )
            if task.overfold_k:
                tendon = m.tendon(key + "_overfold").id
                k = m.tendon_adr[tendon]
                need(
                    m.tendon_num[tendon] == 1
                    and m.wrap_objid[k] == j
                    and m.wrap_prm[k] == 1.0,
                    "Incorrect overfold hinge",
                )
                need(
                    np.allclose(
                        m.tendon_lengthspring[tendon], [-np.pi, task.open_angle]
                    ),
                    "Overfold onset changed",
                )
                need(
                    np.isclose(m.tendon_stiffness[tendon], task.overfold_k),
                    "Overfold stiffness changed",
                )
    for i, kind in enumerate(m.actuator_trntype):
        ref = m.actuator_trnid[i, 0]
        need(
            int(kind) in (mj.mjtTrn.mjTRN_JOINT, mj.mjtTrn.mjTRN_TENDON),
            "Unexpected transmission",
        )
        owner = owners[ref] if kind == mj.mjtTrn.mjTRN_TENDON else joint_roots[ref]
        need(owner in hands, "Actuation outside a wrist")
    need(
        np.all(m.actuator_forcelimited) and np.all(m.actuator_ctrllimited),
        "Unbounded actuator",
    )
    return {
        "free_cartons": len(boxes),
        "free_trays": len(trays),
        "internal_equalities": m.neq,
        "internal_exclusions": m.nexclude,
        "contact_surfaces_checked": len(contact_ids),
        "actuator_targets": "hands_only",
        "payload_gravity_compensation": False,
    }

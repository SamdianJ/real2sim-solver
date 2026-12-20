"""Use MuJoCo's native visual discard with a verified collision-ID bijection."""

import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

from ..scene import build_xml

INVARIANTS = [
    "body_mass",
    "body_inertia",
    "body_ipos",
    "body_iquat",
    "body_quat",
    "body_pos",
    "body_gravcomp",
    "jnt_type",
    "jnt_range",
    "jnt_stiffness",
    "jnt_stiffnesspoly",
    "jnt_axis",
    "dof_armature",
    "dof_damping",
    "dof_frictionloss",
    "eq_type",
    "eq_obj1id",
    "eq_obj2id",
    "eq_data",
    "eq_solref",
    "eq_solimp",
    "tendon_adr",
    "tendon_num",
    "tendon_stiffness",
    "tendon_damping",
    "tendon_lengthspring",
    "wrap_type",
    "wrap_objid",
    "wrap_prm",
    "pair_dim",
    "pair_friction",
    "pair_solref",
    "pair_solimp",
    "actuator_gainprm",
    "actuator_biasprm",
    "actuator_trnid",
    "sensor_type",
    "sensor_objid",
    "site_bodyid",
    "site_pos",
    "site_quat",
    "qpos0",
    "qpos_spring",
]
COLLISION = [
    "bodyid",
    "type",
    "contype",
    "conaffinity",
    "condim",
    "group",
    "priority",
    "solref",
    "solimp",
    "size",
    "pos",
    "quat",
    "friction",
    "margin",
    "gap",
    "rbound",
    "aabb",
]


def headless(env):
    full = env.model
    root = ET.fromstring(build_xml(env.task))
    root.find("compiler").set("discardvisual", "true")
    m = mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))
    ids = np.array([full.geom(m.geom(i).name).id for i in range(m.ngeom)], np.int32)
    active = np.flatnonzero(full.geom_contype | full.geom_conaffinity)
    np.testing.assert_array_equal(ids, active)
    for k in INVARIANTS:
        np.testing.assert_array_equal(getattr(full, k), getattr(m, k), err_msg=k)
    for k in COLLISION:
        field = "geom_" + k
        np.testing.assert_array_equal(
            getattr(full, field)[ids], getattr(m, field), err_msg=field
        )
    for field in ("pair_geom1", "pair_geom2"):
        np.testing.assert_array_equal(getattr(full, field), ids[getattr(m, field)])
    for i in np.flatnonzero(m.geom_type == mj.mjtGeom.mjGEOM_MESH):
        new = m.mesh(m.geom_dataid[i])
        old = full.mesh(full.geom_dataid[ids[i]])
        for k in ("vert", "face"):

            def elements(model, mesh, kind):
                begin = int(getattr(mesh, kind + "adr")[0])
                end = begin + int(getattr(mesh, kind + "num")[0])
                return getattr(model, "mesh_" + kind)[begin:end]

            np.testing.assert_array_equal(elements(full, old, k), elements(m, new, k))
    d = mj.MjData(m)
    spec = mj.mjtState.mjSTATE_INTEGRATION
    state = np.empty(mj.mj_stateSize(full, spec))
    mj.mj_getState(full, env.data, state, spec)
    mj.mj_setState(m, d, state, spec)
    mj.mj_forward(m, d)
    for k in ("qpos", "qvel", "qacc_warmstart", "ctrl", "xpos", "xquat", "ten_length"):
        np.testing.assert_array_equal(getattr(d, k), getattr(env.data, k), err_msg=k)
    return m, d, ids

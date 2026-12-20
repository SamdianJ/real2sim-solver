"""Export the visible MuJoCo geometry of one stored pose for the header illustration."""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np


ROOT = Path(__file__).resolve().parents[2]


def export(phase, destination):
    archive = json.loads(Path(__file__).with_name("poses.json").read_text())
    media = json.loads((ROOT / "evidence/stone/media.json").read_text())
    if archive["trajectory_sha256"] != media["clips"]["success"]["trajectory_sha256"]:
        raise ValueError("Review poses against the current trajectory")
    model = mj.MjModel.from_xml_path(
        str(ROOT / "runners/stone/stone/scenes/gusset/full.xml")
    )
    data = mj.MjData(model)
    pose = archive["poses"][phase]
    data.qpos[:] = pose["qpos"]
    mj.mj_forward(model, data)
    roots = {"tray", *(f"box{i}" for i in pose["boxes"])}
    if phase != "release":
        roots.update(("left", "right"))
    shapes = {}
    records = []
    tray = data.body("tray")
    basis = tray.xmat.reshape(3, 3).T
    for i in range(model.ngeom):
        geom = model.geom(i)
        root = model.body(int(model.body_rootid[geom.bodyid[0]])).name
        if root not in roots or geom.group[0] == 3 or geom.rgba[-1] == 0:
            continue
        kind = mj.mjtGeom(int(geom.type[0])).name.removeprefix("mjGEOM_")
        name = geom.name or model.body(int(geom.bodyid[0])).name
        material = model.mat(int(geom.matid[0])).name if geom.matid[0] >= 0 else "gray"
        mesh_name = None
        if kind == "MESH":
            mesh = model.mesh(int(geom.dataid[0]))
            mesh_name = mesh.name
            if mesh_name not in shapes:
                vertices = int(mesh.vertadr[0])
                faces = int(mesh.faceadr[0])
                shapes[mesh_name] = [
                    model.mesh_vert[
                        vertices : vertices + int(mesh.vertnum[0])
                    ].tolist(),
                    model.mesh_face[faces : faces + int(mesh.facenum[0])].tolist(),
                ]
        pos = basis @ (data.geom_xpos[i] - tray.xpos)
        rot = basis @ data.geom_xmat[i].reshape(3, 3)
        records.append(
            dict(
                name=name,
                root=root,
                kind=kind,
                material=material,
                pos=pos.tolist(),
                rot=rot.tolist(),
                size=geom.size.tolist(),
                mesh=mesh_name,
            )
        )
    degrees = {
        key: float(np.degrees(data.joint(key).qpos[0]))
        for key in ("west", "east", "north", "south")
    }
    print(phase, pose["step"], len(records), degrees)
    destination.write_text(
        json.dumps(dict(shapes=shapes, records=records, phase=phase))
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase")
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    export(args.phase, args.destination)

"""Same-state CUDA differential checks. No trajectory timing is collected."""

import argparse
from copy import copy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import warp as wp
from mujoco_warp._src import collision_driver, smooth, solver

from ..paper_gym import episode
from . import DEFAULT_PRESET
from .assembly import Assembly
from .bridge import PRESETS, versions
from .env import Batch
from .stats import write
from .verify_solver import SOLVERS, verify

CONTACT_FIELDS = (
    "worldid",
    "geom",
    "pos",
    "dist",
    "frame",
    "includemargin",
    "friction",
    "solref",
    "solreffriction",
    "solimp",
    "dim",
    "type",
    "adhesion",
)


def contacts(data):
    """Compare multisets, ignoring only append order and temporary indices."""
    n = int(data.nacon.numpy()[0])
    if not 0 < n <= data.naconmax or data.overflow.numpy().any():
        raise ValueError("invalid comparison state")
    values = np.hstack(
        [getattr(data.contact, k).numpy()[:n].reshape(n, -1) for k in CONTACT_FIELDS]
    )
    if not np.isfinite(values).all():
        raise ValueError("non-finite contact")
    return values[np.lexsort(values.T[::-1])]


def _pairs(d, ctx):
    n = int(d.ncollision.numpy()[0])
    if not 0 < n <= d.naconmax or len(ctx.collision_worldid) != d.naconmax:
        raise ValueError("unexpected number of broadphase candidates")
    rows = np.column_stack(
        [
            a.numpy()[:n]
            for a in (ctx.collision_worldid, ctx.collision_pair, ctx.collision_pairid)
        ]
    )
    return rows[np.lexsort(rows.T[::-1])]


def check_grouping(preset, device, samples=None):
    """Test complete and partial warps. Include heterogeneous measured poses.

    Pair IDs, sensor IDs, multiplicity and world IDs must match, including
    rejected candidates that never become contacts. Use native GJK/EPA for
    both comparisons to isolate the effect of the changed work order.
    """
    import mujoco_warp as mw

    from ..config import Task
    from ..env import PackingEnv
    from ..paper_stages import NAMES, load_start
    from .cohorts import Cohorts
    from .geometry import headless
    from .streams import ConvexStreams

    cfg = PRESETS[preset]
    if not cfg.grouped_pairs:
        return []
    results = []
    with wp.ScopedDevice(device), PackingEnv(Task.gusset()) as env:
        env.reset(seed=0)
        model, initial, _ = headless(env)
        m = mw.put_model(model)
        m.opt.broadphase = mw.BroadphaseType.NXN
        m.block_dim.convex_ccd = cfg.ccd_threads
        starts = [env.data.qpos.copy()]
        for stage in NAMES:
            load_start(stage).restore(env)
            starts.append(env.data.qpos.copy())
        poses = np.array(starts, dtype=np.float32)
        for n in (33, 64):
            d = mw.put_data(
                model, initial, nworld=n, nconmax=cfg.nconmax, njmax=cfg.njmax
            )
            s = ConvexStreams(m, d, True)
            order = Cohorts(m, d)
            for stage in ("pick2", "insert", "mixed"):
                indices = (
                    np.arange(n) % len(poses)
                    if stage == "mixed"
                    else np.full(n, list(NAMES).index(stage) + 1)
                )
                d.qpos.assign(poses[indices])
                smooth.kinematics(m, d)
                s.grouping = None
                s.step(m, d)
                ref, original = _pairs(d, s.main), contacts(d)
                s.grouping = order
                s.step(m, d)
                grouped, actual = _pairs(d, s.main), contacts(d)
                np.testing.assert_array_equal(grouped, ref)
                np.testing.assert_array_equal(actual, original)
                # Only one copy of each sorted multiset is needed. Hash
                # the native side separately before exporting the grouped
                # arrays so an offline audit can repeat the comparison.
                if samples is not None:
                    prefix = f"grouping_{preset}_{n}_{stage}_"
                    samples[prefix + "pairs"] = grouped
                    samples[prefix + "contacts"] = actual
                results.append(
                    {
                        "stage": stage,
                        "worlds": n,
                        "tile": order.tile,
                        "candidates": len(ref),
                        "contacts": len(original),
                        "qpos_sha256": sha256(poses[indices].tobytes()).hexdigest(),
                        "pairs_sha256": sha256(grouped.tobytes()).hexdigest(),
                        "contacts_sha256": sha256(actual.tobytes()).hexdigest(),
                        "native_pairs_sha256": sha256(ref.tobytes()).hexdigest(),
                        "native_contacts_sha256": sha256(
                            original.tobytes()
                        ).hexdigest(),
                    }
                )
            del order, s, d
    return results


def check_frames(reference, actual, allow_pivot):
    if not allow_pivot:
        np.testing.assert_array_equal(reference, actual)
        return 0
    # First seven columns are world, two geoms, xyz, distance. The next
    # nine are the contact frame, followed by all material properties.
    np.testing.assert_array_equal(reference[:, :7], actual[:, :7])
    np.testing.assert_array_equal(reference[:, 16:], actual[:, 16:])
    changed = (reference[:, 7:16] != actual[:, 7:16]).any(axis=1)
    nonzero = changed & (reference[:, 7:10] != 0).any(axis=1)
    if nonzero.any():
        raise ValueError("unexpected change to nonzero contact frame")
    frame = actual[changed, 7:16].reshape(-1, 3, 3)
    np.testing.assert_allclose(
        frame @ frame.swapaxes(1, 2), np.broadcast_to(np.eye(3), frame.shape), atol=2e-6
    )
    return int(changed.sum())


def check_assembly(m, data, solve=None):
    # Leave the integration data intact. This scratch copy is only allowed
    # to write the temporary Hessian and the J.T @ force output.
    d = copy(data)
    d.qfrc_constraint = wp.zeros_like(data.qfrc_constraint)
    ctx = SimpleNamespace(done=wp.zeros(d.nworld, dtype=bool), compact_d_full=None)
    from .schedule import ScheduledAssembly

    assembly = (
        ScheduledAssembly(m, d, solve, poison=True)
        if solve is not None
        else Assembly(m, d)
    )
    native = wp.zeros((d.nworld, m.nv_pad, m.nv_pad), dtype=float)
    fast = wp.zeros_like(native)
    wp.launch(
        solver._update_gradient_init_h_sparse(False),
        dim=(d.nworld, m.nv_pad, solver._INIT_H_SECTOR),
        inputs=[
            m.nv,
            m.M_elemid,
            d.nf,
            d.M,
            d.efc.D,
            d.efc.state,
            d.dof_frictionadr,
            d.cdof_dof,
            ctx.done,
        ],
        outputs=[native],
    )
    assembly.initialize(ctx.done, fast)
    if solve is None:
        np.testing.assert_array_equal(np.triu(fast.numpy()), np.triu(native.numpy()))
    else:
        i, j = np.triu_indices(m.nv)
        t = solve.tree.numpy()
        live = (solve.strips.numpy()[:, t[i]] & (1 << t[j])) != 0
        live |= t[i] == t[j]
        actual, expected = fast.numpy()[:, i, j], native.numpy()[:, i, j]
        np.testing.assert_array_equal(actual[live], expected[live])
        assert not expected[~live].any() and np.isnan(actual[~live]).all()
    # No DOF friction term here. Both paths add it in the same native
    # initialization call, which is intentionally omitted for this comparison.
    solver._update_qfrc_constraint_blocks(m, d, ctx, d.nefc)
    f = d.qfrc_constraint.numpy()
    d.qfrc_constraint.zero_()
    assembly.scatter(ctx, d.nefc)
    g = d.qfrc_constraint.numpy()
    np.testing.assert_allclose(f, g, atol=5e-5, rtol=1e-5)
    return float(abs(g - f).max())


def check_mass(m, d, prepared):
    """Compare native joint factor/solve, split factor/solve and a CPU residual."""
    prepared.begin(m, d)
    split = prepared.solve(m, d).numpy()
    both = wp.empty_like(d.qacc)
    smooth.factor_solve_i(
        m,
        d,
        prepared.matrix,
        wp.empty_like(d.qLD),
        wp.empty_like(d.qLDiagInv),
        both,
        d.efc.Ma,
        store_factor=False,
    )
    native = both.numpy()
    index = m.M_elemid.numpy()
    row, col = np.nonzero(np.tril(index >= 0))
    mass = np.zeros((d.nworld, m.nv, m.nv))
    mass[:, row, col] = prepared.matrix.numpy()[:, index[row, col]]
    mass[:, col, row] = mass[:, row, col]
    rhs = d.efc.Ma.numpy().astype(float)
    residual = np.linalg.norm(
        (mass @ split[..., None])[..., 0] - rhs, axis=1
    ) / np.linalg.norm(rhs, axis=1)
    delta = np.linalg.norm(split - native, axis=1) / np.linalg.norm(native, axis=1)
    if not (np.max(residual) < 1e-4 and np.max(delta) < 1e-4):
        raise AssertionError((residual, delta))
    return {
        "inertia_relative_residual": float(residual.max()),
        "inertia_relative_delta": float(delta.max()),
    }


def check_structure(s):
    """Verify each elimination front against the live Jacobian on the host."""
    if not s.settings.symbolic:
        return {}
    system = s.component_solve
    plan, groups = system.plan.numpy(), system.groups.numpy()
    e = s.d.efc
    tree = system.tree.numpy()
    heads, sizes = e.jtdaj_adr.numpy(), e.J_rownnz.numpy()
    starts, indices = e.J_rowadr.numpy(), e.J_colind.numpy()
    edges = []
    writes = []
    for w, n in enumerate(e.jtdaj_nblock.numpy()):
        adj = [{i} for i in range(23)]
        for row in heads[w, :n]:
            first = starts[w, row]
            ids = indices[w, 0, first : first + sizes[w, row]]
            support = set(map(int, tree[ids]))
            for i in support:
                adj[i].update(support)
        edges.append((sum(map(len, adj)) - 23) // 2)

        def bits(nodes):
            return sum(1 << j for j in nodes)

        required = [set() for _ in range(23)]
        phases = []
        for phase in range(3):
            active = {i for i, j in enumerate(plan[w, :, 0]) if j == phase}
            phases.append([k - 3 for k in sorted(active)])
            for i in active:
                if adj[i] & active != {i} or len(adj[i]) > 4:
                    raise AssertionError("coupled pivots in the same front")
                if plan[w, i, 1] != bits(adj[i] - {i}):
                    raise AssertionError("incorrect Schur neighbors")
                for j in adj[i] - {i}:
                    required[min(i, j)].add(max(i, j))
            for i in active:
                for j in adj[i] - {i}:
                    adj[j].update(adj[i] - {i})
                    adj[j].discard(i)
                adj[i].clear()
        expected = np.zeros(23, int)
        for i in range(23):
            seen = set(adj[i])
            while seen:
                wider = set.union(*(adj[j] for j in seen))
                if wider == seen:
                    expected[min(seen)] = bits(seen)
                    required[i].update(j for j in seen if j > i)
                    break
                seen = wider
        np.testing.assert_array_equal(expected, groups[w])
        if s.settings.scheduled:
            phases.append(expected[expected != 0].tolist())
            for queue, entries in zip(system.queue.numpy()[w], phases, strict=True):
                np.testing.assert_array_equal(
                    queue[: 1 + len(entries)], [len(entries), *entries]
                )
            np.testing.assert_array_equal(
                system.strips.numpy()[w], [bits(row) for row in required]
            )
            writes.append(sum(map(len, required)))
    return {"structural_edges": edges, "plan_verified": True, "upper_blocks": writes}


def check_scene(stage="insert", device="cuda:0", steps=6, preset=DEFAULT_PRESET):
    rows = []
    with (
        Batch(2, stage=stage, settings=preset, device=device, evaluator="verify") as b,
        wp.ScopedDevice(b.engine.device),
    ):
        b.reset()
        i = b.worlds[0].steps
        actions = episode("success")[2][i : i + steps]
        s = b.engine
        streams = s.bridge.streams.convex
        if streams is None or s.assembly is None:
            raise ValueError("the verification preset must use both optimized kernels")
        for k, action in enumerate(actions):
            cmd = np.stack([action, action.copy()])
            cmd[1, [0, 7]] += np.array([0.007, -0.005], dtype=cmd.dtype)
            x, r, _, _, infos = b.step(cmd)
            if any(
                not info["integrity"] or info["gpu_flags"] or info["recorder_flags"]
                for info in infos
            ) or not (np.isfinite(x).all() and np.isfinite(r).all()):
                raise ValueError("invalid comparison interval")
            m, d = s.m, s.d
            structure = check_structure(s)
            error = check_assembly(
                m, d, s.component_solve if s.settings.scheduled else None
            )
            mass = s.bridge.streams.mass
            inertia = check_mass(m, d, mass) if mass is not None else {}
            # Recompute the unmodified CCD on the same live poses. A robust
            # preset may recover pairs that native EPA reported as touching.
            # Verify such pairs with two independent double precision oracles.
            boundary = contacts(d)
            collision_driver.collision(m, d)
            ref = contacts(d)
            extra = []
            if s.settings.retry_epa:
                from .verify_frames import check_additions

                boundary, extra = check_additions(
                    ref, boundary, s.bridge.solver.mj_model, d.qpos.numpy()
                )
            matched = ref
            replacements = []
            if s.settings.multi_axis:
                from .verify_frames import check_replacements

                matched, boundary, replacements = check_replacements(
                    ref, boundary, s.bridge.solver.mj_model, d.qpos.numpy()
                )
            pivots = check_frames(matched, boundary, s.settings.condition_frames)
            streams.step(m, d)
            np.testing.assert_array_equal(contacts(d), ref)
            rows.append(
                {
                    "control_step": i + k + 1,
                    "contacts_exact": len(matched) - pivots,
                    "corrected_frames": pivots,
                    "confirmed_extra_pairs": extra,
                    "confirmed_replacements": replacements,
                    "inertia_exact": True,
                    "max_abs_Jt_force_delta": error,
                    **structure,
                    **inertia,
                }
            )
        if len(rows) != steps:
            raise ValueError("verification segment exhausted")
        return rows


def replay_check(preset, device, steps=12):
    """Check two resets on one device and one graph, without a speed claim."""
    with Batch(
        1, stage="insert", settings=preset, device=device, evaluator="verify"
    ) as b:
        start = b.worlds[0].steps
        u = episode("success")[2][start : start + steps]

        def play():
            b.reset()
            samples = []
            for a in u:
                x, reward, end, tr, info = b.step(a[None])
                if end[0] or tr[0] or not info[0]["integrity"]:
                    raise ValueError("invalid replay window")
                world = b.worlds[0]
                samples.append(np.r_[x[0], reward, world.data.qpos, world.data.qvel])
            return np.array(samples)

        a, c = play(), play()
        if PRESETS[preset].deterministic:
            np.testing.assert_array_equal(a, c)
        diff = abs(a - c)
        return {
            "preset": preset,
            "stage": "insert",
            "steps": len(u),
            "determinism": int(b.engine.m.opt.deterministic),
            "action_sha256": sha256(u.tobytes()).hexdigest(),
            "state_sha256": [sha256(s.tobytes()).hexdigest() for s in (a, c)],
            "exact": bool(np.array_equal(a, c)),
            "max_abs_proprio": float(diff[:, :54].max()),
            "max_abs_reward": float(diff[:, 54].max()),
            "max_abs_qpos": float(diff[:, 55 : 55 + 289].max()),
            "max_abs_qvel": float(diff[:, 55 + 289 :].max()),
        }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument(
        "--replay-check",
        action="store_true",
        help="repeat the insertion window on a native deterministic graph and this preset",
    )
    cli.add_argument(
        "--preset",
        choices=[
            name for name, spec in PRESETS.items() if spec.split_ccd and spec.assembly
        ],
        default=DEFAULT_PRESET,
    )
    args = cli.parse_args()
    raw = args.out.with_suffix(".npz")
    samples = {}
    if (
        args.out.exists()
        or raw == args.out
        or (PRESETS[args.preset].grouped_pairs and raw.exists())
    ):
        cli.error("choose a new output stem")
    wp.config.log_level = wp.LOG_WARNING
    rows = {
        "preset": args.preset,
        "versions": versions(),
        "directions": {cls.__name__: verify(args.device, cls) for cls in SOLVERS},
        "pair_grouping": check_grouping(args.preset, args.device, samples),
        "fields": list(CONTACT_FIELDS),
        "worlds": 2,
        "scenes": {
            stage: check_scene(stage, args.device, preset=args.preset)
            for stage in ("draw", "unfold", "pick1", "insert", "withdraw")
        },
    }
    if args.replay_check:
        rows["reset_check"] = [
            replay_check(name, args.device) for name in ("stable", args.preset)
        ]
    if samples:
        from ..v41 import digest

        np.savez_compressed(raw, **samples)
        rows["grouping_samples_sha256"] = digest(raw)
    write(args.out, rows)
    print("Checked", len(rows["scenes"]), "stages and", len(SOLVERS), "linear solves")


if __name__ == "__main__":
    main()

# Stone C10 on MuJoCo 4.1 and CUDA

On an RTX 5070 Ti Laptop GPU, `symbolic` improved median full-episode RTF from 0.454 to 0.815 on the video-paced demonstration with native contacts, a **1.79×** paired speedup. Training defaults to `sat_bidir` with degenerate contact handling. Both positive and all three negative demonstrations reproduced the target events. Its median Gym RTF was 0.914 and the CUDA-scored interface reached 0.982. Holding the contact algorithm and logging fixed, all four full episodes passed. Median throughput rose from 15.27 to 24.58 steps/s (**1.609×**) with the optimized constraint path. With matching device-side logging in both orders, the CUDA training path including contact corrections achieved a **2.19×** speedup over its native GPU control. These single-world measurements exclude policy inference. Episode averages cannot guarantee a 40 ms deadline for each cycle.

**Aggregate throughput with 64 environments.** Each environment runs 3,977 steps from tray pickup to withdrawal, alternating between two reference action sequences across environments. Grouping geometry pairs and optimizing the sparse solve raised the two-run median in `batch5` from 232.14 to **523.73 environment steps/s (2.26×)**. Both `sat_bidir` and `sat_bidir_grouped` completed 128/128 six-carton replays. These scripted trials do not estimate policy success. In separate 25 Hz single-environment trials, 56.32% and 57.41% of actions met their deadlines. Insertion was the slowest stage. The speedups use different baselines and cannot be multiplied.

**Excluded contact miss.** A third configuration, `sat_bidir64`, completed 127/128 replays. In `batch5/2` world 34 at 49.9215 s, CPU double-precision distance and an independent separating-axis projection both found 88.24 µm of overlap between one right finger pad and carton 0. The GPU produced no row for that contact and zero normal load. The frozen pose reproduced the miss. All ten positive and negative offsets along the normal passed. This numerical failure disqualifies full-episode speed comparisons involving that configuration.

[Runner](README.md) · [Results](stone/reports/gusset41/gpu/summary.json) · [Per-step samples](stone/reports/gusset41/gpu/samples.npz) · [Parallel histories](stone/reports/gusset41/gpu/batches.npz) · [Earlier carton histories](stone/reports/gusset41/gpu/history.npz) · [Learning traces](stone/reports/gusset41/gpu/learners.npz) · [Reset evidence](stone/reports/gusset41/gpu/probes.npz) · [中文](GPU.zh.md)

## Run the scene

Tested on Linux x86-64 with CPython 3.12.3, MuJoCo Python and runtime 4.1.0, MuJoCo Warp 4.1.0, Newton 1.9.0 and Warp 1.20.1. The CUDA path checks the solver ABI at startup. First use compiles kernels. On a machine without CUDA select `StonePackingGusset-v0` explicitly for CPU execution.

Start at the repository root and run the examples in one shell. Use a new path for each output.

```bash
cd runners/stone
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-gpu.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 LP_NUM_THREADS=1
out=$(mktemp -d)
python -m stone.paper_quickstart
python -m stone.gpu.evidence check
python -m stone.gpu.report --out "$out/inspection.html"
python -m stone.gpu.bench run --modes paced --limit 10 --out "$out/smoke"
```

The last command runs ten cycles. A valid prefix exits normally with full-task `passed=false`. The optional offline inspection page has Chinese controls for step time, peak normal force, packed count, errors and throughput.

## Training

```python
import gymnasium as gym
import numpy as np
import stone
from stone.paper_gym import episode

with gym.make("StonePackingGussetGPU-v0") as env:
    obs, info = env.reset(seed=0)
    _, _, actions, _ = episode("paced")
    obs, reward, terminated, truncated, info = env.step(actions[0])

vec = gym.make_vec("StonePackingGussetGPU-v0", num_envs=4,
                   stage=[None, "unfold", "insert", "before_drop"])
try:
    obs, info = vec.reset(seed=0)
    actions = np.zeros((4, 14), np.float32)
    obs, rewards, terminal, trunc, info = vec.step(actions)
    done = terminal | trunc
    if done.any():
        obs, reset_info = vec.reset(options={"reset_mask": done})
finally:
    vec.close()
```

Each world accepts 14 normalized increments. The left wrist comes first. The seven channels are x, y, z, yaw, pitch, gap and roll. A zero increment holds the current servo goal. The simulator interpolates the commands over the 40 ms policy interval. The 54 float32 values in `obs["proprio"]` include 14 joint positions, 14 velocities, 14 motor targets and two 6D wrist wrenches. Keep object labels, contacts and privileged diagnostics out of policy inputs. Use the CPU environment with `images=True` for calibrated head and wrist camera observations.

The default starts at the folded stack. Pass any of the [23 verified stages](stone/paper_stages.py) or one stage per world. Resets restore integration state, servo targets and audit history. Subsequent steps take only caller actions. Store terminal transitions before a masked reset. Continuing worlds retain their state. The per-world stage stays fixed for the lifetime of the instance. A seed does not randomize the physical parameters.

- `settings="baseline"` takes Newton's standard solver step at every substep. The optimized default is `sat_bidir`.
- `evaluator="window"` scores all 80 substep records in time order on the host. `reference` calls the original scalar audit at each substep. `verify` compares both on the same recording. Delivery requires simultaneous, sustained pad and deck support. Independent maxima across one interval would miss a break in grip.
- `stone.gpu.env.Batch` returns batched NumPy arrays. `stone.gpu.device.DevicePhysics` consumes Warp float32[B,14] arrays, returning device observations and sticky error flags. Copy outputs for retention. This lower-level interface omits reward, termination and task integrity gates. Use the scored interface for RL. Gym runs physics on CUDA with action preparation, reward and termination on the host.

## View a live CUDA scene

Rendering requires OpenGL. On headless Linux, set `export MUJOCO_GL=egl` before starting Python. With the imports above, `render()` returns one RGB image for a single environment or an ordered tuple of images in vector mode.

```python
with gym.make("StonePackingGussetGPU-v0", stage="insert",
              render_mode="rgb_array", camera="overview", width=800, height=600) as view:
    obs, _ = view.reset(seed=0)
    frame = view.render()
    assert frame.shape == (600, 800, 3) and frame.dtype == np.uint8
```

Only an explicit render reads positions from the device. A separate display model uses `mj_fwdKinematics` and OpenGL to draw the full geometry without running CPU collisions, solving forces or writing back to the simulator. The policy still receives the 54 values. Timing excludes rendering.

### Sampling directly on CUDA

The default single-world preset is `sat_bidir`. Choose `settings="sat_bidir_grouped"` to group convex candidates by geometry across worlds and schedule elimination in batches. Contact checks and task gates are identical. Native controls, past two-axis screens and diagnostics retain separate preset names.

[TensorEnv](stone/gpu/tensor.py) takes a contiguous Warp float32[B,14] action buffer. It returns float32[B,54] proprioception, float32[B] rewards, two bool[B] end flags and a diagnostic dictionary. Construction prepares the CPU initial state and curriculum history. Commands, dynamics, scoring and automatic resets then run on the same CUDA device. The final line of this four-world smoke test reads the error flags back to the host.

```python
import warp as wp
from stone.gpu.tensor import TensorEnv

stages = [None, "unfold", "insert", "before_drop"]
with TensorEnv(len(stages), stage=stages, settings="sat_bidir_grouped") as env:
    obs = env.reset()
    actions = wp.zeros((len(stages), 14), dtype=wp.float32, device=env.device)
    prior = wp.clone(obs)
    obs, reward, terminated, truncated, info = env.step(actions)
    terminal_obs = wp.clone(info["final_observation"])
    assert not info["errors"].numpy().any()
```

**Same-step reset**　A terminated or truncated world returns its next initial observation. Use `final_observation` to bootstrap timeouts. Other worlds keep advancing. Outputs are reused, so clone any transition data you retain. Use the same CUDA stream for the policy and environment, or synchronize cross-stream use explicitly. Discard transitions with nonzero `errors` for invalid actions, numerical faults or exhausted capacity. Ordinary failures and task integrity penalties still carry a learning signal. `is_success`, `packed`, `integrity` and `spilled` are diagnostics.

To diagnose an error in world i, read `int(info["errors"].numpy()[i])`. Decode bits 0 through 12 as `mujoco_warp.OverflowType`. Bit 13 flags an unresolved mesh penetration discrepancy. Bits 16 through 23 flag a non-finite action, bad pivot, wrong substep count, non-finite observation, invalid contact Jacobian layout, inconsistent early convergence, unresolved contact frame and bad substep record, respectively. Bit numbering starts at zero. The environment uses bits through 23. The training example uses bit 24 in its own log for non-finite rewards. The short-window benchmark uses bit 24 for an end flag, loss of integrity or non-finite output. Diagnostic readback synchronizes the device. Timing runs store flags on CUDA and read back after the last step.

[CUDA scoring](stone/gpu/score.py) aggregates actual loads per substep, scans the grip, delivery and support history per carton in time order, then evaluates tray state, integrity, potential differences and termination per world. Load, time and geometry checks use double precision. MJWarp dynamics remain float32.

## Preserving the scene

The [bridge](stone/gpu/bridge.py) uses Newton's ModelBuilder, world replication, SolverMuJoCo, Control and State. The MJCF importer did not accept the polynomial joint stiffness in this scene. Its export also lacked wrist sensors. A temporary in-memory copy with scalar stiffness is used exclusively to establish coordinate layout. After checking body order, joint types and addresses, and actuator mapping, the bridge installs the original compiled physics model in the same solver's MJWarp backend. Every integration reads the physical coefficients. The control boundary updates Newton state and refreshes sensors.

| Response | Representation and checks |
| --- | --- |
| Drawing, carrying and supporting the stack | 166 bodies, 23 trees and 268 velocity DOFs. The active tray, ten cartons and ten reserve trays remain dynamic. |
| Short-end load rotates the diagonal corners and raises the long walls | 44 nonlinear joints, 124 tendons and 18 equalities. The base can move as a rigid panel. Discrete joints approximate local bends. |
| Grip, compression and controlled handoff | 78 explicit pairs, original masks, elliptic cones, native GJK/EPA and multipoint contacts. Collision detection runs every substep. |
| Feedback and integrity | Four wrist sensors refresh at policy reads. Separate per-substep records contain forces, contacts, equalities, penetration and external loads. The solver has no attachment, pose replay or recorded-contact injection. |

[Headless compilation](stone/gpu/geometry.py) reduces 1,251 geoms to 183. It verifies collision geometry, explicit pair remapping, inertia, joint, tendon and actuator arrays. Another 28 device arrays are compared elementwise to the CPU values after dtype conversion. Both paths retain a 0.5 ms step, implicitfast integration and up to 40 Newton iterations. An initial CPU settle of 0.48 s is used to construct the full-scene reset.

**Numerical limits**　In this model the native float32 MJWarp path clamps CPU tolerance 1e−10 to approximately 1e−6. The baseline and candidates share this setting. After a 159.08 s rollout and settling, the native float clock can read 160.207 s against 159.56 s counted from steps. The scene has no time-dependent callbacks. Control and audit use integer step counts times dt. The raw and counted clocks and their difference remain available in `gpu_time_s`, `sim_time_s` and `gpu_time_drift_s`.

## Optimization

The [hybrid-solver rigid scene optimizer](https://github.com/SamdianJ/hybrid-solver/tree/125d9f6ea7836dba9513bca2142c70842bf14488/skills/rigid-scene-optimize) ran live profiling and paired screening through a Stone adapter. The [C10 kernels and schedule](stone/gpu/engine.py) are local to this scene. Dispatch changes are scoped to graph capture for the matching model. Installed packages stay untouched. Internal interfaces require requalification after engine updates.

On the native `success` stream, CUDA events sampled the last physical substep of every one of 3,977 control cycles. Solver work took 53.0%, other forward dynamics 18.3%, collision 16.9%, constraint construction 4.3%, integration 3.8% and bridging 3.6%. The solver fraction rose to 69.6% during last-carton insertion and alignment. This instrumented serial profile serves to locate bottlenecks. Speedups below use separate uninstrumented trials.

1. The first [block factorization](stone/gpu/schur.py), `schur`, identifies coupled trees from the Hessian at each Newton iteration. Step 5 reduces the graph construction cost. Three independent elimination rounds condense ten-DOF blocks with at most three neighbors, add complete Schur complements and back-substitute. Small cores use register panels. Larger components use the general factorization. New cross-tree contact couplings remain in the solve.
2. [Contact Jacobians](stone/gpu/paths.py) cache the column indices remaining after common ancestors cancel. [Sparse assembly](stone/gpu/assembly.py) caches mass indices. Point positions, moment arms, friction states, velocities and actual inertia are refreshed at every substep.
3. [Convergence guards](stone/gpu/directions.py) skip a direction only on a zero step, a small positive improvement or a small gradient norm. Otherwise the factorization runs and evaluates the Newton decrement. The native termination kernel always runs. An inconsistent guard or a nonpositive pivot raises a fault. A skipped solve has a zero-initialized decrement. Independent checks below use the gradient and stopping inputs to avoid circular confirmation.
4. [CUDA streams](stone/gpu/streams.py) run smooth dynamics alongside collision. Shape groups use native narrow-phase kernels with private scratch. The damped inertia matrix is factored while constraints are solved and uses the current right-hand side. The control boundary still runs a full forward pass.
5. The [symbolic elimination plan](stone/gpu/symbolic.py) is built from the new sparse constraint Jacobian after every collision update. Newton iterations within a solve share only the row support. Numerical Hessians, cone curvature and pivots are evaluated at the current iterate. A separate host traversal reconstructs dependencies and fill from device rows and checks every elimination front.
6. Native box–mesh, mesh–mesh and remaining narrow-phase kernels run separately. Reducing block width from 64 to 2 distributes small numbers of divergent convex pairs across more blocks. Joint and equality constraints can start while collision is running. Contact constraints still wait for the current contacts.

## Why the first handoff matters

One `warp32` video-paced replay had only 0.060 mm position RMS against the CPU, but just five deliveries qualified. Continuous opposed grip evidence broke at task time 49.9285 s. The original audit requires each pad to exceed 0.2 N, opposing normal resultants, continuous transport, and a deck reaction above 30% of carton weight overlapping the grip for at least 8 ms. The rejected trial remains in the archive. The scorer received no grace period.

To localize numerical issues we retained CUDA contacts and pre-step generalized coordinates at 2 kHz in first-pick repeats. A separate collision instance recomputed the frozen poses. The samples below came from the repeats. They do not identify a unique cause for that earlier failed frame.

| Observation | Independent check | [Local solver treatment](stone/gpu/manifold.py) |
| --- | --- | --- |
| Loaded contact with a zero normal | There were 14 such rows in eight deck poses. MJWarp uses the first clipped witness pair to construct the common contact frame. Its coordinates can coincide in float32 while other points still penetrate. | Only if the first difference is zero, permute the most separated intact witness pair and its depth into the first slot. Preserve the point, depth and material multisets. |
| One missing pad for a substep | Five poses had 62–91 µm pad penetration into the carton hull. Native GJK found a non-separating tetrahedron. EPA initialization returned zero depth. | Limit the retry to this degeneracy in zero-margin box–convex-mesh pairs. Use the shortest local box axis as an independent search seed with the same GJK/EPA routines. Admit new contacts only on another non-separating result, a valid face and penetration above the existing device CCD tolerance of 1 µm. |

An early retry detected about 19 nm of penetration between nearly tangent reserve tray faces. Independent geometry showed a positive gap. The 1 µm guard applies only to potential additions from retry. All shallower native contacts remain. The treatment has no object names, time schedule, desired carton count or historical force cache.

[Pose fixtures](stone/reports/gusset41/ccd/cases.json) and the [independent test](stone/gpu/verify_frames.py) compare native and corrected GPU contacts, CPU double-precision distance and separating axes computed directly from hull vertices. Among 1,949 native rows across 13 poses, only 14 singular frames changed. Five additional pad–carton pairs were recovered. Signed target gaps of ±1, ±4, ±16, ±64 and ±128 µm gave no target contacts in all 65 separated poses and target contacts in all 65 intersecting poses. These selected local tests are numerical diagnostics. They do not estimate a population miss rate.

A further degeneracy affects isolated points. In [two frozen poses of adjacent carton hulls](stone/reports/gusset41/ccd/grazing/cases.json) the native GPU returned 5–8 nm penetration and a zero normal. Both CPU and geometric tests gave 9–21 nm positive gaps. Both are within the 1 µm CCD tolerance. In addition to the two changes above, the earlier `resolved` preset completes exactly zero contact frames from [double-precision separating axes](stone/gpu/axes.py) at the current device poses. It preserves the native signed distance, depth, location and count. Unsupported or inconsistent frames raise a fault. All 20 additional signed translations passed. Completing the frame leaves uncertainty as to the actual contact state at nanometer scales.

## Grazing between the tray floor and gripper linkage

In the earlier 64-world full runs, four worlds reported a contact-frame fault (bit 22) and reset early at control steps 347–350. A different world had no device fault but only five eligible cartons. Its first carton was never counted even though the maximum position error against CPU was only 1.169 mm. Those runs did not retain full incident contacts. A common cause for all five failures cannot be established.

A [targeted replay](stone/gpu/transfer.py) from the folded start captured two such faults. Both involved the floor and the right spring link of the left gripper. A native float32 contact carried a small load with an all-zero frame. The earlier separating-axis implementation lacked the link's large convex hull. Recomputing [both captured poses](stone/reports/gusset41/ccd/hulls/cases.json) reproduced the previous fault each time. The corrected preset changed one row in each case. Negative distances indicate penetration and positive distances indicate separation.

| Time s | Load N | Native GPU nm | CPU 4.1 nm | Independent geometry nm | Native rows | Corrected rows |
| --- | --- | --- | --- | --- | --- | --- |
| 13.8910 | 0.001874 | -4.087 | 6.476 | 6.476 | 146 | 1 |
| 13.9125 | 0.002301 | -5.019 | 13.929 | 13.929 | 144 | 1 |

The intermediate `hulls` preset reads the support vertices, triangles and edges for 20 larger meshes from the compiled 4.1 `mesh_graph`. For a zero normal between a box and a large hull, it completes the frame only if the current separating-axis distance agrees with the original depth to within 1 µm. It preserves location, depth, multiplicity and materials. Unsupported singular pairs (including cylinders and large hull against large hull) or inconsistent distances still raise a fault. All 17 frozen poses and 170 signed translations passed across the three sets. The independent geometric check builds convex hulls directly from vertices with SciPy.

| Group | Preset | Start | Window s | Trials | Early ends | Captured faults | Large-hull completions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| transfer1 | batch64 | transfer | 8.24–14.80 | 384 | 0 | 0 | 0 |
| transfer2 | hulls64 | transfer | 8.24–14.80 | 384 | 0 | 0 | 2 |
| transfer3 | resolved | folded | 0.00–14.56 | 256 | 1 | 1 | 0 |
| transfer4 | hulls | folded | 0.00–14.56 | 256 | 0 | 0 | 2 |
| transfer5 | batch64 | folded | 0.00–14.56 | 256 | 1 | 1 | 0 |
| transfer6 | hulls64 | folded | 0.00–14.56 | 256 | 0 | 0 | 2 |

All 896 transfer windows with extended hull coverage ran without early termination. Six frames required the extension. A separate `hulls64` test ran the same 267 steps from `pick1`. Of 384 first-carton windows, 384 reached transport, 384 reached handoff and 384 counted as packed. There were 0 boundary-observed grip interruptions and 72 normal completions. Stage starts cannot account for error accumulation before reset. Full-episode checks appear separately.
The same first-carton test on `sat_bidir_grouped` delivered 384/384 eligible cartons.

## Checking normal direction during interrupted transport

A unit-length normal can point the wrong way. In the six full `batch2` runs, the recorder flagged the first pre-handoff loss per world and carton visible across consecutive control boundaries. For that 40 ms interval it saved the pre-integration coordinates, body origins and loads at the substep where grip failed. There were 97 suspect poses. One world may lose more than one grip, and a later valid grasp can recover. The number of cases does not count failed worlds.

The [independent replay](stone/gpu/grip_checks.py) first recovers normal loads and opposition from contact rows. A missing row counts as a miss only when the CPU 4.1 distance and a separate convex separating-axis test both show penetration above 1 µm and the depths agree within 2 µm. Compare the pad-to-panel normal to the independent separating direction to detect reversal. The following checks isolate collision on the same recorded poses. An accepted replay needs a normal dot product above 0.99, with depth, midplane and surface errors each below 2 µm.

| Preset | Incident | Poses | hulls64 aligned | Now aligned | Native peak midplane µm | New peak midplane µm | New peak surface µm | Signed offsets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cohort64 | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| cohort64 | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| cohort64 | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| checked | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| checked | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| checked | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| grouped | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| grouped | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| grouped | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| sat | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| sat | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| sat | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| sat_grouped | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| sat_grouped | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| sat_grouped | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| sat_axis | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| sat_axis | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| sat_axis | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| sat_axis_grouped | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| sat_axis_grouped | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| sat_axis_grouped | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| sat_bidir | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| sat_bidir | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| sat_bidir | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |
| sat_bidir_grouped | Missing | 14 | 12 | 14 | — | 0.01994 | 0.04910 | 140/140 |
| sat_bidir_grouped | Zero | 14 | 14 | 14 | 0.03607 | 0.03607 | 0.05436 | 140/140 |
| sat_bidir_grouped | Reversed | 69 | 0 | 69 | 87.34359 | 0.03691 | 0.09681 | 690/690 |

The original reversed contacts missed the supporting midplane by as much as 87.34 µm. A sign flip alone would still apply force in the wrong place. `convex`, `cohort64` and their depth-checked successors use the same [geometric check](stone/gpu/manifold.py). Eligible box–small-mesh pairs have zero margin and a nonseparating tetrahedron. A [direction bound](stone/gpu/cone.py) excludes clear cases. For the remaining suspicious contacts, double-precision separating axes must confirm penetration above 1 µm and a normal dot product below −0.99 for reversal. For a reversal or an eligible EPA miss, restart GJK/EPA along both signs of each box axis, at most six times. On this branch a new manifold requires a normal dot product above 0.99 and penetration above 1 µm agreeing with the independent depth within 1 µm. Unresolved reversals raise a fault. This reversal search covers meshes with 4–24 vertices and 4–32 polygon faces. Other shapes and near-touching gaps remain uncertain. Midplane and surface tests are independent offline checks.

### Two edge cases during stochastic exploration

An earlier implementation assumed the rejected depth would already be accurate and skipped very shallow negative distances. Exploration violated the assumptions in two cases. The contact fault flag rejected the transitions. After [saving both incidents](stone/reports/gusset41/ccd/exploration/cases.json), the revised checks test suspicious negative gaps without requiring an accurate rejected depth. The table replays those exact poses. Negative gaps denote penetration. For a manifold, the new gap is the deepest point.

| Preset | Seed | World | Step / substep | Geometry | Old µm | CPU µm | SAT µm | New µm | Surface error µm | Offsets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cohort64 | 204 | 19 | 25 / 10 | right_minus_pad × box7_minus | -5.7575 | -6.9019 | -6.9020 | -6.8983 | 0.0856 | 10/10 |
| cohort64 | 205 | 10 | 194 / 40 | box0 × box5_base_plus | -0.7874 | -1.4786 | -1.4786 | -1.5020 | 0.0351 | 10/10 |
| grouped | 204 | 19 | 25 / 10 | right_minus_pad × box7_minus | -5.7575 | -6.9019 | -6.9020 | -6.8983 | 0.0856 | 10/10 |
| grouped | 205 | 10 | 194 / 40 | box0 × box5_base_plus | -0.7874 | -1.4786 | -1.4786 | -1.5020 | 0.0351 | 10/10 |
| sat_grouped | 204 | 19 | 25 / 10 | right_minus_pad × box7_minus | -5.7575 | -6.9019 | -6.9020 | -6.8983 | 0.0856 | 10/10 |
| sat_grouped | 205 | 10 | 194 / 40 | box0 × box5_base_plus | -0.7874 | -1.4786 | -1.4786 | -1.5020 | 0.0351 | 10/10 |
| sat_axis_grouped | 204 | 19 | 25 / 10 | right_minus_pad × box7_minus | -5.7575 | -6.9019 | -6.9020 | -6.8983 | 0.0856 | 10/10 |
| sat_axis_grouped | 205 | 10 | 194 / 40 | box0 × box5_base_plus | -0.7874 | -1.4786 | -1.4786 | -1.5020 | 0.0351 | 10/10 |
| sat_bidir_grouped | 204 | 19 | 25 / 10 | right_minus_pad × box7_minus | -5.7575 | -6.9019 | -6.9020 | -6.8983 | 0.0856 | 10/10 |
| sat_bidir_grouped | 205 | 10 | 194 / 40 | box0 × box5_base_plus | -0.7874 | -1.4786 | -1.4786 | -1.5020 | 0.0351 | 10/10 |

## False penetration between two cartons

Three insertion attempts stopped on the 31st action in the window, at substep 58 or 59 of action 3605. Actions and substeps use zero-based indices. The mesh contact between `box5_base_plus` and `box7_base_minus` reported about 6.89 mm of penetration, exceeding the unchanged 1.6 mm integrity limit. Scoring correctly rejected the reading. The defect was in contact generation.

Each [frozen input](stone/reports/gusset41/ccd/depth/cases.json) maps back to the [record before reset](stone/reports/gusset41/gpu/probes.npz). In a separate scene, collision alone reproduced the native EPA depth from the pre-integration pose. Double-precision CPU MuJoCo distance and an [independent separating-axis test](stone/gpu/verify_frames.py) found only micrometers of overlap. Negative values indicate penetration. For manifolds the table uses the deepest point.

| Group / repeat | World | Tick | Native mm | CPU µm | SAT µm | checked µm | checked64 µm | grouped µm | precise µm | precise64 µm | precise_grouped µm | sat µm | sat64 µm | sat_grouped µm | sat_axis µm | sat_axis64 µm | sat_axis_grouped µm | sat_bidir µm | sat_bidir64 µm | sat_bidir_grouped µm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| insert1/4 | 86 | 59 | -6.888967 | -4.3385 | -4.3385 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 | -4.3641 |
| insert3/2 | 102 | 58 | -6.886022 | -3.7039 | -3.7039 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 | -3.7168 |
| insert3/4 | 45 | 58 | -6.887437 | -4.7333 | -4.7333 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 | -4.7367 |

The [mesh-depth check](stone/gpu/mesh_depth.py) applies to single-witness EPA results on two zero-margin convex meshes with 4–24 vertices and 4–32 polygon faces each. The trigger is 128 times the 1 µm CCD tolerance. The original screen uses the local axis of each mesh closest to the witness vector to bound penetration from above. A discrepancy over 4 µm triggers a full double-precision search over the face normals and edge cross products. The sat preset runs the complete search on all eligible deep contacts. It preserves the original result for depth differences within 4 µm. For confirmed overlaps with excessive native depths, retry GJK/EPA from both signs of the separating direction and three local axes, at most eight times. Depth and witness displacement must separately match the projection within 1 µm. The normal dot product must exceed 0.99. MJWarp clips the manifold and computes the reaction. Unresolved contradictions set bit 13, blocking the learning update.

The [fixed-pose replay](stone/gpu/verify_depth.py) passes only geometry and poses into collision. For each original, translate one carton along the separating direction to 14 signed gaps from −4096 to +128 µm. All variants in the `precise` and `sat` families test 24 additional offsets from 0.25 to 0.9375 µm at 0.0625 µm intervals in both directions. Check contact presence, deepest point, frame orthogonality and witnesses on both surfaces. At real overlaps of at least 256 µm all contact rows must also remain identical to native. Six poses exceed the task's penetration limit. Error columns give maxima over all contacting poses.

| Preset | Poses | Separated | Over-limit contacts unchanged | Depth error µm | Surface error µm | Min normal dot |
| --- | --- | --- | --- | --- | --- | --- |
| checked | 45 | 15 | 6 / 6 | 0.02746 | 0.03336 | 0.9999978 |
| checked64 | 45 | 15 | 6 / 6 | 0.02746 | 0.03336 | 0.9999978 |
| grouped | 45 | 15 | 6 / 6 | 0.02746 | 0.03336 | 0.9999978 |
| precise | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| precise64 | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| precise_grouped | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat64 | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_grouped | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_axis | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_axis64 | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_axis_grouped | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_bidir | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_bidir64 | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |
| sat_bidir_grouped | 117 | 51 | 6 / 6 | 0.02746 | 0.03336 | 0.9999879 |

These checks cover sampled poses shared across presets. The screen can miss errors below its trigger, contradictions on other axes in the old screen and meshes outside its size bounds. A frozen replay cannot predict a whole trajectory. Separate results below cover parallel windows and full episodes from the folded stack.

### Overlaps below 1 µm

The [geometry stress test](stone/gpu/verify_sweep.py) perturbs translation and rotation around three recorded poses. Every native depth is logged. Every candidate deeper than 128 µm is checked, including those left unchanged. For contradictions the check uses the actual device transforms and an independent double precision projection of the vertices on separating axes including all vertex-chord cross products. CPU and CUDA on the same inputs are reported separately and share the same physical samples.

`checked` requires both solves to show more than 1 µm of overlap. The additional `precise` preset allows smaller overlaps only with two strictly negative gaps. Both the depth error and the displacement-vector error must stay below the smaller of 10% of the overlap and 1 µm, with direction dot product above 0.99. This branch cannot add a contact where the native solve had none. Error columns are maxima. These pre-clipping geometry probes cannot predict training success.

**Two-axis screening misses.** On cuda:0 the original screen identified 12,845 inconsistent depths and missed 13 more. EPA reported 6883.323–6886.073 µm of overlap. Independent projection measured 1.009–1.468 µm. The `sat` preset checks every eligible deep witness against the face normals of both meshes and all edge cross products. Of those 13 samples, 0 remained rejected after retry.

The bundle retains the old trace and checks every native depth and every row selected by the old screen. Both columns below use exhaustive axes. The strict control retains the 1 µm threshold from `checked`. The `sat` variant uses both negative gaps and the relative error check from `precise`. Queries are counted once per device.

| Device | Seed | Queries | Deep | Contradictions | Overlap ≤1 µm | Unchanged | Unchanged error µm |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cpu | 686 | 196608 | 10222 | 10205 | 42 | 17 | 0.0105 |
| cuda:0 | 686 | 196608 | 12875 | 12858 | 50 | 17 | 0.0080 |

| Device | Method | Confirmed | Overlap ≤1 µm | Rejected | Depth error µm | Vector error µm | Min. dot |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cpu | SAT strict | 10163 | 0 | 42 | 0.0743 | 0.0770 | 0.999827 |
| cpu | sat | 10205 | 42 | 0 | 0.0743 | 0.0770 | 0.999747 |
| cuda:0 | SAT strict | 12808 | 0 | 50 | 0.0213 | 0.0228 | 0.999913 |
| cuda:0 | sat | 12858 | 50 | 0 | 0.0213 | 0.0228 | 0.999707 |

## Full-episode timing

All trials use the folded stack and the same 3,977 video-paced commands. Each simulates 159.08 seconds with 318,160 half-millisecond substeps, 3,977 observation forwards, all substep contact checks, host scoring and recording. Compilation and warm-up are excluded. The paired search retains native contacts throughout. RTF is simulated time divided by wall time. Transitions/s equals RTF × 25. Speedup compares medians against the same group's exclusive GPU baseline. For repeated trials the table includes median RTF, lowest episode RTF and worst control-period P95.

| Group | Preset | Task | Baseline RTF | RTF | Min RTF | Speedup | P95 ms | Gate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| search2 | schur | 1/1 | 0.4543 | 0.5172 | 0.5172 | 1.138× | 148.94 | Fail |
| search2 | loop | 1/1 | 0.4543 | 0.5422 | 0.5422 | 1.194× | 143.09 | Fail |
| search3 | parallel | 0/1 | 0.4527 | 0.5914 | 0.5914 | 1.306× | 130.21 | Fail |
| search3 | combined | 1/1 | 0.4527 | 0.5934 | 0.5934 | 1.311× | 130.88 | Fail |
| search4 | ls256 | 1/1 | 0.4526 | 0.6329 | 0.6329 | 1.398× | 118.93 | Fail |
| search4 | early | 1/1 | 0.4526 | 0.6295 | 0.6295 | 1.391× | 115.92 | Fail |
| search5 | fused | 1/1 | 0.4550 | 0.7059 | 0.7059 | 1.551× | 100.75 | Fail |
| search6 | triple | 1/1 | 0.4529 | 0.7409 | 0.7409 | 1.636× | 93.54 | Fail |
| search6 | warp32 | 1/1 | 0.4529 | 0.7443 | 0.7443 | 1.643× | 93.55 | Fail |
| search7 | ccd2 | 1/1 | 0.4523 | 0.7899 | 0.7899 | 1.747× | 90.93 | Fail |
| search7 | symbolic | 1/1 | 0.4523 | 0.8065 | 0.8065 | 1.783× | 87.56 | Pass |
| search8 | symbolic | 2/2 | 0.4545 | 0.8148 | 0.8146 | 1.793× | 86.28 | Pass |

On the NVIDIA GeForce RTX 5070 Ti Laptop GPU, the first `symbolic` pair in `search8` took 195.28 s compared with 350.69 s on the native baseline. P95 improved from 168.80 to 85.33 ms. This run produced 20.37 transitions/s. The slowest consecutive simulated second ran at RTF 0.290. Only 11.8% of periods completed in 40 ms. Position RMS against the paired GPU baseline was 0.0660 mm overall and 0.0118 mm in transport. The mean speed criterion does not guarantee per-period deadlines. A separate CPU Gym run took 249.70 s at RTF 0.6371. Its recording overhead differs, so the paired speedup excludes it.

The initial baseline `search1` failed the task with another GPU compute client present. The optimizer stopped that group. The raw summary retains rejections. Native CCD remains sensitive to float32 ordering and geometric degeneracy even when the task passes. The corrected path is evaluated separately.

Across the 3 accepted native-contact repetitions the largest per-object position difference against each respective GPU baseline was 4.371 mm. The largest absolute change in peak single-point force was 4.071 N. These estimates do not generalize to new hardware or randomized materials.

**Gym episodes with default `sat_bidir`**　The following excludes compilation, warm-up and extra probes. It retains actual rewards, termination and 2 kHz contact scoring on the same video-paced action stream.

| Run | Task passed | Exclusive | Wall s | RTF | Transitions/s | P95 ms | Slowest 1 s RTF | CPU RMS mm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| speed9_paced | yes | yes | 173.62 | 0.9163 | 22.91 | 132.47 | 0.189 | 0.0493 |
| speed10_paced | yes | yes | 174.47 | 0.9118 | 22.80 | 132.48 | 0.184 | 0.3400 |

## Physics checks

Group `validated6` uses `sat_bidir` from the folded stack. Checks cover action bytes, initial state, integrity, reward, termination and failure events. The original audit and window scorer read the same substep samples. An additional impulse check uses momentum changes of all 21 free trees. These instrumented runs are excluded from speed claims.

| Trace | Steps | As expected | Packed or event | RMS mm | Max mm | Wall RMS ° | Momentum RMS N | Overflows | Zero normals |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| paced | 3977 | yes | 6 / 6 cartons | 0.0728 | 1.288 | 0.0508 | 0.000184 | 0 | 0 |
| success | 3977 | yes | 6 / 6 cartons | 0.1048 | 0.837 | 0.0432 | 0.000208 | 0 | 0 |
| tip | 1311 | yes | 50.32 s | 0.0367 | 0.751 | 0.0116 | 0.000153 | 0 | 0 |
| bridge | 2532 | yes | 98.92 s | 0.0967 | 2.390 | 0.0103 | 0.000140 | 0 | 0 |
| drop | 3505 | yes | 139.84 s | 0.2074 | 18.361 | 0.0447 | 0.000135 | 0 | 0 |

- Both positives passed 0.8 s of continuous stability after release. The video-paced first handoff qualified at 50.6025 s. Wrist-force RMS against CPU 4.1 was 0.091 N. Peak absolute component error was 2.859 N. Packed counts differed on 26 control frames and handoff histories on 1.
- Passing a negative trace means that the expected mechanism was observed. Carton 0 tipped over the rim onto the left hand, carton 6 bridged the table and rim, and carton 7 lost contact and crossed the table edge at 140.20 s. Averages hide local differences in the drop. At 140.20 s box7 differed by 18.361 mm from CPU.
- 15,302 control periods covered 1,224,160 integration steps. The largest momentum residual component was 0.01793 N. Peak friction cone excess was 3.04e-06 N. **Single-point grazing** required 1 double-precision normal completions across dynamics and observation forwards. Retry searches added 27 manifolds and replaced 0 reversed manifolds.
- Two worlds were checked at six control boundaries in each of five stages. 9,165 native contacts matched fieldwise including geometry, frames and materials. These particular boundaries contained 0 corrected frames and 0 extra manifolds. Peak Jᵀf difference was 5.01e-06. Maximum relative residual for damped inertia solves was 3.47e-07. 9 block solvers were each tested on nine active positive definite systems against a dense double-precision reference, with peak relative residual 1.45e-06. A tenth, already converged world retained a zero search direction.

Two resets of the same insertion snapshot and 12 actions produced identical values on the native deterministic diagnostic preset `stable` in this short window. Parallel float32 reductions on `sat_bidir` may diverge. Maximum absolute differences between repeats were 1.07e-05 in generalized coordinates, 0.00664 in generalized velocity and 5.72e-07 in reward. The generalized arrays mix units. Do not read all coordinate differences as meters or expect a seed to reproduce every bit.

### Newton equations at actual contact states

Eight worlds start at draw, unfolding, grasping the second carton, insertion, straightening and the approach to each of the three failures. Each takes the next recorded command. [Instrumentation](stone/gpu/verify_systems.py) follows every post-line-search decision in all 80 integrations and the observation forward. These runs are excluded from timing.

1. **When a factorization can be skipped.** The [offline audit](stone/gpu/systems.py) applies the recorded scale and 10⁻⁶ tolerance to the step, positive improvement and gradient. If none suffices, the solver must factor before using the Newton decrement to stop. An extra diagnostic kernel recomputes the gradient from inertial, smooth and constraint forces at every iteration. It accumulates the squared norm and negative dot product with each direction in double precision and counts actual factorization dispatches. The first three stop reasons are assigned in precedence order and sum to the number of skipped factorizations.

| Preset | Iterations | Skipped | Zero step | Small gain | Small gradient | Decrement after solve | Max iterations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| convex | 2160 | 285 | 0 | 0 | 285 | 363 | 18 |
| symbolic | 2143 | 289 | 0 | 0 | 289 | 359 | 18 |
| cohort64 | 2155 | 289 | 0 | 0 | 289 | 359 | 18 |
| checked | 2151 | 288 | 0 | 0 | 288 | 360 | 18 |
| grouped | 2160 | 290 | 0 | 0 | 290 | 358 | 18 |
| sat | 2161 | 286 | 0 | 0 | 286 | 362 | 20 |
| sat_grouped | 2149 | 287 | 0 | 0 | 287 | 361 | 18 |
| sat_axis | 2143 | 287 | 0 | 0 | 287 | 361 | 18 |
| sat_axis_grouped | 2150 | 286 | 0 | 0 | 286 | 362 | 18 |
| sat_bidir | 2316 | 301 | 0 | 0 | 301 | 347 | 18 |
| sat_bidir_grouped | 2163 | 284 | 0 | 0 | 284 | 364 | 18 |

2. **Missing constraints.** Sample the initial direction and up to two actual updates at the 80th substep and the observation boundary. Expand every sparse Jacobian row and independently assemble M a, J a − aᵣ, row reactions, generalized forces Jᵀf and H = M + Jᵀ C J. The curvature C is the second derivative of the potential in constraint coordinates. The sliding region is differentiated from the anisotropic elliptic potential. [CPU reconstruction](stone/gpu/rebuild.py) uses double precision and does not read the optimized elimination plan. Divide each peak absolute difference by the maximum absolute term sum of that expression, using the peak magnitude for row forces. A numerical screen of 256 float32 epsilons, approximately 3.05×10⁻⁵, applies to these checks.

| Preset | Directions | Rows | Sliding blocks | Inertia | Row acceleration | Row reaction | Jᵀf | H |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| convex | 30 | 15177 | 211 | 1.78e-07 | 9.33e-08 | 1.28e-07 | 5.85e-08 | 9.92e-08 |
| symbolic | 28 | 14173 | 207 | 3.21e-07 | 8.61e-08 | 1.06e-07 | 5.94e-08 | 9.73e-08 |
| cohort64 | 28 | 14173 | 206 | 1.67e-07 | 9.31e-08 | 1.39e-07 | 8.96e-08 | 7.47e-08 |
| checked | 28 | 14170 | 206 | 1.99e-07 | 5.59e-08 | 9.72e-08 | 1.17e-07 | 6.83e-08 |
| grouped | 28 | 14182 | 202 | 1.67e-07 | 4.21e-08 | 6.31e-08 | 8.27e-08 | 8.05e-08 |
| sat | 30 | 15171 | 213 | 1.71e-07 | 8.2e-08 | 1.27e-07 | 1.08e-07 | 8.2e-08 |
| sat_grouped | 28 | 14179 | 207 | 1.91e-07 | 9.29e-08 | 6.8e-08 | 1.04e-07 | 9.58e-08 |
| sat_axis | 28 | 14176 | 205 | 1.54e-07 | 6.25e-08 | 1.09e-07 | 8.62e-08 | 6.72e-08 |
| sat_axis_grouped | 30 | 15171 | 212 | 2.01e-07 | 6.24e-08 | 1.03e-07 | 8.39e-08 | 1.12e-07 |
| sat_bidir | 32 | 16148 | 263 | 1.87e-07 | 1.25e-07 | 1.18e-07 | 6.75e-08 | 9.31e-08 |
| sat_bidir_grouped | 30 | 15180 | 214 | 1.52e-07 | 7.48e-08 | 1.09e-07 | 9.09e-08 | 8.63e-08 |

3. **Direction accuracy.** Recover the 268 × 268 symmetric H from the assembled upper triangle, check positive definiteness by float64 Cholesky and compare the GPU block direction p with an independent dense solve p★. For g = M a − fₛ − Jᵀf and r = H p + g, the ordinary residual is ‖r‖₂ / ‖g‖₂, the relative direction error is ‖p − p★‖₂ / ‖p★‖₂ and the backward error is ‖r‖∞ / (‖H‖∞ ‖p‖∞ + ‖g‖∞). Require a backward error below 10⁻⁵. Figures are sample maxima. Fixed starts cannot cover every contact topology a policy may reach.

| Preset | Peak relative residual | Peak backward error | Peak relative direction error |
| --- | --- | --- | --- |
| convex | 6.75e-06 | 1.35e-09 | 0.000222 |
| symbolic | 3.73e-06 | 5.5e-11 | 0.000296 |
| cohort64 | 6.43e-06 | 2.22e-11 | 0.000232 |
| checked | 4.09e-06 | 3.15e-11 | 0.000236 |
| grouped | 9.83e-06 | 1.51e-10 | 0.00023 |
| sat | 4.41e-06 | 1.88e-09 | 0.000177 |
| sat_grouped | 5.84e-06 | 7.08e-11 | 0.000194 |
| sat_axis | 1.48e-05 | 5.07e-11 | 0.000353 |
| sat_axis_grouped | 9.99e-06 | 9.64e-10 | 0.000429 |
| sat_bidir | 1.57e-05 | 2.54e-10 | 0.000199 |
| sat_bidir_grouped | 3.81e-06 | 9.32e-10 | 0.000187 |

### Does the tray open by the same mechanism?

Each run uses the same `paced` commands. Load, angle and seam witnesses come from every integration substep. The three GPU columns are separate runs. `validated6` includes momentum checks. `speed9` and `speed10` retain host scoring.

| Response | CPU 4.1 | validated6 | speed9 | speed10 |
| --- | --- | --- | --- | --- |
| Loaded travel / mm | 96.911 | 95.473 | 95.761 | 96.260 |
| Extraction work / J | 0.06004 | 0.06002 | 0.06010 | 0.06005 |
| Opposed short-end load / s | 2.510 | 2.508 | 2.513 | 2.510 |
| Short-end normal impulse, L / R / N·s | 55.340 / 55.278 | 55.271 / 55.273 | 55.332 / 55.291 | 55.312 / 55.245 |
| Peak long-wall lead under load / ° | 26.372 | 26.372 | 26.371 | 26.372 |
| Longest hands-off empty opening / s | 10.560 | 10.560 | 10.560 | 10.560 |
| Peak seam distance / mm | 1.097 | 1.105 | 1.094 | 1.108 |
| Peak carton panel compression / mm | 15.128 | 15.139 | 15.132 | 15.111 |
| Peak contact penetration / mm | 0.848 | 0.831 | 0.844 | 0.916 |
| Peak pad–carton force / N | 33.337 | 33.363 | 33.341 | 33.296 |
| Peak pad–tray force / N | 29.771 | 29.896 | 29.773 | 29.903 |
| Peak single-point normal force / N | 61.789 | 61.951 | 62.331 | 67.528 |

Under opposed loads the corner linkage makes the long walls lead by about 26.4° at peak. The empty tray remains open after release. Carton-panel compression is an internal compliant-joint displacement. Contact penetration measures overlap of collision surfaces along their normal. Single-point peaks vary between runs. The table compares numerical responses of one effective model. It does not measure paperboard material parameters.

## Changing the action from the same state

Two GPU worlds start with the same 4.1 stage snapshot, including servo, integrator and handoff history. Only the following wrist commands in one world change. Loads and motion are simulated at each substep. Angles denote peak tilt of the relevant carton from vertical in each window.

| Trace | Edit | Edited / total steps | Original | Edited | Event removed |
| --- | --- | --- | --- | --- | --- |
| tip | Omit horizontal push | 15 / 67 | 80.82° | 42.83° | Yes |
| bridge | Lift vertically | 68 / 102 | 90.54° | 0.03° | Yes |
| drop | Omit pitch | 15 / 29 | Off table | Still in contact | Yes |
| success | Omit final straightening | 246 / 271 | 6 cartons | 4 cartons | Yes |

The originals reproduce a tip over the rim, bridging across two surfaces, loss followed by a fall past the table edge, or successful packing. Witnesses use contact identities, support, transport history and termination. Removing a mechanism can leave a large tilt without the required rim contact sequence. These local interventions do not establish that the edited actions would complete the full task.

### Repeated first handoff

Each trial takes 267 steps of `success` from the same `pick1` curriculum state. There are 4 worlds per trial and 5 resets per preset. Initial state and action bytes match. The counts cover active contact rows in dynamics substeps and exclude observation forwards.

| Preset | Valid windows | Delivered | Grip lost | Zero normals | Loaded zeros | Peak affected N |
| --- | --- | --- | --- | --- | --- | --- |
| symbolic | 20 / 20 | 19 | 1 | 61 | 61 | 12.76905 |
| conditioned | 20 / 20 | 19 | 1 | 1 | 1 | 0.00127 |
| resolved | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| batch64 | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| convex | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| cohort64 | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| checked | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| grouped | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| sat_bidir | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| sat_bidir_grouped | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| sat_axis | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |
| sat_axis_grouped | 20 / 20 | 20 | 0 | 0 | 0 | 0.00000 |

`symbolic` retains native collision. `conditioned` handles multi-point degeneracy alone. `resolved` also addresses EPA initialization failures and single-point zero normals. `hulls` adds box contacts with larger convex hulls. `convex` and `cohort64` also check orientation on small convex meshes. Zero normals can occur at other contacts such as the tray and table. Repetition at identical nominal conditions probes numerical sensitivity, without estimating a real-world success rate.

## CUDA reward and reset

The full `TensorEnv` rollout uses the same `paced` actions. Each step logs reward, end flags, packed count and integrity on the device, followed by one synchronization. A terminal transition includes the automatic reset. Reward and flags are copied back only after timing. Policy, compilation and construction are excluded. This logging differs from the paired native-contact benchmark.

| Run | Six-carton success | Exclusive | Wall s | RTF | Transitions/s | P95 ms | ≤40 ms share | Slowest 1 s RTF |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train8/1 | yes | yes | 162.53 | 0.9788 | 24.47 | 128.04 | 79.7% | 0.193 |
| train8/2 | yes | yes | 161.49 | 0.9851 | 24.63 | 128.28 | 80.0% | 0.192 |

**Clocks and scope**　Median core clocks sampled by NVML in the two CUDA-scored runs were 2752 / 2752 MHz. For the host-scored runs they were 2700 / 2692 MHz. Clocks were unlocked. Logging, synchronization and clock speeds differed, so the wall-time difference cannot be attributed solely to moving scoring onto CUDA.

### Matched CUDA-scored comparison

Two pairs run in opposite orders. Unlike the preceding trials, all four here also log poses and observations. Both sides record body origins and 54-dimensional proprioception from the last observation forward, before reset. Readback happens after timing. Both use the same `TensorEnv` reward and termination. This separate comparison includes contact corrections in the default preset and is excluded from native-contact selection.

| Order | Preset | Task | Exclusive | MHz | Wall s | RTF | P95 ms | Single-pair speedup | RMS mm | Max mm | Wrist RMS N |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | baseline | yes | yes | 2752.0 | 355.69 | 0.4472 | 176.4 | — | — | — | — |
| 2 | sat_bidir | yes | yes | 2752.0 | 162.00 | 0.9820 | 129.2 | 2.20× | 0.0991 | 1.192 | 0.104 |
| 3 | sat_bidir | yes | yes | 2752.0 | 162.55 | 0.9786 | 130.0 | 2.19× | 0.0373 | 0.415 | 0.070 |
| 4 | baseline | yes | yes | 2760.0 | 355.83 | 0.4471 | 180.4 | — | — | — | — |

Position and wrist-force differences use the paired GPU baseline over 3,977 post-action boundaries. Speedup is reported only when both runs passed task and exclusivity checks.

The next table compares every run to the same CPU 4.1 trajectory through the first episode end, excluding any new episode after reset. Compare the tray and ten carton origins, float32 wrist signals and motor targets, and the number of eligible cartons. Longest mismatch is the longest continuous difference in the count.

| Order | Preset | Cartons counted | Mismatches / periods | Longest mismatch s | Position RMS mm | Max mm | Wrist RMS N | Peak target error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | baseline | 6 | 33 / 3,977 | 0.20 | 0.0430 | 0.526 | 0.0734 | 1.47e-16 |
| 2 | sat_bidir | 6 | 24 / 3,977 | 0.08 | 0.1109 | 0.868 | 0.0931 | 1.47e-16 |
| 3 | sat_bidir | 6 | 30 / 3,977 | 0.20 | 0.0500 | 0.558 | 0.0707 | 1.47e-16 |
| 4 | baseline | 6 | 26 / 3,977 | 0.20 | 0.0536 | 0.587 | 0.0793 | 1.47e-16 |

All four runs delivered six cartons with equal motor targets at every boundary. Median wall time decreased from 355.76 s to 162.28 s, a **2.19×** speedup on the same interface. Median of the two cycle P95 times fell from 178.41 ms to 129.57 ms. The largest position difference against a paired baseline occurred for box5 at 142.36 s and was 1.192 mm. This comparison includes scheduling and contact corrections on the CUDA rollout path.

### Matched reward and termination

[Separate scoring audit](stone/gpu/verify_tensor.py) runs each demonstration again. Before any automatic reset, host and device read a single 80-substep record. Checks cover per-carton transport, support and packed status, opening history, durations, reward, terminal and timeout bits at every transition. Geometry reports the largest absolute difference across wall clearance, floor margin and local center coordinates. These instrumented replays are used only for correctness.

| Scenario | Steps | As expected | End flags match | Peak reward error | Peak geometry error m | Peak motor error |
| --- | --- | --- | --- | --- | --- | --- |
| paced | 3977 | yes | yes | 1.14e-07 | 2.22e-16 | 1.47e-16 |
| success | 3977 | yes | yes | 2.01e-07 | 2.22e-16 | 2.08e-16 |
| tip | 1311 | yes | yes | 1.9e-08 | 1.11e-16 | 1.47e-16 |
| bridge | 2532 | yes | yes | 1.14e-07 | 1.11e-16 | 1.47e-16 |
| drop | 3505 | yes | yes | 2.04e-07 | 1.11e-16 | 1.47e-16 |

### Actual 25 Hz control deadlines

The [clocked test](stone/gpu/cadence.py) releases each of the 3,977 actions on a fixed 40 ms schedule. A monotonic clock records completion after GPU synchronization, including reward and termination checks. Early finishes wait. Late steps start immediately without moving subsequent deadlines. The on-time fraction includes accumulated delay. Active duration excludes the scheduled wait. Streaks count missed control deadlines within each listed interval. These runs are separate from unpaced benchmarks. They exclude policy inference, rendering and real robot communication.

| Trial | Phase | Steps | On time | On time % | Active P95 ms | Longest streak | Max late ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| clock1/1 · checked | Overall | 3977 | 2278 | 57.28% | 70.31 | 780 | 12096.17 |
| clock1/1 · checked | draw | 220 | 113 | 51.36% | 102.84 | 107 | 2604.44 |
| clock1/1 · checked | transfer | 230 | 0 | 0.00% | 61.45 | 230 | 3057.46 |
| clock1/1 · checked | open | 540 | 405 | 75.00% | 36.07 | 129 | 1407.53 |
| clock1/1 · checked | pack | 2203 | 1756 | 79.71% | 48.73 | 85 | 604.12 |
| clock1/1 · checked | insert | 686 | 4 | 0.58% | 110.51 | 682 | 12096.17 |
| clock1/1 · checked | withdraw | 98 | 0 | 0.00% | 33.92 | 98 | 11790.62 |
| clock1/2 · checked | Overall | 3977 | 2295 | 57.71% | 69.89 | 780 | 11666.37 |
| clock1/2 · checked | draw | 220 | 113 | 51.36% | 101.58 | 107 | 2529.53 |
| clock1/2 · checked | transfer | 230 | 0 | 0.00% | 61.89 | 230 | 2962.93 |
| clock1/2 · checked | open | 540 | 420 | 77.78% | 34.60 | 113 | 1288.36 |
| clock1/2 · checked | pack | 2203 | 1758 | 79.80% | 48.53 | 81 | 596.33 |
| clock1/2 · checked | insert | 686 | 4 | 0.58% | 110.31 | 682 | 11666.37 |
| clock1/2 · checked | withdraw | 98 | 0 | 0.00% | 32.08 | 98 | 11331.77 |
| clock2/1 · sat_bidir | Overall | 3977 | 2240 | 56.32% | 129.42 | 780 | 37370.20 |
| clock2/1 · sat_bidir | draw | 220 | 113 | 51.36% | 104.91 | 107 | 2670.37 |
| clock2/1 · sat_bidir | transfer | 230 | 0 | 0.00% | 62.46 | 230 | 3144.91 |
| clock2/1 · sat_bidir | open | 540 | 398 | 73.70% | 33.88 | 139 | 1535.49 |
| clock2/1 · sat_bidir | pack | 2203 | 1725 | 78.30% | 48.72 | 113 | 1035.47 |
| clock2/1 · sat_bidir | insert | 686 | 4 | 0.58% | 187.37 | 682 | 37370.20 |
| clock2/1 · sat_bidir | withdraw | 98 | 0 | 0.00% | 32.08 | 98 | 37035.93 |
| clock2/2 · sat_bidir | Overall | 3977 | 2283 | 57.41% | 129.67 | 780 | 36963.02 |
| clock2/2 · sat_bidir | draw | 220 | 113 | 51.36% | 104.74 | 107 | 2603.76 |
| clock2/2 · sat_bidir | transfer | 230 | 0 | 0.00% | 61.40 | 230 | 3033.74 |
| clock2/2 · sat_bidir | open | 540 | 415 | 76.85% | 33.72 | 121 | 1350.11 |
| clock2/2 · sat_bidir | pack | 2203 | 1751 | 79.48% | 48.00 | 108 | 1009.20 |
| clock2/2 · sat_bidir | insert | 686 | 4 | 0.58% | 186.00 | 682 | 36963.02 |
| clock2/2 · sat_bidir | withdraw | 98 | 0 | 0.00% | 30.81 | 98 | 36639.89 |

clock1/1 passed (exclusivity unconfirmed). 3,145 steps ran in 40 ms or less and 2,278 finished on time. Scheduled waits totaled 26.263 s. The final step was 10813.62 ms late.

clock1/2 passed (exclusivity unconfirmed). 3,165 steps ran in 40 ms or less and 2,295 finished on time. Scheduled waits totaled 26.713 s. The final step was 10228.73 ms late.

clock2/1 passed (exclusive compute). 3,172 steps ran in 40 ms or less and 2,240 finished on time. Scheduled waits totaled 31.614 s. The final step was 36107.15 ms late.

clock2/2 passed (exclusive compute). 3,176 steps ran in 40 ms or less and 2,283 finished on time. Scheduled waits totaled 33.082 s. The final step was 35585.50 ms late.

### Constraint solver comparison with a fixed contact algorithm

`isolate3` uses the current training collision path. Each pair runs from the same initial state with the same `paced` commands and CUDA scoring. Both sides of `isolate1` use the earlier collision algorithm. Both sides of `isolate2` include the mesh-depth check. Each `_stock` control uses stock MJWarp constraint Jacobians, assembly and direction solves. The candidate uses precomputed indices, sparse assembly, block elimination and stopping checks. Both retain contact retries, stream layout, step size and all substep checks. Per-carton history and grip diagnostics add logging, so only this group is compared. Floating-point order may affect subsequent motion even with the same collision algorithm.

[Pair qualification](stone/gpu/qualify.py) requires both execution orders, four successful exclusive runs, contact telemetry and no zero normals. The ratio compares median transitions per second. Position and wrist errors are measured against the same 4.1 CPU run.

| Group | Order | Preset | Passed | Packed | Zero normals | Wall s | RTF | Steps/s | P95 ms | Slowest 1 s RTF | Position RMS mm | Peak mm | Wrist RMS N |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| isolate1 | 1 | convex_stock | 1 | 6 | 0 | 240.48 | 0.662 | 16.54 | 134.72 | 0.158 | 0.1101 | 0.909 | 0.0933 |
| isolate1 | 2 | convex | 1 | 6 | 0 | 140.11 | 1.135 | 28.38 | 72.77 | 0.338 | 0.1086 | 0.827 | 0.0823 |
| isolate1 | 3 | convex | 1 | 6 | 0 | 141.54 | 1.124 | 28.10 | 74.90 | 0.332 | 0.0497 | 0.776 | 0.0894 |
| isolate1 | 4 | convex_stock | 1 | 6 | 0 | 240.46 | 0.662 | 16.54 | 132.34 | 0.157 | 0.0577 | 0.638 | 0.0750 |
| isolate2 | 1 | checked_stock | 1 | 6 | 0 | 240.83 | 0.661 | 16.51 | 134.93 | 0.158 | 0.0439 | 0.478 | 0.0760 |
| isolate2 | 2 | checked | 1 | 6 | 0 | 140.27 | 1.134 | 28.35 | 72.42 | 0.302 | 0.0733 | 1.191 | 0.0903 |
| isolate2 | 3 | checked | 1 | 6 | 0 | 141.96 | 1.121 | 28.01 | 73.34 | 0.333 | 0.1175 | 1.015 | 0.1050 |
| isolate2 | 4 | checked_stock | 1 | 6 | 0 | 241.24 | 0.659 | 16.49 | 132.42 | 0.158 | 0.0623 | 0.433 | 0.0683 |
| isolate3 | 1 | sat_bidir_stock | 1 | 6 | 0 | 260.45 | 0.611 | 15.27 | 181.96 | 0.119 | 0.0666 | 1.407 | 0.1000 |
| isolate3 | 2 | sat_bidir | 1 | 6 | 0 | 161.36 | 0.986 | 24.65 | 128.75 | 0.188 | 0.0681 | 1.219 | 0.0979 |
| isolate3 | 3 | sat_bidir | 1 | 6 | 0 | 162.22 | 0.981 | 24.52 | 129.67 | 0.189 | 0.3329 | 4.244 | 0.2351 |
| isolate3 | 4 | sat_bidir_stock | 1 | 6 | 0 | 260.31 | 0.611 | 15.28 | 181.97 | 0.119 | 0.0454 | 0.565 | 0.0736 |

**isolate1**　All four runs passed. With contact handling fixed, the optimized solver path raised full-rollout throughput from 16.54 to 28.24 transitions/s, a **1.708×** gain.

**isolate2**　All four runs passed. With contact handling fixed, the optimized solver path raised full-rollout throughput from 16.50 to 28.18 transitions/s, a **1.708×** gain.

**isolate3**　All four runs passed. With contact handling fixed, the optimized solver path raised full-rollout throughput from 15.27 to 24.58 transitions/s, a **1.609×** gain.

### Different stages in a single batch

The [mixed-action check](stone/gpu/verify_batch.py) runs the initial folded stack and all 23 snapshots concurrently, for 24 worlds. The withdrawal and pre-drop worlds follow their original commands. Other worlds add independent uniform perturbations up to ±0.0125 in normalized increments, continuing with small actions after a demonstration cut. Across 2,520 transitions the largest host–device reward difference was 4.25e-07 and all end flags agreed. The 6 partial resets included 1 successful completion, 3 off-table events and 2 contact violations. Initial observations in reset worlds and continuing observations elsewhere were checked exactly. This evaluates the interface without measuring policy quality.

### From sampled actions to learning updates

The [training example](stone/gpu/learn.py) distributes the folded reset, unfolding, first pick and pre-drop stages across 32 worlds. Each seed runs 25 updates of 16 steps. The policy only sees 54 observations. A linear head adds Gaussian exploration with a standard deviation of 0.05 before tanh squashing. Generalized advantage estimation uses γ = 0.99 and λ = 0.95. Termination stops value bootstrapping and timeouts use pre-reset observations. Any device fault blocks that update. A [separate NumPy implementation](stone/gpu/verify_learning.py) recomputes observation continuity, actions, advantages and each weight update.

| Preset | Seed | Updates | Transitions | Terminal | Timeout | Mean step reward | Median actor update L2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cohort64 | 204 | 25 | 12,800 | 5 | 0 | -0.005682 | 9.76e-07 |
| cohort64 | 205 | 25 | 12,800 | 8 | 0 | -0.007419 | 1.02e-06 |
| grouped | 205 | 25 | 12,800 | 7 | 0 | -0.006528 | 1.24e-06 |
| precise_grouped | 204 | 25 | 12,800 | 6 | 0 | -0.006515 | 9.71e-07 |
| precise_grouped | 205 | 25 | 12,800 | 7 | 0 | -0.006528 | 1.18e-06 |
| sat_grouped | 205 | 25 | 12,800 | 7 | 0 | -0.006586 | 1.09e-06 |
| sat_axis_grouped | 204 | 25 | 12,800 | 6 | 0 | -0.007199 | 1.09e-06 |
| sat_axis_grouped | 205 | 25 | 12,800 | 7 | 0 | -0.006528 | 1.24e-06 |
| sat_bidir_grouped | 204 | 25 | 12,800 | 5 | 0 | -0.005623 | 1.05e-06 |
| sat_bidir_grouped | 205 | 25 | 12,800 | 6 | 0 | -0.005010 | 9.19e-07 |
| sat_bidir_grouped | 206 | 25 | 12,800 | 15 | 0 | -0.019953 | 1.16e-06 |

These 140,800 on-policy transitions and 275 updates check the interface and learning loop. They do not establish a trained full-packing policy. The throughput trials below exclude policy inference and updates.

### Rejected updates

The archive retains interrupted attempts. Bit 13 (0x2000) indicates unresolved mesh depth, bit 22 (0x400000) a contact frame error and bit 23 (0x800000) indicates a scoring error. A failed batch cannot update the policy. An error line alone cannot identify which pose or contact led to a fault. Repeating a seed can give different contact sequences under parallel float32 arithmetic, so a later pass cannot erase the rejection. Use `--capture-faults` to synchronize on every step and save failed substeps before automatic reset.

| Group | Preset | Seed | Blocked update | First step index | World | Flags | Rejected transitions | Captured |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learn1 | convex64 | 204 | 2 | — | — | — | — | 0 |
| learn5 | grouped | 204 | 19 | 292 | 6 | 0x802000 | 2 | 0 |
| learn7 | grouped | 204 | 7 | 103 | 6 | 0x802000 | 1 | 1 |
| learn10 | sat_grouped | 204 | 25 | 388 | 14 | 0x400000 | 1 | 1 |
| learn14 | sat_axis_grouped | 206 | 22 | 349 | 11 | 0x802000 | 2 | 2 |

Run the following diagnostics separately in fresh directories. If the learner exits with an error, retain that run directory.

```bash
python -m stone.gpu.learn --preset grouped --updates 25 --capture-faults --seed 204 --out "$out/grouped-204"
python -m stone.gpu.learn --preset precise_grouped --updates 25 --capture-faults --seed 204 --out "$out/precise_grouped-204"
python -m stone.gpu.learn --preset precise_grouped --updates 25 --capture-faults --seed 205 --out "$out/precise_grouped-205"
python -m stone.gpu.learn --preset sat_grouped --updates 25 --capture-faults --seed 204 --out "$out/sat_grouped-204"
python -m stone.gpu.learn --preset sat_axis_grouped --updates 25 --capture-faults --seed 206 --out "$out/sat_axis_grouped-206"
for group in learn7 learn10
do
  python -m stone.gpu.verify_faults --group "$group" --preset sat_bidir_grouped --out "$out/replay-$group.json"
done
for i in 0 1
do
  python -m stone.gpu.verify_faults --group learn14 --index "$i" --preset sat_bidir_grouped --out "$out/replay-learn14-$i.json"
done
```

[Replay](stone/gpu/verify_faults.py) inspects all 80 substeps and one observation pass saved before reset. Reproduce the rejection with its original preset, then recompute collisions for the whole scene at the same pre-integration coordinates. Translate one carton along the normal in both directions. Separated bodies must have no contact, and overlapping bodies must have witnesses on both surfaces. Ticks start at zero. Negative gaps indicate overlap. The dot products compare normals to an independent separating axis. A dash means no original comparison was recorded.

* **False depth alarm.** The original check in `learn7` rejected a single witness at action index 103, world 6, interrupting manifold clipping. With exhaustive axes, five of the original pose and 38 offsets required a retry. The audit checks the actual float transforms, both witnesses, depth and direction. The final contacts at every pose match native clipping field by field. This fixes a false rejection. There is no evidence of a changed impulse in this case.
* **Reversed normal.** In `learn10` the frame error identified a control step. An independent scan of 487 candidate pairs isolated one reversed contact at tick 70. Its depth was close to the reference despite the opposite normal. The old preset rejected this point before clipping. If the original search lacks a consistent witness and geometry confirms the reversal, `sat_bidir` also initializes GJK/EPA along both signs of the separating axis. The collision algorithm computes the points, normal and depth. The corrected direction and ten signed offsets test this local response.

Penetration, force and task criteria stay fixed. These checks cover only the saved events. They cannot reconstruct earlier log-only incidents or predict later policy updates after a rejection.

| Group | Tick | Geometries | Rejected µm | Native clipped µm | CPU µm | SAT µm | Preset | Retried clipped µm | Normal dot · rejected → retried | Offsets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| learn7 | 46 | box5_base_plus × box6_base_minus | -174.41729 | -0.31292 | -0.25321 | -0.25321 | sat | -0.31292 | — → 1.000000 | 38 |
| learn7 | 46 | box5_base_plus × box6_base_minus | -174.41729 | -0.31292 | -0.25321 | -0.25321 | sat_grouped | -0.31292 | — → 1.000000 | 38 |
| learn7 | 46 | box5_base_plus × box6_base_minus | -174.41729 | -0.31292 | -0.25321 | -0.25321 | sat_axis | -0.31292 | — → 1.000000 | 38 |
| learn7 | 46 | box5_base_plus × box6_base_minus | -174.41729 | -0.31292 | -0.25321 | -0.25321 | sat_axis_grouped | -0.31292 | — → 1.000000 | 38 |
| learn10 | 70 | box0 × box5_base_minus | -1.93678 | -3999.81113 | -1.96653 | -1.96653 | sat_axis | -1.97567 | -0.999987 → 1.000000 | 10 |
| learn10 | 70 | box0 × box5_base_minus | -1.93678 | -3999.81113 | -1.96653 | -1.96653 | sat_axis_grouped | -1.97567 | -0.999987 → 1.000000 | 10 |
| learn14 | 41 | box2_plus × box7_base_minus | -694.08148 | -768.11464 | -768.67118 | -768.67118 | sat_bidir_grouped | -768.11464 | — → 0.999336 | 10 |
| learn14 | 43 | box2_plus × box7_base_plus | -859.18262 | -1029.23624 | -1028.78815 | -1028.78815 | sat_bidir_grouped | -1029.23624 | — → 0.999631 | 10 |
| learn14 | 41 | box2_plus × box7_base_minus | -694.08148 | -768.11464 | -768.67118 | -768.67118 | sat_bidir | -768.11464 | — → 0.999336 | 10 |
| learn14 | 43 | box2_plus × box7_base_plus | -859.18262 | -1029.23624 | -1028.78815 | -1028.78815 | sat_bidir | -1029.23624 | — → 0.999631 | 10 |
| learn7 | 46 | box5_base_plus × box6_base_minus | -174.41729 | -0.31292 | -0.25321 | -0.25321 | sat_bidir | -0.31292 | — → 1.000000 | 38 |
| learn7 | 46 | box5_base_plus × box6_base_minus | -174.41729 | -0.31292 | -0.25321 | -0.25321 | sat_bidir_grouped | -0.31292 | — → 1.000000 | 38 |
| learn10 | 70 | box0 × box5_base_minus | -1.93678 | -3999.81113 | -1.96653 | -1.96653 | sat_bidir | -1.97567 | -0.999987 → 1.000000 | 10 |
| learn10 | 70 | box0 × box5_base_minus | -1.93678 | -3999.81113 | -1.96653 | -1.96653 | sat_bidir_grouped | -1.97567 | -0.999987 → 1.000000 | 10 |

#### Underestimated penetration and clipped manifold error

In `learn14` with `sat_axis_grouped` and seed 206, native EPA underestimated overlap between the side of one carton and the lower edge of another in worlds 11 and 31. The previous retry only handled overestimates. The batch was rejected before update 22. The `sat_bidir` path also retries underestimates. Both signs require agreement on penetration, direction and witness displacement between a full separating-axis test and a new GJK/EPA search. Unresolved contradictions still invalidate the transition. Eligibility for this check remains limited to deep contacts between small convex meshes. No contact thresholds or dynamical parameters change.

Each row uses one frozen pose. The first two errors compare the unclipped EPA witness to the independent geometry. Position and depth differences are maxima over all clipped points, paired between GPU and CPU by minimum total distance. The two final residuals use the midpoint and half of the signed normal displacement to reconstruct each surface point. All errors are in µm.

| Preset | World | Tick | Points | Raw underestimate | Retry error | Position Δ | Depth Δ | CPU surface | GPU surface | 2 µm check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sat_bidir_grouped | 11 | 41 | 4 | 74.59 | 0.0132 | 0.0358 | 0.0156 | 20.6699 | 20.6616 | Fail |
| sat_bidir_grouped | 31 | 43 | 2 | 169.61 | 0.0672 | 0.0328 | 0.0695 | 0.0004 | 0.0367 | Pass |
| sat_bidir | 11 | 41 | 4 | 74.59 | 0.0132 | 0.0358 | 0.0156 | 20.6699 | 20.6616 | Fail |
| sat_bidir | 31 | 43 | 2 | 169.61 | 0.0672 | 0.0328 | 0.0695 | 0.0004 | 0.0367 | Pass |

Both engines fail the 2 µm surface check for the four-point contact in world 11. This residual arises in the clipped manifold. Agreement between engines leaves the physical contact surface unvalidated. The archive retains the contact points, shared normal and errors. Policy updates test the training interface only. Simulated forces do not calibrate real hardware.

## Parallel training throughput

This table retains the earlier controls before large-hull support. Each segment runs 40 identical commands per world. For paired segments the second repeat reverses the preset order. Entries are median transitions/s from valid exclusive runs. Throughput sums all worlds. P95 refers to a whole control batch. Device physics covers device-side commands, integration and sensing without reward, task termination or the contact audit. Host scoring includes readback of the substep records. CUDA scoring runs the full task predicates on the device. Every batch synchronizes once at the end of each step. No path includes policy inference, backpropagation, first compilation or reset.

| Stage | Worlds | Native device /s | Native host /s | Native scored GPU /s | resolved physics /s | resolved host /s | resolved scored GPU /s | GPU scored speedup | resolved scored GPU P95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| draw | 1 | 5.4 | 5.1 | 5.4 | 11.4 | 9.5 | 11.3 | 2.10× | 142.4 |
| draw | 4 | 16.8 | 14.7 | 16.7 | 34.3 | 22.3 | 34.0 | 2.03× | 183.4 |
| draw | 16 | 55.6 | 30.2 | 55.7 | 87.7 | 49.8 | 87.6 | 1.57× | 238.4 |
| insert | 1 | 4.1 | 3.9 | 4.1 | 10.0 | 8.5 | 9.9 | 2.44× | 124.1 |
| insert | 4 | 12.9 | 11.6 | 13.0 | 29.7 | 20.8 | 29.9 | 2.31× | 176.4 |
| insert | 16 | 43.0 | 24.0 | 42.9 | 77.6 | 44.7 | 77.1 | 1.80× | 280.3 |
| pick2 | 1 | — | — | — | 23.3 | 17.5 | 22.6 | — | 76.4 |
| pick2 | 4 | — | — | — | 77.6 | 47.8 | 75.1 | — | 102.3 |
| pick2 | 16 | — | — | — | 206.1 | 102.6 | 201.7 | — | 155.9 |
| pick2 | 32 | — | — | — | 262.1 | 125.7 | 256.8 | — | 214.7 |
| pick2 | 64 | — | — | — | 295.2 | 134.7 | 293.3 | — | 365.2 |

`draw` samples tray extraction, `insert` samples sixth-carton insertion and `pick2` samples the second pick. Dashes indicate fewer than two qualifying runs. Worlds share nominal properties and demonstration commands. These short windows characterize batch execution costs. They cannot establish full-episode RTF or policy success.

In the second-pick window the highest measured CUDA-scored throughput for `resolved` was 293.3 transitions/s with 64 worlds. At 64 worlds NVML sampled up to 3.79 GiB of total board memory in use, including desktop graphics and runtime caches. Iteration counts and the slowest world affect throughput across stages.

### Checking broad-phase assignment across worlds

`convex64` changes only the convex narrow-phase block size from 2 to 64 threads relative to `convex`. Two more scheduling changes define `cohort64`. Their counterparts with mesh-depth checks are `checked`, `checked64` and `grouped`, respectively.

1. [Schedule the Schur solve](stone/gpu/schedule.py) with separate work queues for three elimination rounds and the remaining components. Blocks consume entries by stride. Initialize only the upper blocks read by the solve, including current fill and all connections within the remainder. A test poisons scratch space with NaNs to catch omissions.
2. [Group collision work](stone/gpu/cohorts.py) so neighboring threads test the same geometry pair over at most 32 worlds. Each retains its own poses, NXN filters and contacts. Worlds can have different numbers of active pairs and never collide with one another.

Toggle grouping alone at identical poses. Compare all candidates and contact fields with native NXN, allowing for permutation and retaining duplicate rows. With 33 worlds the last group contains one world. The mixed test includes the folded stack and all 23 stage starts. The archive retains the sorted rows and both sets of digests. An [offline check](stone/gpu/group_checks.py) rebuilds pose hashes from the original snapshots. These tests establish equivalence at frozen poses. Full trajectories measure accumulated floating-point differences separately.

| Preset | Start | Worlds | Candidates | Contacts | Both hashes match |
| --- | --- | --- | --- | --- | --- |
| cohort64 | pick2 | 33 | 5,940 | 4,851 | Yes |
| cohort64 | insert | 33 | 5,940 | 4,851 | Yes |
| cohort64 | mixed | 33 | 5,828 | 4,940 | Yes |
| cohort64 | pick2 | 64 | 11,520 | 9,408 | Yes |
| cohort64 | insert | 64 | 11,520 | 9,408 | Yes |
| cohort64 | mixed | 64 | 11,329 | 9,562 | Yes |
| grouped | pick2 | 33 | 5,940 | 4,851 | Yes |
| grouped | insert | 33 | 5,940 | 4,851 | Yes |
| grouped | mixed | 33 | 5,828 | 4,940 | Yes |
| grouped | pick2 | 64 | 11,520 | 9,408 | Yes |
| grouped | insert | 64 | 11,520 | 9,408 | Yes |
| grouped | mixed | 64 | 11,329 | 9,562 | Yes |
| sat_grouped | pick2 | 33 | 5,940 | 4,851 | Yes |
| sat_grouped | insert | 33 | 5,940 | 4,851 | Yes |
| sat_grouped | mixed | 33 | 5,828 | 4,940 | Yes |
| sat_grouped | pick2 | 64 | 11,520 | 9,408 | Yes |
| sat_grouped | insert | 64 | 11,520 | 9,408 | Yes |
| sat_grouped | mixed | 64 | 11,329 | 9,562 | Yes |
| sat_axis_grouped | pick2 | 33 | 5,940 | 4,851 | Yes |
| sat_axis_grouped | insert | 33 | 5,940 | 4,851 | Yes |
| sat_axis_grouped | mixed | 33 | 5,828 | 4,940 | Yes |
| sat_axis_grouped | pick2 | 64 | 11,520 | 9,408 | Yes |
| sat_axis_grouped | insert | 64 | 11,520 | 9,408 | Yes |
| sat_axis_grouped | mixed | 64 | 11,329 | 9,562 | Yes |
| sat_bidir_grouped | pick2 | 33 | 5,940 | 4,851 | Yes |
| sat_bidir_grouped | insert | 33 | 5,940 | 4,851 | Yes |
| sat_bidir_grouped | mixed | 33 | 5,828 | 4,940 | Yes |
| sat_bidir_grouped | pick2 | 64 | 11,520 | 9,408 | Yes |
| sat_bidir_grouped | insert | 64 | 11,520 | 9,408 | Yes |
| sat_bidir_grouped | mixed | 64 | 11,329 | 9,562 | Yes |

### Batch size and collision scheduling

An initial screen of ten steps per world tested 2, 8, 16, 32 and 64 threads per convex narrow-phase block. The table reports subsequent 60-step tests in both execution orders. The earlier comparison in `scale4` uses `resolved` and `batch64`. All three presets in `scale5` share the same multi-axis retry. The `scale6` presets all add mesh-depth checks. Rates are median total transitions per wall second. Ratios use the first preset in the same group and require two exclusive, valid measurements per side. P95 measures one control period for the entire batch. NVML board memory includes the desktop and caches. These short windows do not measure task completion.

| Group | Stage | Worlds | Preset | Total /s | Within-group ratio | P95 ms | Peak GiB | Valid exclusive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scale4 | pick2 | 16 | resolved | 232.6 | — | 126.5 | 2.45 | 2/2 |
| scale4 | pick2 | 16 | batch64 | 258.6 | 1.112× | 123.8 | 2.41 | 2/2 |
| scale4 | pick2 | 64 | resolved | 334.4 | — | 334.7 | 3.76 | 2/2 |
| scale4 | pick2 | 64 | batch64 | 428.3 | 1.281× | 294.0 | 3.76 | 2/2 |
| scale4 | pick2 | 128 | resolved | 349.6 | — | 647.9 | 5.57 | 2/2 |
| scale4 | pick2 | 128 | batch64 | 461.3 | 1.319× | 550.0 | 5.57 | 2/2 |
| scale4 | insert | 16 | resolved | 75.7 | — | 277.3 | 2.41 | 2/2 |
| scale4 | insert | 16 | batch64 | 79.9 | 1.056× | 269.4 | 2.41 | 2/2 |
| scale4 | insert | 64 | resolved | 115.4 | — | 730.8 | 3.76 | 2/2 |
| scale4 | insert | 64 | batch64 | 127.2 | 1.103× | 674.8 | 3.76 | 2/2 |
| scale4 | insert | 128 | resolved | 121.5 | — | 1388.9 | 5.57 | 2/2 |
| scale4 | insert | 128 | batch64 | 135.7 | 1.117× | 1272.1 | 5.57 | 2/2 |
| scale5 | pick2 | 16 | convex | 184.9 | — | 161.8 | 2.56 | 2/2 |
| scale5 | pick2 | 16 | convex64 | 208.9 | 1.130× | 154.5 | 2.56 | 2/2 |
| scale5 | pick2 | 16 | cohort64 | 268.9 | 1.454× | 103.5 | 2.56 | 2/2 |
| scale5 | pick2 | 64 | convex | 258.6 | — | 450.6 | 3.87 | 2/2 |
| scale5 | pick2 | 64 | convex64 | 326.0 | 1.260× | 396.1 | 3.87 | 2/2 |
| scale5 | pick2 | 64 | cohort64 | 579.7 | 2.241× | 195.7 | 3.87 | 2/2 |
| scale5 | pick2 | 128 | convex | 269.5 | — | 839.5 | 5.69 | 2/2 |
| scale5 | pick2 | 128 | convex64 | 347.5 | 1.290× | 724.7 | 5.69 | 2/2 |
| scale5 | pick2 | 128 | cohort64 | 708.4 | 2.629× | 302.4 | 5.69 | 2/2 |
| scale5 | insert | 16 | convex | 60.5 | — | 352.0 | 2.56 | 2/2 |
| scale5 | insert | 16 | convex64 | 63.1 | 1.043× | 336.5 | 2.56 | 2/2 |
| scale5 | insert | 16 | cohort64 | 80.2 | 1.326× | 270.2 | 2.56 | 2/2 |
| scale5 | insert | 64 | convex | 89.1 | — | 952.0 | 3.87 | 2/2 |
| scale5 | insert | 64 | convex64 | 96.9 | 1.087× | 890.4 | 3.87 | 2/2 |
| scale5 | insert | 64 | cohort64 | 184.5 | 2.072× | 463.8 | 3.89 | 2/2 |
| scale5 | insert | 128 | convex | 91.8 | — | 1837.5 | 5.69 | 2/2 |
| scale5 | insert | 128 | convex64 | — | — | — | 5.65 | 1/2 |
| scale5 | insert | 128 | cohort64 | 225.6 | 2.458× | 762.2 | 5.69 | 2/2 |
| scale6 | pick2 | 16 | checked | — | — | — | 2.37 | 1/2 |
| scale6 | pick2 | 16 | checked64 | — | — | — | 2.37 | 1/2 |
| scale6 | pick2 | 16 | grouped | — | — | — | 2.37 | 1/2 |
| scale6 | pick2 | 64 | checked | — | — | — | 3.60 | 1/2 |
| scale6 | pick2 | 64 | checked64 | — | — | — | 3.68 | 1/2 |
| scale6 | pick2 | 64 | grouped | — | — | — | 3.68 | 1/2 |
| scale6 | pick2 | 128 | checked | — | — | — | 5.42 | 1/2 |
| scale6 | pick2 | 128 | checked64 | — | — | — | 5.45 | 1/2 |
| scale6 | pick2 | 128 | grouped | — | — | — | 5.41 | 1/2 |
| scale6 | insert | 16 | checked | — | — | — | 2.37 | 1/2 |
| scale6 | insert | 16 | checked64 | — | — | — | 2.39 | 1/2 |
| scale6 | insert | 16 | grouped | — | — | — | 2.37 | 1/2 |
| scale6 | insert | 64 | checked | — | — | — | 3.59 | 1/2 |
| scale6 | insert | 64 | checked64 | — | — | — | 3.60 | 1/2 |
| scale6 | insert | 64 | grouped | — | — | — | — | 0/2 |
| scale6 | insert | 128 | checked | 103.9 | — | 1636.8 | 5.58 | 2/2 |
| scale6 | insert | 128 | checked64 | 114.7 | 1.104× | 1501.0 | 5.47 | 2/2 |
| scale6 | insert | 128 | grouped | 254.5 | 2.448× | 676.6 | 5.47 | 2/2 |
| scale7 | pick2 | 16 | sat_bidir | 217.8 | — | 137.9 | 2.27 | 2/2 |
| scale7 | pick2 | 16 | sat_bidir64 | 238.0 | 1.093× | 129.3 | 2.27 | 2/2 |
| scale7 | pick2 | 16 | sat_bidir_grouped | 309.9 | 1.423× | 96.1 | 2.27 | 2/2 |
| scale7 | pick2 | 64 | sat_bidir | 308.4 | — | 384.3 | 3.59 | 2/2 |
| scale7 | pick2 | 64 | sat_bidir64 | 385.3 | 1.250× | 338.4 | 3.59 | 2/2 |
| scale7 | pick2 | 64 | sat_bidir_grouped | 675.1 | 2.189× | 173.6 | 3.59 | 2/2 |
| scale7 | pick2 | 128 | sat_bidir | 319.0 | — | 709.6 | 5.38 | 2/2 |
| scale7 | pick2 | 128 | sat_bidir64 | 410.0 | 1.285× | 613.1 | 5.37 | 2/2 |
| scale7 | pick2 | 128 | sat_bidir_grouped | 838.3 | 2.628× | 257.0 | 5.37 | 2/2 |
| scale7 | insert | 16 | sat_bidir | 47.5 | — | 458.8 | 2.37 | 2/2 |
| scale7 | insert | 16 | sat_bidir64 | 48.5 | 1.020× | 444.6 | 2.27 | 2/2 |
| scale7 | insert | 16 | sat_bidir_grouped | 57.6 | 1.213× | 378.1 | 2.27 | 2/2 |
| scale7 | insert | 64 | sat_bidir | 81.6 | — | 1026.2 | 3.59 | 2/2 |
| scale7 | insert | 64 | sat_bidir64 | 91.9 | 1.127× | 920.4 | 3.59 | 2/2 |
| scale7 | insert | 64 | sat_bidir_grouped | 160.9 | 1.973× | 526.5 | 3.59 | 2/2 |
| scale7 | insert | 128 | sat_bidir | 91.1 | — | 1809.6 | 5.40 | 2/2 |
| scale7 | insert | 128 | sat_bidir64 | 101.7 | 1.117× | 1642.7 | 5.36 | 2/2 |
| scale7 | insert | 128 | sat_bidir_grouped | 216.3 | 2.375× | 773.1 | 5.36 | 2/2 |

**Rejected 128-world insertion window.** In `scale5`, 35 of 36 windows were valid. In the second `convex64` repetition, world 15 had an endpoint motor difference of 0.101662. The other 127 worlds matched. Bit 24 pools early termination, lost integrity and non-finite outputs. Enumerating possible last resets against the archived motors gives one match within 10⁻⁶, a reset after step 31 followed by the remaining actions, with peak component difference 1.60×10⁻⁸. The original record cannot identify the trigger or exclude earlier resets. No median or speed ratio is assigned to this cell.
Separate checks on `convex`, `cohort64`, `checked`, `grouped`, `sat_bidir` and `sat_bidir_grouped` covered the actual Jacobians and contacts at five stages, 20 first handoffs and 24 different starts with action perturbations. An integrity failure at a different time can change which reference commands follow a reset. The offline check rebuilds action hashes against each run’s own event log. Perturbed actions are excluded from performance comparisons.

| Preset | Mixed transitions | Peak reward error | Success | Off table | Invalid contact | Reset match |
| --- | --- | --- | --- | --- | --- | --- |
| resolved | 2520 | 2.12e-07 | 1 | 3 | 2 | Yes |
| batch64 | 2520 | 3.92e-07 | 1 | 3 | 2 | Yes |
| convex | 2520 | 1.72e-07 | 1 | 3 | 2 | Yes |
| cohort64 | 2520 | 4.53e-07 | 1 | 3 | 3 | Yes |
| checked | 2520 | 3.22e-07 | 1 | 3 | 2 | Yes |
| grouped | 2520 | 3.21e-07 | 1 | 3 | 3 | Yes |
| sat | 2520 | 4.72e-07 | 1 | 3 | 2 | Yes |
| sat_grouped | 2520 | 4.46e-07 | 1 | 3 | 3 | Yes |
| sat_axis | 2520 | 4.43e-07 | 1 | 3 | 2 | Yes |
| sat_axis_grouped | 2520 | 3.43e-07 | 1 | 3 | 2 | Yes |
| sat_bidir | 2520 | 4.25e-07 | 1 | 3 | 2 | Yes |
| sat_bidir_grouped | 2520 | 3.31e-07 | 1 | 3 | 3 | Yes |

### Full parallel packing runs

The [batch benchmark](stone/gpu/batch_speed.py) starts from the same folded stack and applies 3,977 commands per world. Even worlds receive `paced`, odd worlds receive `success`. Both share the first 990 steps and differ over 2,548 control intervals. Each period logs pre-reset observations, rewards, decisions and the origins of the tray and ten cartons on CUDA, then synchronizes once. Initialization, warm-up, final readback and policy inference are excluded.

Success requires no early reset, intact history and a six-carton success termination at the last step. A valid world can still miss delivery and fail the task. Throughput counts all transitions over the measured wall time, including failures. Each world is compared to the corresponding 4.1 CPU run up to its first end or the last command. The archive includes per-world termination steps, flags, rewards and error summaries.

`batch5` compares three schedules with exhaustive axes and directed retries. `batch4` retains the earlier two-axis screen and strict depth threshold. Both also record base support at every substep through withdrawal.

`batch1` compares the earlier `resolved` and `batch64` presets. In `batch2` the native `baseline` and the two corrected presets `hulls` and `hulls64` also log per-carton handoffs, contacts and solver iterations. Group `batch3` uses the same contact corrections and logging across `convex`, `convex64` and `cohort64`. All three presets in `batch4` share the mesh-depth check and record the deck load at every substep of the final 98 control periods. The second repetition within each group reverses run order. One run contains 254,528 transitions across 64 worlds. Compare timings within groups because the recorded fields differ. MHz gives median sampled SM clock and GiB reports the peak board memory sample.

| Run | Preset | Paced | Original | Valid worlds | Early ends | Device errors | MHz | GiB | Wall s | Total /s | P95 ms | RMS mm | Max mm | Exclusive |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| batch1/1 | resolved | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2152.0 | 3.9 | 994.3 | 256.0 | 541.6 | 0.141 | 5.025 | yes |
| batch1/2 | batch64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2077.0 | 3.9 | 761.8 | 334.1 | 498.6 | 0.116 | 4.615 | yes |
| batch1/3 | batch64 | 31 / 32 | 32 / 32 | 63 | 1 | 1 | 2070.0 | 3.9 | 745.5 | 341.4 | 493.9 | 0.123 | 4.484 | yes |
| batch1/4 | resolved | 31 / 32 | 29 / 32 | 61 | 3 | 3 | 2122.0 | 3.9 | 918.3 | 277.2 | 538.8 | 0.142 | 4.813 | yes |
| batch2/1 | baseline | 26 / 32 | 29 / 32 | 64 | 0 | 0 | 2355.0 | 3.4 | 960.7 | 265.0 | 593.0 | 0.142 | 4.852 | yes |
| batch2/2 | hulls | 31 / 32 | 32 / 32 | 64 | 0 | 0 | 1927.0 | 4.9 | 1121.6 | 226.9 | 626.6 | 0.129 | 4.668 | yes |
| batch2/3 | hulls64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1875.0 | 4.2 | 1072.3 | 237.4 | 566.9 | 0.112 | 5.043 | yes |
| batch2/4 | hulls64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1867.0 | 4.2 | 861.5 | 295.5 | 563.7 | 0.123 | 4.842 | yes |
| batch2/5 | hulls | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1950.0 | 4.8 | 1069.2 | 238.1 | 645.6 | 0.131 | 4.609 | yes |
| batch2/6 | baseline | 30 / 32 | 28 / 32 | 64 | 0 | 0 | 2370.0 | 3.0 | 964.0 | 264.0 | 601.5 | 0.094 | 1.780 | yes |
| batch3/1 | convex | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1935.0 | 4.0 | 1064.2 | 239.2 | 589.3 | 0.123 | 4.518 | yes |
| batch3/2 | convex64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1867.0 | 4.1 | 1018.4 | 249.9 | 540.7 | 0.161 | 4.746 | yes |
| batch3/3 | cohort64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2160.0 | 4.4 | 466.4 | 545.8 | 287.7 | 0.128 | 4.814 | yes |
| batch3/4 | cohort64 | 31 / 32 | 32 / 32 | 64 | 0 | 0 | 2190.0 | 4.2 | 583.4 | 436.3 | 306.3 | 0.106 | 4.432 | yes |
| batch3/5 | convex64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1867.0 | 4.1 | 904.8 | 281.3 | 599.1 | 0.140 | 4.989 | no |
| batch3/6 | convex | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1935.0 | 3.9 | 1089.5 | 233.6 | 644.3 | 0.128 | 4.826 | yes |
| batch4/1 | checked | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1987.0 | 4.0 | 1253.7 | 203.0 | 627.5 | 0.129 | 4.857 | yes |
| batch4/2 | checked64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1882.0 | 3.9 | 880.9 | 288.9 | 580.1 | 0.138 | 5.053 | yes |
| batch4/3 | grouped | 31 / 32 | 32 / 32 | 64 | 0 | 0 | 2171.0 | 4.2 | 479.2 | 531.2 | 283.6 | 0.132 | 4.914 | no |
| batch4/4 | grouped | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2190.0 | 3.9 | 473.7 | 537.3 | 283.4 | 0.132 | 4.722 | yes |
| batch4/5 | checked64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1890.0 | 3.9 | 857.0 | 297.0 | 564.2 | 0.132 | 4.850 | yes |
| batch4/6 | checked | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1957.0 | 3.9 | 1040.7 | 244.6 | 614.3 | 0.108 | 4.494 | yes |
| batch5/1 | sat_bidir | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1987.0 | 3.7 | 1016.3 | 250.4 | 682.2 | 0.151 | 4.789 | yes |
| batch5/2 | sat_bidir64 | 31 / 32 | 32 / 32 | 64 | 0 | 0 | 1912.0 | 3.8 | 839.9 | 303.1 | 619.3 | 0.119 | 4.771 | yes |
| batch5/3 | sat_bidir_grouped | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2242.0 | 3.8 | 488.9 | 520.6 | 340.7 | 0.137 | 4.803 | yes |
| batch5/4 | sat_bidir_grouped | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2242.0 | 3.7 | 483.1 | 526.9 | 339.7 | 0.127 | 5.217 | yes |
| batch5/5 | sat_bidir64 | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 1920.0 | 3.7 | 845.7 | 301.0 | 617.3 | 0.115 | 5.057 | yes |
| batch5/6 | sat_bidir | 32 / 32 | 32 / 32 | 64 | 0 | 0 | 2017.0 | 3.8 | 1190.2 | 213.9 | 678.5 | 0.129 | 4.505 | yes |

Each world is matched to the CPU 4.1 recording for its own commands. Compare pre-reset wrist signals and packed counts after each control period. Force and torque RMS and peak differences use three components per wrist. The archive retains sums of squares and extrema over 25-period groups, including the last partial second. Pack eligibility depends on orientation and support. A brief mismatch alone cannot establish a failed transfer. Longest mismatch is the largest uninterrupted span in any one world.

| Run | Preset | Force RMS N | Peak force error N | Torque RMS N·m | Peak torque error N·m | Count mismatches / compared periods | Longest mismatch s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| batch1/1 | resolved | 0.1183 | 11.801 | 0.02793 | 1.3746 | 2,187 / 254,528 | 1.64 |
| batch1/2 | batch64 | 0.1001 | 10.996 | 0.02828 | 1.4134 | 2,140 / 254,528 | 1.28 |
| batch1/3 | batch64 | 0.1046 | 10.713 | 0.02822 | 1.4326 | 2,222 / 250,900 | 0.28 |
| batch1/4 | resolved | 0.1177 | 11.190 | 0.02833 | 1.4960 | 4,077 / 243,643 | 32.76 |
| batch2/1 | baseline | 0.1183 | 11.250 | 0.02879 | 1.5748 | 19,118 / 254,528 | 53.48 |
| batch2/2 | hulls | 0.1087 | 10.990 | 0.02846 | 1.5159 | 4,282 / 254,528 | 32.80 |
| batch2/3 | hulls64 | 0.1001 | 11.877 | 0.02822 | 1.4408 | 2,069 / 254,528 | 1.16 |
| batch2/4 | hulls64 | 0.1067 | 11.229 | 0.02820 | 1.4465 | 2,221 / 254,528 | 0.28 |
| batch2/5 | hulls | 0.1116 | 10.673 | 0.02823 | 1.4612 | 2,109 / 254,528 | 0.28 |
| batch2/6 | baseline | 0.0852 | 5.884 | 0.02775 | 1.4479 | 12,647 / 254,528 | 53.84 |
| batch3/1 | convex | 0.1069 | 11.449 | 0.02809 | 1.4491 | 2,225 / 254,528 | 0.28 |
| batch3/2 | convex64 | 0.1291 | 11.073 | 0.02859 | 1.4323 | 2,161 / 254,528 | 0.28 |
| batch3/3 | cohort64 | 0.1087 | 11.467 | 0.02834 | 1.3651 | 2,089 / 254,528 | 0.40 |
| batch3/4 | cohort64 | 0.0956 | 10.813 | 0.02848 | 1.2760 | 2,025 / 254,528 | 0.28 |
| batch3/5 | convex64 | 0.1163 | 12.219 | 0.02813 | 1.4377 | 2,283 / 254,528 | 1.44 |
| batch3/6 | convex | 0.1073 | 10.727 | 0.02814 | 1.5923 | 2,063 / 254,528 | 0.24 |
| batch4/1 | checked | 0.1103 | 12.452 | 0.02869 | 1.6535 | 2,002 / 254,528 | 0.24 |
| batch4/2 | checked64 | 0.1156 | 12.044 | 0.02847 | 1.5071 | 2,141 / 254,528 | 1.52 |
| batch4/3 | grouped | 0.1090 | 11.932 | 0.02810 | 1.4315 | 2,223 / 254,528 | 2.08 |
| batch4/4 | grouped | 0.1117 | 11.771 | 0.02820 | 1.3994 | 2,137 / 254,528 | 1.88 |
| batch4/5 | checked64 | 0.1106 | 11.101 | 0.02828 | 1.4141 | 2,209 / 254,528 | 1.56 |
| batch4/6 | checked | 0.0966 | 11.128 | 0.02795 | 1.4219 | 2,294 / 254,528 | 1.88 |
| batch5/1 | sat_bidir | 0.1251 | 11.930 | 0.02854 | 1.4736 | 2,144 / 254,528 | 1.64 |
| batch5/2 | sat_bidir64 | 0.1033 | 10.826 | 0.02783 | 1.3782 | 4,186 / 254,528 | 32.80 |
| batch5/3 | sat_bidir_grouped | 0.1139 | 11.065 | 0.02808 | 1.5163 | 2,346 / 254,528 | 2.56 |
| batch5/4 | sat_bidir_grouped | 0.1092 | 12.696 | 0.02817 | 1.4603 | 2,055 / 254,528 | 0.28 |
| batch5/5 | sat_bidir64 | 0.0973 | 12.087 | 0.02795 | 1.5271 | 2,178 / 254,528 | 2.04 |
| batch5/6 | sat_bidir | 0.1052 | 11.168 | 0.02830 | 1.4506 | 2,174 / 254,528 | 1.40 |

### Where the wrist readings diverge

Select each command stream’s maximum absolute force component error across both wrists. Archive all six axes per wrist for all matching worlds for that second and one second on either side, with double precision CPU readings. Samples are taken at 25 Hz and end at the first termination. The median and count above 5 N compare that same axis and step. The last column counts consecutive samples above 5 N in the peak world. This threshold is descriptive only. World IDs start at zero, step numbers at one. Single-world tests use only the paced demonstration.

| Run | Preset | Drive | World | Step | Local axis | CPU N | GPU N | Abs. error N | Median error N | Above 5 N | Samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| batch3/1 | convex | paced | 26 | 3562 | right Z | 11.839 | 0.391 | 11.449 | 2.203 | 4 / 32 | 14 |
| batch3/1 | convex | success | 7 | 3628 | right Z | -4.521 | -10.795 | 6.273 | 2.384 | 5 / 32 | 1 |
| batch3/2 | convex64 | paced | 36 | 3562 | right Z | 11.839 | 0.766 | 11.073 | 2.595 | 11 / 32 | 14 |
| batch3/2 | convex64 | success | 23 | 3628 | right Z | -4.521 | -11.153 | 6.632 | 2.085 | 3 / 32 | 1 |
| batch3/3 | cohort64 | paced | 2 | 3562 | right Z | 11.839 | 0.372 | 11.467 | 2.287 | 5 / 32 | 15 |
| batch3/3 | cohort64 | success | 63 | 3628 | right Z | -4.521 | -11.577 | 7.056 | 2.358 | 6 / 32 | 1 |
| batch3/4 | cohort64 | paced | 2 | 3562 | right Z | 11.839 | 1.026 | 10.813 | 2.153 | 2 / 32 | 14 |
| batch3/4 | cohort64 | success | 49 | 3628 | right Z | -4.521 | -10.456 | 5.935 | 2.258 | 4 / 32 | 1 |
| batch3/5 | convex64 | paced | 10 | 3562 | right Z | 11.839 | -0.380 | 12.219 | 2.049 | 7 / 32 | 15 |
| batch3/5 | convex64 | success | 51 | 3628 | right Z | -4.521 | -11.594 | 7.073 | 2.023 | 2 / 32 | 1 |
| batch3/6 | convex | paced | 6 | 3562 | right Z | 11.839 | 1.113 | 10.727 | 2.144 | 5 / 32 | 14 |
| batch3/6 | convex | success | 23 | 3628 | right Z | -4.521 | -11.511 | 6.990 | 2.375 | 1 / 32 | 1 |
| batch4/1 | checked | paced | 50 | 3562 | right Z | 11.839 | -0.613 | 12.452 | 2.228 | 6 / 32 | 14 |
| batch4/1 | checked | success | 43 | 3628 | right Z | -4.521 | -10.755 | 6.234 | 2.464 | 2 / 32 | 1 |
| batch4/2 | checked64 | paced | 54 | 3562 | right Z | 11.839 | -0.205 | 12.044 | 2.455 | 7 / 32 | 14 |
| batch4/2 | checked64 | success | 45 | 3628 | right Z | -4.521 | -10.345 | 5.824 | 2.472 | 4 / 32 | 1 |
| batch4/3 | grouped | paced | 36 | 3562 | right Z | 11.839 | -0.092 | 11.932 | 2.194 | 5 / 32 | 15 |
| batch4/3 | grouped | success | 25 | 3628 | right Z | -4.521 | -10.222 | 5.701 | 2.292 | 3 / 32 | 1 |
| batch4/4 | grouped | paced | 34 | 3562 | right Z | 11.839 | 0.068 | 11.771 | 2.421 | 6 / 32 | 15 |
| batch4/4 | grouped | success | 41 | 3628 | right Z | -4.521 | -10.662 | 6.140 | 2.270 | 3 / 32 | 1 |
| batch4/5 | checked64 | paced | 0 | 3562 | right Z | 11.839 | 0.738 | 11.101 | 2.315 | 6 / 32 | 14 |
| batch4/5 | checked64 | success | 19 | 3631 | right Z | -0.226 | -6.120 | 5.893 | 0.989 | 3 / 32 | 1 |
| batch4/6 | checked | paced | 40 | 3562 | right Z | 11.839 | 0.712 | 11.128 | 2.185 | 2 / 32 | 14 |
| batch4/6 | checked | success | 1 | 3628 | right Z | -4.521 | -10.608 | 6.087 | 2.168 | 4 / 32 | 1 |
| batch5/1 | sat_bidir | paced | 22 | 3562 | right Z | 11.839 | -0.091 | 11.930 | 2.541 | 9 / 32 | 15 |
| batch5/1 | sat_bidir | success | 33 | 3631 | right Z | -0.226 | -5.878 | 5.652 | 0.959 | 1 / 32 | 1 |
| batch5/2 | sat_bidir64 | paced | 24 | 3562 | right Z | 11.839 | 1.013 | 10.826 | 2.053 | 4 / 32 | 14 |
| batch5/2 | sat_bidir64 | success | 5 | 3628 | right Z | -4.521 | -12.387 | 7.866 | 2.092 | 5 / 32 | 1 |
| batch5/3 | sat_bidir_grouped | paced | 26 | 3562 | right Z | 11.839 | 0.774 | 11.065 | 2.518 | 6 / 32 | 14 |
| batch5/3 | sat_bidir_grouped | success | 3 | 3628 | right Z | -4.521 | -11.756 | 7.235 | 2.467 | 7 / 32 | 1 |
| batch5/4 | sat_bidir_grouped | paced | 24 | 3562 | right Z | 11.839 | -0.856 | 12.696 | 2.373 | 5 / 32 | 14 |
| batch5/4 | sat_bidir_grouped | success | 31 | 3628 | right Z | -4.521 | -10.349 | 5.828 | 1.888 | 3 / 32 | 1 |
| batch5/5 | sat_bidir64 | paced | 32 | 3562 | right Z | 11.839 | -0.248 | 12.087 | 2.429 | 2 / 32 | 15 |
| batch5/5 | sat_bidir64 | success | 27 | 3631 | right Z | -0.226 | -5.910 | 5.683 | 0.920 | 4 / 32 | 1 |
| batch5/6 | sat_bidir | paced | 38 | 3562 | right Z | 11.839 | 0.672 | 11.168 | 1.917 | 5 / 32 | 14 |
| batch5/6 | sat_bidir | success | 59 | 3628 | right Z | -4.521 | -10.614 | 6.093 | 1.887 | 3 / 32 | 1 |
| isolate1/1 | convex_stock | paced | 0 | 3560 | right Z | 6.138 | 9.002 | 2.864 | 2.864 | 0 / 1 | 0 |
| isolate1/2 | convex | paced | 0 | 3559 | right Z | -14.265 | -12.147 | 2.118 | 2.118 | 0 / 1 | 0 |
| isolate1/3 | convex | paced | 0 | 3561 | right Z | 11.787 | 9.248 | 2.539 | 2.539 | 0 / 1 | 0 |
| isolate1/4 | convex_stock | paced | 0 | 2891 | right Z | -6.287 | -8.326 | 2.038 | 2.038 | 0 / 1 | 0 |
| isolate2/1 | checked_stock | paced | 0 | 3559 | right X | -0.864 | 1.568 | 2.432 | 2.432 | 0 / 1 | 0 |
| isolate2/2 | checked | paced | 0 | 3559 | right X | -0.864 | 1.269 | 2.132 | 2.132 | 0 / 1 | 0 |
| isolate2/3 | checked | paced | 0 | 3559 | right Z | -14.265 | -10.920 | 3.345 | 3.345 | 0 / 1 | 0 |
| isolate2/4 | checked_stock | paced | 0 | 2061 | right Z | -6.287 | -8.351 | 2.064 | 2.064 | 0 / 1 | 0 |
| isolate3/1 | sat_bidir_stock | paced | 0 | 3561 | right Z | 11.787 | 8.697 | 3.089 | 3.089 | 0 / 1 | 0 |
| isolate3/2 | sat_bidir | paced | 0 | 3561 | right Z | 11.787 | 8.897 | 2.890 | 2.890 | 0 / 1 | 0 |
| isolate3/3 | sat_bidir | paced | 0 | 3562 | right Z | 11.839 | 2.486 | 9.353 | 9.353 | 1 / 1 | 15 |
| isolate3/4 | sat_bidir_stock | paced | 0 | 2891 | right Z | -6.287 | -8.327 | 2.040 | 2.040 | 0 / 1 | 0 |

In world 2 of `batch3/3`, right wrist local Z differed from CPU by 11.47 N at 142.48 s, with 15 consecutive samples over 5 N while the sixth carton landed. Position RMS and terminal success cannot establish contact force fidelity. Force feedback policies require separate validation.

**Rejected full-run comparisons.** In `batch3/4`, world 22, carton 1 was eligible one step before the end. Its final byte changed from 63 to 7. Lift, transport and handoff remained, but at least one of the 80 substeps had a deck load at or below 45% of carton weight. The height difference from CPU was only about 0.012 mm. The original timer did not retain the raw substep forces. One GPU sample in run five detected another compute process. None of the three pairings in this group qualifies for a speed ratio.

### Throughput over a full rollout

The next table splits the actual full traces at control steps 220, 450, 990, 3,193, 3,879 and 3,977. Phase names describe approximate windows because the two demonstrations differ in timing. Each rate is the median aggregate transitions/s over two repetitions. Rates include all attempts. The [speed gate](stone/gpu/qualify.py) requires both orders in the same group, identical settings except for narrow-phase width and solve or collision scheduling, exclusive runs, all worlds successful and no zero normals during integration. A group without these counters does not qualify.

| Group | Preset | Passed | Draw | Transfer | Open | First five | Insert and align | Withdraw | Full |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| batch1 | resolved | 124 / 128 | 226.4 | 277.4 | 317.6 | 348.9 | 146.5 | 243.6 | 266.6 |
| batch1 | batch64 | 127 / 128 | 267.0 | 350.3 | 446.2 | 481.4 | 164.5 | 298.5 | 337.8 |
| batch2 | baseline | 113 / 128 | 225.6 | 305.2 | 357.1 | 349.1 | 135.4 | 236.1 | 264.5 |
| batch2 | hulls | 127 / 128 | 185.3 | 253.2 | 290.1 | 310.1 | 124.3 | 197.8 | 232.5 |
| batch2 | hulls64 | 128 / 128 | 231.8 | 293.8 | 344.6 | 349.7 | 142.5 | 251.7 | 266.4 |
| batch3 | convex | 128 / 128 | 182.1 | 253.6 | 286.5 | 314.8 | 128.9 | 199.9 | 236.4 |
| batch3 | convex64 | 128 / 128 | 231.1 | 292.7 | 343.9 | 348.3 | 141.0 | 261.5 | 265.6 |
| batch3 | cohort64 | 127 / 128 | 422.2 | 545.3 | 636.8 | 632.4 | 266.8 | 446.7 | 491.0 |
| batch4 | checked | 128 / 128 | 199.3 | 245.6 | 284.0 | 282.2 | 126.2 | 197.9 | 223.8 |
| batch4 | checked64 | 128 / 128 | 229.7 | 335.4 | 385.4 | 414.0 | 141.9 | 263.1 | 293.0 |
| batch4 | grouped | 127 / 128 | 430.7 | 583.1 | 699.1 | 702.8 | 281.4 | 506.7 | 534.3 |
| batch5 | sat_bidir | 128 / 128 | 218.3 | 271.3 | 311.7 | 310.5 | 115.4 | 226.4 | 232.1 |
| batch5 | sat_bidir64 | 127 / 128 | 254.3 | 371.0 | 425.3 | 454.7 | 132.2 | 260.9 | 302.0 |
| batch5 | sat_bidir_grouped | 128 / 128 | 472.9 | 666.8 | 766.7 | 760.0 | 232.2 | 443.4 | 523.7 |

| Group | Control | Candidate | Control /s | Candidate /s | Qualified ratio | Timing gate |
| --- | --- | --- | --- | --- | --- | --- |
| batch1 | resolved | batch64 | 266.6 | 337.8 | — | input, invalid, task, missing contacts, settings |
| batch2 | baseline | hulls | 264.5 | 232.5 | — | task, zero normal, settings |
| batch2 | baseline | hulls64 | 264.5 | 266.4 | — | task, zero normal, settings |
| batch2 | hulls | hulls64 | 232.5 | 266.4 | — | task |
| batch3 | convex | convex64 | 236.4 | 265.6 | — | shared |
| batch3 | convex | cohort64 | 236.4 | 491.0 | — | task |
| batch3 | convex64 | cohort64 | 265.6 | 491.0 | — | shared, task |
| batch4 | checked | checked64 | 223.8 | 293.0 | 1.309× | Pass |
| batch4 | checked | grouped | 223.8 | 534.3 | — | shared, task |
| batch4 | checked64 | grouped | 293.0 | 534.3 | — | shared, task |
| batch5 | sat_bidir | sat_bidir64 | 232.1 | 302.0 | — | task |
| batch5 | sat_bidir | sat_bidir_grouped | 232.1 | 523.7 | 2.256× | Pass |
| batch5 | sat_bidir64 | sat_bidir_grouped | 302.0 | 523.7 | — | task |

The slowest simulated second maximizes elapsed time across sliding windows of 25 consecutive control periods. Aggregate rate is 64 × 25 divided by that window's wall seconds. Times start at the folded reset. Each run is scanned separately.

| Run | Preset | Slowest window starts s | Wall s in window | Window total /s | Worst period ms |
| --- | --- | --- | --- | --- | --- |
| batch1/1 | resolved | 128.84 | 16.02 | 99.9 | 742.3 |
| batch1/2 | batch64 | 128.88 | 14.87 | 107.6 | 695.9 |
| batch1/3 | batch64 | 128.88 | 14.74 | 108.6 | 689.0 |
| batch1/4 | resolved | 128.84 | 15.82 | 101.1 | 735.9 |
| batch2/1 | baseline | 143.48 | 18.58 | 86.1 | 883.4 |
| batch2/2 | hulls | 4.56 | 19.57 | 81.8 | 882.4 |
| batch2/3 | hulls64 | 128.84 | 17.07 | 93.7 | 802.6 |
| batch2/4 | hulls64 | 128.84 | 17.02 | 94.0 | 799.2 |
| batch2/5 | hulls | 141.40 | 19.17 | 83.5 | 893.7 |
| batch2/6 | baseline | 143.44 | 18.52 | 86.4 | 860.7 |
| batch3/1 | convex | 4.56 | 19.22 | 83.3 | 817.2 |
| batch3/2 | convex64 | 128.84 | 16.35 | 97.8 | 796.2 |
| batch3/3 | cohort64 | 128.88 | 9.05 | 176.7 | 434.3 |
| batch3/4 | cohort64 | 142.76 | 8.99 | 177.9 | 443.1 |
| batch3/5 | convex64 | 128.84 | 18.02 | 88.8 | 846.9 |
| batch3/6 | convex | 128.88 | 19.11 | 83.7 | 894.9 |
| batch4/1 | checked | 128.84 | 18.59 | 86.1 | 860.8 |
| batch4/2 | checked64 | 128.88 | 17.46 | 91.6 | 819.5 |
| batch4/3 | grouped | 128.80 | 8.76 | 182.6 | 417.6 |
| batch4/4 | grouped | 128.84 | 8.60 | 186.1 | 416.1 |
| batch4/5 | checked64 | 128.84 | 17.02 | 94.0 | 801.3 |
| batch4/6 | checked | 128.88 | 18.21 | 87.9 | 856.9 |
| batch5/1 | sat_bidir | 128.88 | 21.63 | 74.0 | 935.2 |
| batch5/2 | sat_bidir64 | 128.88 | 19.41 | 82.4 | 837.9 |
| batch5/3 | sat_bidir_grouped | 141.40 | 10.97 | 145.8 | 518.7 |
| batch5/4 | sat_bidir_grouped | 141.44 | 10.98 | 145.7 | 524.3 |
| batch5/5 | sat_bidir64 | 128.88 | 19.40 | 82.5 | 835.8 |
| batch5/6 | sat_bidir | 128.88 | 21.40 | 74.8 | 925.6 |

### Delivery checks by carton

Before automatic resets, runs from `batch2` onwards record one byte per carton, control period and world. Low to high bits denote lift, transport, delivery, continuous support, seating, eligibility, left-hand transit and right-hand transit. Check that each eligible carton was carried, delivered and seated. At each step the total must match the scorer. The final three columns count worlds.

| Run | Preset | Passed | Periods with different delivery flags | Transit interrupted before handoff | Missing final delivery | Carried and seated without handoff |
| --- | --- | --- | --- | --- | --- | --- |
| batch2/1 | baseline | 55 / 64 | 21970 | 25 | 9 | 9 |
| batch2/2 | hulls | 63 / 64 | 2761 | 11 | 1 | 1 |
| batch2/3 | hulls64 | 64 / 64 | 58 | 6 | 0 | 0 |
| batch2/4 | hulls64 | 64 / 64 | 55 | 9 | 0 | 0 |
| batch2/5 | hulls | 64 / 64 | 65 | 17 | 0 | 0 |
| batch2/6 | baseline | 58 / 64 | 13777 | 25 | 6 | 6 |
| batch3/1 | convex | 64 / 64 | 55 | 0 | 0 | 0 |
| batch3/2 | convex64 | 64 / 64 | 59 | 0 | 0 | 0 |
| batch3/3 | cohort64 | 64 / 64 | 55 | 0 | 0 | 0 |
| batch3/4 | cohort64 | 63 / 64 | 59 | 0 | 0 | 0 |
| batch3/5 | convex64 | 64 / 64 | 59 | 0 | 0 | 0 |
| batch3/6 | convex | 64 / 64 | 57 | 0 | 0 | 0 |
| batch4/1 | checked | 64 / 64 | 66 | 0 | 0 | 0 |
| batch4/2 | checked64 | 64 / 64 | 56 | 0 | 0 | 0 |
| batch4/3 | grouped | 63 / 64 | 54 | 0 | 0 | 0 |
| batch4/4 | grouped | 64 / 64 | 55 | 0 | 0 | 0 |
| batch4/5 | checked64 | 64 / 64 | 53 | 0 | 0 | 0 |
| batch4/6 | checked | 64 / 64 | 60 | 0 | 0 | 0 |
| batch5/1 | sat_bidir | 64 / 64 | 60 | 0 | 0 | 0 |
| batch5/2 | sat_bidir64 | 63 / 64 | 2767 | 1 | 1 | 1 |
| batch5/3 | sat_bidir_grouped | 64 / 64 | 59 | 0 | 0 | 0 |
| batch5/4 | sat_bidir_grouped | 64 / 64 | 59 | 0 | 0 | 0 |
| batch5/5 | sat_bidir64 | 64 / 64 | 58 | 0 | 0 | 0 |
| batch5/6 | sat_bidir | 64 / 64 | 57 | 0 | 0 | 0 |

**Loss of support at the endpoint.** In `batch3/4` with cohort64, previously eligible cartons losing continuous support in the last interval in world 22 were 1. The minimum deck load across 80 substeps must exceed 45% of carton weight (3.70818 N). The timed run stored the per-carton predicates only. The exact force and collision cause are unknown. The failure is retained.

| Run | Preset | World | Carton | Time s | Wrist | Pad loads N | Deck N |
| --- | --- | --- | --- | --- | --- | --- | --- |
| batch2/1 | baseline | 3 | 7 | 138.5030 | R | 30.6240 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 4 | 0 | 49.5300 | R | 0.0000 / 23.5609 | 0.0000 |
| batch2/1 | baseline | 7 | 0 | 52.0190 | R | 0.0000 / 22.7730 | 0.0000 |
| batch2/1 | baseline | 9 | 7 | 138.5240 | R | 30.7154 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 11 | 7 | 138.5255 | R | 30.7135 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 13 | 7 | 138.5025 | R | 30.6252 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 24 | 6 | 98.5790 | R | 21.6570 / 21.1336 | 0.0000 |
| batch2/1 | baseline | 25 | 7 | 138.5015 | R | 30.6284 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 27 | 0 | 51.5295 | R | 0.0000 / 23.5246 | 0.0000 |
| batch2/1 | baseline | 32 | 0 | 49.9265 | R | 0.0000 / 22.5918 | 0.0000 |
| batch2/1 | baseline | 33 | 7 | 138.5250 | R | 30.7152 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 36 | 0 | 49.9220 | R | 0.0000 / 22.8105 | 0.0000 |
| batch2/1 | baseline | 36 | 6 | 98.5845 | R | 21.6992 / 21.1223 | 0.0000 |
| batch2/1 | baseline | 38 | 6 | 98.5390 | R | 21.6990 / 21.2437 | 0.0000 |
| batch2/1 | baseline | 44 | 7 | 141.5210 | R | 32.0618 / 30.7427 | 0.0000 |
| batch2/1 | baseline | 46 | 6 | 98.5425 | R | 21.7369 / 21.2480 | 0.0000 |
| batch2/1 | baseline | 47 | 7 | 138.5045 | R | 30.6224 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 49 | 7 | 138.5050 | R | 30.6222 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 52 | 0 | 49.5255 | R | 0.0000 / 23.5362 | 0.0000 |
| batch2/1 | baseline | 53 | 7 | 138.5010 | R | 30.6296 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 54 | 6 | 98.5770 | R | 21.6859 / 21.1366 | 0.0000 |
| batch2/1 | baseline | 55 | 7 | 138.5255 | R | 30.7140 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 59 | 7 | 138.5250 | R | 30.7152 / 0.0000 | 0.0000 |
| batch2/1 | baseline | 61 | 0 | 51.5310 | R | 0.0000 / 23.5251 | 0.0000 |
| batch2/1 | baseline | 62 | 0 | 49.9220 | R | 0.0000 / 22.8154 | 0.0000 |
| batch2/1 | baseline | 63 | 7 | 138.5245 | R | 30.7159 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 1 | 7 | 138.5085 | R | 30.6272 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 3 | 7 | 138.4990 | R | 30.6388 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 5 | 7 | 138.5040 | R | 30.6222 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 14 | 0 | 49.9265 | R | 0.0000 / 22.6009 | 0.0000 |
| batch2/2 | hulls | 21 | 7 | 138.5080 | R | 30.6263 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 29 | 7 | 138.5245 | R | 30.7155 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 35 | 7 | 138.5080 | R | 30.6262 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 39 | 7 | 138.5015 | R | 30.6282 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 41 | 7 | 138.4990 | R | 30.6388 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 55 | 7 | 138.5060 | R | 30.6221 / 0.0000 | 0.0000 |
| batch2/2 | hulls | 57 | 7 | 138.5025 | R | 30.6249 / 0.0000 | 0.0000 |
| batch2/3 | hulls64 | 9 | 7 | 138.5245 | R | 30.7159 / 0.0000 | 0.0000 |
| batch2/3 | hulls64 | 11 | 7 | 138.5275 | R | 30.7086 / 0.0000 | 0.0000 |
| batch2/3 | hulls64 | 21 | 7 | 138.5050 | R | 30.6227 / 0.0000 | 0.0000 |
| batch2/3 | hulls64 | 29 | 7 | 138.5265 | R | 30.7115 / 0.0000 | 0.0000 |
| batch2/3 | hulls64 | 49 | 7 | 138.4985 | R | 30.6417 / 0.0000 | 0.0000 |
| batch2/3 | hulls64 | 63 | 7 | 138.5065 | R | 30.6231 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 19 | 7 | 138.4965 | R | 30.6553 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 25 | 7 | 138.5255 | R | 30.7136 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 29 | 7 | 138.4975 | R | 30.6476 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 45 | 7 | 138.5255 | R | 30.7141 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 49 | 7 | 138.5040 | R | 30.6226 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 53 | 7 | 138.4980 | R | 30.6444 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 55 | 7 | 138.5255 | R | 30.7140 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 61 | 7 | 138.5015 | R | 30.6283 / 0.0000 | 0.0000 |
| batch2/4 | hulls64 | 63 | 7 | 138.5000 | R | 30.6338 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 1 | 7 | 138.4965 | R | 30.6555 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 3 | 7 | 138.5025 | R | 30.6253 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 5 | 7 | 138.5255 | R | 30.7137 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 13 | 7 | 138.4965 | R | 30.6554 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 15 | 7 | 138.5030 | R | 30.6237 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 23 | 7 | 138.5030 | R | 30.6239 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 25 | 7 | 138.5255 | R | 30.7137 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 27 | 7 | 138.4980 | R | 30.6447 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 35 | 7 | 138.5080 | R | 30.6259 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 41 | 7 | 138.5035 | R | 30.6237 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 47 | 7 | 138.5035 | R | 30.6226 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 51 | 7 | 138.5260 | R | 30.7130 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 53 | 7 | 138.5035 | R | 30.6237 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 57 | 7 | 138.4965 | R | 30.6551 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 59 | 7 | 138.4955 | R | 30.6628 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 61 | 7 | 138.5260 | R | 30.7125 / 0.0000 | 0.0000 |
| batch2/5 | hulls | 63 | 7 | 138.4980 | R | 30.6447 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 2 | 0 | 49.5335 | R | 0.0000 / 23.5569 | 0.0000 |
| batch2/6 | baseline | 3 | 7 | 138.5040 | R | 30.6222 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 5 | 7 | 138.5020 | R | 30.6258 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 11 | 0 | 52.0030 | R | 0.0000 / 23.2138 | 0.0000 |
| batch2/6 | baseline | 11 | 7 | 138.4985 | R | 30.6414 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 15 | 7 | 138.5030 | R | 30.6239 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 16 | 6 | 98.6170 | R | 21.7831 / 21.0216 | 0.0000 |
| batch2/6 | baseline | 17 | 7 | 138.4985 | R | 30.6415 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 19 | 0 | 51.5310 | R | 0.0000 / 23.5301 | 0.0000 |
| batch2/6 | baseline | 19 | 7 | 138.4975 | R | 30.6477 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 26 | 6 | 98.6115 | R | 21.7511 / 21.0359 | 0.0000 |
| batch2/6 | baseline | 29 | 7 | 138.5025 | R | 30.6256 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 31 | 7 | 138.4965 | R | 30.6554 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 32 | 6 | 98.5350 | R | 21.6118 / 21.2335 | 0.0000 |
| batch2/6 | baseline | 33 | 7 | 138.5255 | R | 30.7140 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 34 | 6 | 98.6010 | R | 21.7571 / 21.0698 | 0.0000 |
| batch2/6 | baseline | 35 | 0 | 51.5290 | R | 0.0000 / 23.5193 | 0.0000 |
| batch2/6 | baseline | 35 | 7 | 138.4985 | R | 30.6415 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 36 | 6 | 98.5820 | R | 21.6695 / 21.1277 | 0.0000 |
| batch2/6 | baseline | 37 | 0 | 51.5300 | R | 0.0000 / 23.5256 | 0.0000 |
| batch2/6 | baseline | 43 | 7 | 138.5270 | R | 30.7096 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 48 | 7 | 142.2515 | R | 30.3319 / 31.9889 | 0.0000 |
| batch2/6 | baseline | 49 | 7 | 138.5240 | R | 30.7159 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 53 | 7 | 138.4970 | R | 30.6517 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 55 | 7 | 138.4970 | R | 30.6518 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 56 | 6 | 98.5790 | R | 21.7527 / 21.1334 | 0.0000 |
| batch2/6 | baseline | 57 | 7 | 138.4975 | R | 30.6478 / 0.0000 | 0.0000 |
| batch2/6 | baseline | 62 | 6 | 98.5365 | R | 21.6837 / 21.2381 | 0.0000 |
| batch5/2 | sat_bidir64 | 34 | 0 | 49.9215 | R | 0.0000 / 22.8419 | 0.0000 |

A transit interruption means at least one hand was in transit at one boundary and neither remained in transit at the next, without a recorded delivery. This locates a 40 ms interval. A second probe searches those 80 substeps for the first loss per carton and archives pad and deck loads. An interruption followed by recovery within one period can go unnoticed. The last matched sample ends at first termination or command exhaustion. Missing deliveries refer to the CPU carton IDs at that step. A seated carton with missing delivery history still fails, even at a small pose error. The recorded flags cannot identify the exact substep or collision responsible.

### Contact numerics

The instrumented comparison also counts contacts and solver iterations over each of the 80 integration substeps, excluding the observation forward. All emitted rows count toward total contacts. Zero normals count only constrained rows, with positive normal force reported separately. The iteration mean covers all integration steps across all worlds. The last two columns give all double-precision separating-axis frame completions and the subset involving large hulls. These counts include observation forwards and exclude warm-up. The native solver has no such completion. A numerical contact defect may occur without a device fault. Linking any one instance to an interrupted grip requires a separate frozen-pose check.

| Run | Preset | Iterations/step | Contact rows | Peak contacts | Peak constraints | Zero normals | Loaded zeros | Peak anomalous N | Completions | Large hulls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| batch2/1 | baseline | 2.02 | 3,065,650,489 | 183 | 607 | 8,237 | 8,237 | 21.1468 | — | — |
| batch2/2 | hulls | 2.01 | 3,063,987,320 | 183 | 607 | 0 | 0 | 0.0000 | 31 | 0 |
| batch2/3 | hulls64 | 2.06 | 3,065,334,491 | 184 | 610 | 0 | 0 | 0.0000 | 24 | 1 |
| batch2/4 | hulls64 | 2.02 | 3,065,859,153 | 183 | 607 | 0 | 0 | 0.0000 | 29 | 1 |
| batch2/5 | hulls | 2.02 | 3,064,804,723 | 184 | 610 | 0 | 0 | 0.0000 | 35 | 0 |
| batch2/6 | baseline | 2.02 | 3,064,066,520 | 183 | 607 | 10,408 | 10,408 | 20.6353 | — | — |
| batch3/1 | convex | 2.02 | 3,065,192,813 | 184 | 610 | 0 | 0 | 0.0000 | 21 | 0 |
| batch3/2 | convex64 | 2.07 | 3,065,086,903 | 184 | 610 | 0 | 0 | 0.0000 | 21 | 0 |
| batch3/3 | cohort64 | 2.02 | 3,065,156,309 | 184 | 610 | 0 | 0 | 0.0000 | 22 | 0 |
| batch3/4 | cohort64 | 2.06 | 3,065,111,029 | 183 | 607 | 0 | 0 | 0.0000 | 18 | 0 |
| batch3/5 | convex64 | 2.01 | 3,065,009,019 | 184 | 610 | 0 | 0 | 0.0000 | 21 | 0 |
| batch3/6 | convex | 2.01 | 3,065,325,897 | 183 | 607 | 0 | 0 | 0.0000 | 28 | 0 |
| batch4/1 | checked | 2.06 | 3,064,863,490 | 184 | 610 | 0 | 0 | 0.0000 | 35 | 0 |
| batch4/2 | checked64 | 2.02 | 3,064,729,988 | 185 | 613 | 0 | 0 | 0.0000 | 33 | 0 |
| batch4/3 | grouped | 2.01 | 3,066,266,300 | 184 | 610 | 0 | 0 | 0.0000 | 23 | 0 |
| batch4/4 | grouped | 2.01 | 3,064,559,612 | 185 | 613 | 0 | 0 | 0.0000 | 34 | 1 |
| batch4/5 | checked64 | 2.01 | 3,064,338,386 | 184 | 610 | 0 | 0 | 0.0000 | 29 | 0 |
| batch4/6 | checked | 2.02 | 3,064,162,395 | 185 | 613 | 0 | 0 | 0.0000 | 34 | 0 |
| batch5/1 | sat_bidir | 2.01 | 3,065,246,015 | 183 | 607 | 0 | 0 | 0.0000 | 29 | 0 |
| batch5/2 | sat_bidir64 | 2.01 | 3,065,187,736 | 184 | 610 | 0 | 0 | 0.0000 | 29 | 1 |
| batch5/3 | sat_bidir_grouped | 2.02 | 3,063,971,061 | 185 | 613 | 0 | 0 | 0.0000 | 33 | 0 |
| batch5/4 | sat_bidir_grouped | 2.01 | 3,064,805,035 | 184 | 610 | 0 | 0 | 0.0000 | 20 | 0 |
| batch5/5 | sat_bidir64 | 2.01 | 3,065,229,859 | 185 | 613 | 0 | 0 | 0.0000 | 35 | 0 |
| batch5/6 | sat_bidir | 2.06 | 3,064,321,889 | 183 | 607 | 0 | 0 | 0.0000 | 21 | 0 |

These runs reuse a single initial state, material settings and two command sequences. They test parallel execution and numerical sensitivity. They cannot establish success on new layouts or hardware.

### Deck loads during withdrawal

Complete runs with `--history --support` retain the final 98 control cycles of ten summed deck normal loads at every substep. Recompute the support flag from the original double-precision sums, then check each previously eligible carton. All 80 readings in the cycle must strictly exceed 45% of carton weight, or 3.70818 N. Flag checks also cover reset suffixes. Losses count only the original command segment through its first termination. Each check corresponds to one carton and control cycle.

| Run | Preset | Checks | Losses | Worlds affected | Minimum at world / carton / step / tick | Minimum N | Longest violation in that step ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| batch4/1 | checked | 37612 | 0 | 0 | — | — | — |
| batch4/2 | checked64 | 37543 | 0 | 0 | — | — | — |
| batch4/3 | grouped | 37555 | 1 | 1 | 26 / 1 / 3960 / 67 | 0.0000 | 0.5 |
| batch4/4 | grouped | 37557 | 0 | 0 | — | — | — |
| batch4/5 | checked64 | 37469 | 0 | 0 | — | — | — |
| batch4/6 | checked | 37434 | 0 | 0 | — | — | — |
| batch5/1 | sat_bidir | 37551 | 0 | 0 | — | — | — |
| batch5/2 | sat_bidir64 | 37469 | 0 | 0 | — | — | — |
| batch5/3 | sat_bidir_grouped | 37449 | 0 | 0 | — | — | — |
| batch5/4 | sat_bidir_grouped | 37583 | 0 | 0 | — | — | — |
| batch5/5 | sat_bidir64 | 37495 | 0 | 0 | — | — | — |
| batch5/6 | sat_bidir | 37521 | 0 | 0 | — | — | — |
| isolate1/1 | convex_stock | 588 | 0 | 0 | — | — | — |
| isolate1/2 | convex | 588 | 0 | 0 | — | — | — |
| isolate1/3 | convex | 588 | 0 | 0 | — | — | — |
| isolate1/4 | convex_stock | 588 | 0 | 0 | — | — | — |
| isolate2/1 | checked_stock | 588 | 0 | 0 | — | — | — |
| isolate2/2 | checked | 588 | 0 | 0 | — | — | — |
| isolate2/3 | checked | 588 | 0 | 0 | — | — | — |
| isolate2/4 | checked_stock | 588 | 0 | 0 | — | — | — |
| isolate3/1 | sat_bidir_stock | 588 | 0 | 0 | — | — | — |
| isolate3/2 | sat_bidir | 588 | 0 | 0 | — | — | — |
| isolate3/3 | sat_bidir | 588 | 0 | 0 | — | — | — |
| isolate3/4 | sat_bidir_stock | 588 | 0 | 0 | — | — | — |

#### Which load losses have contact samples?

In `batch4/3`, carton 1 in world 26 fell to 0 N at tick 67 of step 3960 for 0.5 ms. The load trace and the final state at step 3977 are available. The earlier collision rows are missing. The endpoint cannot distinguish separation, a constraint unloading or a missed contact.

`batch5` and `isolate3` retain three substeps around the minimum of the first loss in each world, plus a fixed control at step 3929 for world 0 and carton 1. Simultaneous losses use the lowest carton index. Shift boundary windows inside the same control cycle. The audit sums active GPU constraints and checks all six parts at the pre-integration pose with CPU double-precision distances and independent separating axes. Its uncertainty band includes collision tolerance and a bound on displacement from pose reconstruction. With no contact points, both estimates must agree beyond the band to identify separation or overlap. The support threshold and collision margins stay fixed.

| Run | Sample | World / carton / step / tick | Chronological loads N | Active / points | Band μm | Target tick |
| --- | --- | --- | --- | --- | --- | --- |
| batch5/1 | Control | 0 / 1 / 3929 / 40 | 7.0206 · 7.0212 · 7.0215 | 2 / 2 | 1.04 | Active constraints |
| batch5/2 | Control | 0 / 1 / 3929 / 40 | 6.9710 · 6.9714 · 6.9761 | 2 / 2 | 1.02 | Active constraints |
| batch5/3 | Control | 0 / 1 / 3929 / 40 | 7.0455 · 7.0437 · 7.0426 | 2 / 2 | 1.02 | Active constraints |
| batch5/4 | Control | 0 / 1 / 3929 / 40 | 6.9867 · 6.9870 · 6.9874 | 2 / 2 | 1.09 | Active constraints |
| batch5/5 | Control | 0 / 1 / 3929 / 40 | 7.0218 · 7.0136 · 7.0146 | 2 / 2 | 1.01 | Active constraints |
| batch5/6 | Control | 0 / 1 / 3929 / 40 | 7.0405 · 7.0408 · 7.0430 | 2 / 2 | 1.08 | Active constraints |
| isolate3/1 | Control | 0 / 1 / 3929 / 40 | 6.9664 · 6.9668 · 6.9661 | 2 / 2 | 1.04 | Active constraints |
| isolate3/2 | Control | 0 / 1 / 3929 / 40 | 7.0137 · 7.0086 · 7.0087 | 2 / 2 | 1.18 | Active constraints |
| isolate3/3 | Control | 0 / 1 / 3929 / 40 | 6.8425 · 6.8430 · 6.8433 | 2 / 2 | 1.17 | Active constraints |
| isolate3/4 | Control | 0 / 1 / 3929 / 40 | 7.0331 · 7.0423 · 7.0380 | 2 / 2 | 1.10 | Active constraints |

#### Carton body against the deck

[An isolated test](stone/gpu/verify_deck.py) reconstructs 80 pre-step poses from the **last period** of world 26 in `batch4/3`, applies 131,072 nearby translation and rotation perturbations with seed 107, and calls MJWarp box-box detection in both argument orders. Check all 15 candidate axes in float64. With zero margin, positive edge candidates cannot activate constraints. Count a hit only when minimum distance is negative. Show all sign disagreements, including those within 1 μm. Reject any disagreement outside this band. This tests narrow phase for two boxes only. Broad phase, five other hulls and the force solve are outside this test.

| Device | First geom | Overlap | In band | Separated | Missed | Extra | Deepest miss μm | Farthest extra μm | Max hit depth error μm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu | deck | 63944 | 42486 | 24722 | 158 | 2766 | 0.1713 | 0.0267 | 0.1547 |
| cpu | box1 | 63944 | 42486 | 24722 | 193 | 2495 | 0.1941 | 0.0331 | 0.1157 |
| cuda:0 | deck | 63944 | 42486 | 24722 | 175 | 1971 | 0.2393 | 0.0210 | 0.2067 |
| cuda:0 | box1 | 63944 | 42486 | 24722 | 915 | 1487 | 0.2237 | 0.0253 | 0.2728 |

### Inspecting the substeps before reset

[Window diagnostics](stone/gpu/probe_window.py) start from independent 4.1 curriculum snapshots. Read device history after scoring and before automatic reset, saving contacts, poses and loads for every incident and one predetermined control per group, world 15 at step 31 of run one. Actions continue in the original order after resets. All these runs are excluded from timing.

The [CPU audit](stone/gpu/incidents.py) independently integrates drive targets and checks the reset log and complete event selection. For each saved control cycle it recomputes 65 load classes and first violation from original contact rows at each substep, then checks forward kinematics from the pre-integration coordinates. Normal successful withdrawals also terminate. Incident classes can overlap. These new runs cannot recover missing contact histories for the earlier `scale5` or `batch3` observations.

| Group | Preset | Stage | Windows × steps | Ends | Integrity failures | Device faults | Nonfinite | Incident cycles | Checked cycles |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| insert1 | convex64 | insert | 512 × 60 | 1 | 1 | 0 | 0 | 1 | 2 |
| insert2 | cohort64 | insert | 512 × 60 | 0 | 0 | 0 | 0 | 0 | 1 |
| insert3 | convex | insert | 512 × 60 | 2 | 2 | 0 | 0 | 2 | 3 |
| insert4 | checked64 | insert | 512 × 60 | 0 | 0 | 0 | 0 | 0 | 1 |
| insert5 | grouped | insert | 512 × 60 | 0 | 0 | 0 | 0 | 0 | 1 |
| insert6 | checked | insert | 512 × 60 | 0 | 0 | 0 | 0 | 0 | 1 |
| insert7 | sat_bidir64 | insert | 512 × 60 | 0 | 0 | 0 | 0 | 0 | 1 |
| insert8 | sat_bidir_grouped | insert | 512 × 60 | 0 | 0 | 0 | 0 | 0 | 1 |
| withdraw1 | cohort64 | withdraw | 128 × 98 | 128 | 0 | 0 | 0 | 0 | 1 |
| withdraw2 | grouped | withdraw | 128 × 98 | 128 | 0 | 0 | 0 | 0 | 1 |
| withdraw3 | sat_bidir_grouped | withdraw | 128 × 98 | 128 | 0 | 0 | 0 | 0 | 1 |

| Group | Run | World | Step | Reason | First invalid tick | Depth mm | Peak contact N | Peak pad-carton N | Zero normal rows |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| insert1 | 4 | 86 | 31 | end_or_invalid | 59 | 6.889 | 29.40 | 32.28 | 0 |
| insert3 | 2 | 102 | 31 | end_or_invalid | 58 | 6.886 | 29.26 | 32.26 | 0 |
| insert3 | 4 | 45 | 31 | end_or_invalid | 58 | 6.887 | 29.30 | 32.27 | 0 |

## Reproduce

Use the same 4.1 environment. The archive audit can run without a GPU. The CPU rebuild re-integrates from commands and verifies the XML independently. The comparison checks its trajectory hash. The two positive demonstrations share a prefix and do not constitute independent physical samples.

```bash
python -c 'from stone.v41 import check_records; print(check_records())'
python -m stone.v41 --verify --out "$out/cpu"
STONE_TEST_CUDA=1 python -m unittest stone.tests.test_gpu stone.tests.test_tensor -v
python -m stone.gpu.verify_kernels --preset sat_bidir --replay-check --out "$out/kernels.json"
for config in sat_bidir symbolic sat_bidir_grouped
do
  python -m stone.gpu.verify_systems --preset "$config" --out "$out/$config-systems.json"
done
python -m stone.gpu.bench run --preset sat_bidir --balance --evaluator verify \
  --modes paced success tip bridge drop --out "$out/gpu"
python -m stone.gpu.compare --cpu "$out/cpu/_traces" --out "$out/errors.json" \
  "$out/gpu/"{paced,success,tip,bridge,drop}
python -m stone.gpu.intervene --preset sat_bidir --out "$out/controls.json"
python -m stone.gpu.verify_frames --out "$out/frames.json"
python -m stone.gpu.verify_frames --grazing --out "$out/grazing.json"
python -m stone.gpu.verify_frames --hulls --out "$out/hulls.json"
python -m stone.gpu.transfer --preset hulls --stage folded --stop 364 --worlds 64 --repeats 4 --out "$out/transfer"
python -m stone.gpu.transfer --preset hulls64 --stage folded --stop 364 --worlds 64 --repeats 4 --out "$out/transfer-batch"
python -m stone.gpu.verify_exploration --preset sat_bidir_grouped --out "$out/exploration.json"
for config in sat_bidir sat_bidir_grouped
do
  python -m stone.gpu.replay_grips --groups batch2 --preset "$config" --controls --out "$out/replay-$config.json"
done
python -m stone.gpu.handoff --tensor --presets sat_bidir_grouped --worlds 64 --repeats 6 --out "$out/grip-current.json"
python -m stone.gpu.handoff --presets sat_bidir sat_bidir_grouped --worlds 4 --repeats 5 --out "$out/handoff.json"
python -m stone.gpu.bench run --preset sat_bidir --evaluator window --modes paced --out "$out/speed"
python -m stone.gpu.verify_tensor --preset sat_bidir --out "$out/tensor"
python -m stone.gpu.verify_batch --preset sat_bidir --out "$out/mixed.json"
python -m stone.gpu.train_speed --preset sat_bidir --repeats 2 --out "$out/train"
python -m stone.gpu.train_speed --realtime --preset sat_bidir --repeats 2 --out "$out/clock"
python -m stone.gpu.verify_sweep --full-sat --compare-screen --device cpu --out "$out/sweep-cpu"
python -m stone.gpu.verify_sweep --full-sat --compare-screen --device cuda:0 --out "$out/sweep-cuda"
python -m stone.gpu.verify_faults --group learn10 --preset sat_bidir_grouped --out "$out/fault-replay.json"
python -m stone.gpu.train_speed --pair --preset sat_bidir --repeats 2 --out "$out/paired-rl"
python -m stone.gpu.batch_speed --history --support --worlds 1 --presets sat_bidir_stock sat_bidir --repeats 2 --out "$out/linear"
for config in sat_bidir64 sat_bidir_grouped sat_bidir
do
  python -m stone.gpu.verify_depth --preset "$config" --out "$out/$config-depth.json"
  python -m stone.gpu.probe_window --preset "$config" --worlds 128 --stage insert --steps 60 --repeats 4 --out "$out/$config-insert"
  python -m stone.gpu.incidents --root "$out/$config-insert" --out "$out/$config-insert.json"
done
python -m stone.gpu.probe_window --preset sat_bidir_grouped --worlds 64 --stage withdraw --steps 98 --repeats 2 --out "$out/withdraw"
python -m stone.gpu.incidents --root "$out/withdraw" --out "$out/withdraw.json"
python -m stone.gpu.verify_kernels --preset sat_bidir64 --replay-check --out "$out/threads.json"
python -m stone.gpu.verify_kernels --preset sat_bidir_grouped --replay-check --out "$out/batch-kernels.json"
python -m stone.gpu.verify_batch --preset sat_bidir_grouped --out "$out/batch-mixed.json"
python -m stone.gpu.handoff --presets sat_bidir_grouped --worlds 4 --repeats 5 --out "$out/batch-handoff.json"
python -m stone.gpu.scale --presets resolved batch8 batch16 batch32 batch64 --counts 16 64 --stages pick2 insert --levels tensor --steps 10 --repeats 1 --out "$out/screen"
for seed in 204 205 206
do
  python -m stone.gpu.learn --preset sat_bidir_grouped --seed "$seed" --updates 25 --capture-faults --out "$out/learn$seed"
done
for config in checked checked64 grouped precise precise64 precise_grouped sat sat64 sat_grouped sat_bidir sat_bidir64 sat_bidir_grouped
do
  python -m stone.gpu.verify_depth --preset "$config" --out "$out/$config-depth.json"
done
python -m stone.gpu.scale --presets sat_bidir sat_bidir64 sat_bidir_grouped --counts 16 64 128 --stages pick2 insert --levels tensor --steps 60 --repeats 2 --out "$out/scale-wide"
python -m stone.gpu.batch_speed --history --support --worlds 64 --presets sat_bidir sat_bidir64 sat_bidir_grouped --repeats 2 --out "$out/batched"
python -m stone.gpu.batch_speed --history --support --worlds 1 --presets convex_stock convex --repeats 2 --out "$out/linear-legacy"
python -m stone.gpu.batch_speed --history --worlds 64 --presets convex convex64 cohort64 --repeats 2 --out "$out/batched-legacy-history"
python -m stone.gpu.batch_speed --worlds 64 --presets resolved batch64 --repeats 2 --out "$out/legacy-batched"
python -m stone.gpu.batch_speed --history --worlds 64 --presets baseline hulls hulls64 --repeats 2 --out "$out/batched-history"
python -m stone.gpu.scale --presets resolved --counts 1 4 16 32 64 --stages pick2 --levels device gym tensor --steps 40 --repeats 2 --out "$out/scale-pick"
python -m stone.gpu.scale --presets baseline resolved --counts 1 4 16 \
  --stages draw insert --levels device gym tensor --steps 40 --repeats 2 --out "$out/scale"
```

To render the nine synchronized clips after both full replays pass, install Noto Sans CJK and `python -m pip install imageio-ffmpeg==0.8.2`. Run `MUJOCO_GL=egl python -m stone.gpu.movie --cpu "$out/cpu/_traces" --gpu "$out/gpu" --out "$out/cpu-cuda.mp4"`. The companion CSV maps every frame to its step, task time and maximum position error. Offline rendering only reads logged states.

Only online profiling and paired search need the separate hybrid-solver checkout. For an existing checkout use the scripts directory at the pinned revision. The adapter compares action bytes, initial state, scene and step count. NVML samples about every 0.5 s. Exclusive means no other compute process was observed, although graphics activity may still affect clocks. The default speed criterion is mean RTF ≥ 0.8 over a full episode. Inspect the raw decision for a missed target, shared GPU, task failure or integrity failure. Search exit code 1 means that no candidate qualified. A replay exit code of 1 means at least one requested trajectory failed its checks. `batch_speed` writes every repetition and then returns 1 if any world failed. Each `result.json` distinguishes unsuccessful task outcomes from device errors.

```bash
git clone https://github.com/SamdianJ/hybrid-solver.git "$out/hybrid"
git -C "$out/hybrid" checkout --detach 125d9f6ea7836dba9513bca2142c70842bf14488
export PYTHONPATH="$out/hybrid/skills/rigid-scene-optimize/scripts${PYTHONPATH:+:$PYTHONPATH}"
python -m stone.gpu.bench profile --reference-mode success --evaluator reference --out "$out/profile"
python -m stone.gpu.bench search --reference-mode paced --evaluator window \
  --only symbolic --repeats 2 --out "$out/search"
```

## Evidence boundaries

- [4.1 records](stone/reports/gusset41/verified.json) include observations, rewards, curriculum states and independent XML checks. The [3.17 archive](stone/reports/gusset/dataset/manifest.json) remains intact. The original protocol names the dependency file as it was at publication. For that protocol use the byte-identical [requirements-3.17.txt](requirements-3.17.txt).
- The five CPU demonstrations match all 15,302 float32 observation and reward transitions. Independent XML integration had zero peak position and velocity discrepancy. The original 3,504 drop commands left the carton in flight on 4.1. One additional zero increment holds the final servo target for 40 ms until it crosses the table boundary. There is no ground-impact claim. The tip and bridge episodes are recoverable demonstration cuts.
- On the same 64 held-out CPU openings the frozen policy succeeded 59 times, versus 40 for fixed actions and 6 for random actions. Non-pad load on seed 7215 increased from 57.17 N to 74.71 N, triggering the original 60 N rejection. This evaluates the opening subtask only.
- Position RMS in mm uses 3D displacement norms across sampled times and eleven origins, the tray root and ten cartons. Carry RMS takes its mask from the reference carton centers more than 60 mm above their initial height. Linear momentum closure subtracts gravity and GPU contact impulse from the momentum change for each free tree over 40 ms and divides by the duration. CPU double precision is used for kinematics only.
- Check float32 contact ordering, real gripper control, crease response, friction, load and the first handoff before transfer. Repeatability, scoring agreement and action interventions test simulation mechanisms. Missing physical measurements limit material calibration and real-world validation. No full-task policy convergence claim is made.

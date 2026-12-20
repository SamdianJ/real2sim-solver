# C10 · Stone bimanual packing environment

[中文](README.zh.md) · [Technical report](../../cases/C10/REPORT.en.md) · [Case schema](../../cases/C10/case.en.schema.json) · [4.1 protocol](../../evidence/stone/protocol-4.1.json) · [3.17 protocol](../../evidence/stone/protocol.json) · [Reruns](../../evidence/stone/reproduction.json)

Two grippers draw a folded tray, erect its walls, place five cartons, widen a gap, insert the last carton and withdraw. A controller produces the six-carton references. The learned policy covers opening only.

[Full reference](../../evidence/video/C10.mp4) · [Corner comparison](../../evidence/stone/corner.mp4) · [Tip](../../evidence/stone/tip.mp4) · [Bridge](../../evidence/stone/bridge.mp4) · [Drop](../../evidence/stone/drop.mp4)

[4.1 CPU and CUDA playback](../../evidence/stone/cpu-cuda.mp4) · [Frame times and position errors](../../evidence/stone/cpu-cuda.csv)

## Setup and quick check

**Current runner**　See [MuJoCo 4.1 and Newton / MJWarp](GPU.md) for single and batched execution, validation and benchmark limits. CPU and GPU share the 4.1 command streams. To reproduce the original case report use CPython 3.14.8 with [requirements-3.17.txt](requirements-3.17.txt) in a separate environment.

Install [requirements-gpu.txt](requirements-gpu.txt) for CUDA. [TensorEnv](stone/gpu/tensor.py) takes Warp arrays and keeps actions, dynamics, observations, rewards, termination and same-step resets on the GPU. Gymnasium supports NumPy arrays, host scoring and explicit masked resets. The default is `sat_bidir`. For larger batches, `TensorEnv(64, settings="sat_bidir_grouped")` groups collision work by geometry pair and schedules elimination using the current constraints. With the CUDA dependencies installed, run `python -m stone.gpu.learn --out "$(mktemp -d)/learn"` here for a 32-world policy update example with an independent numerical check.

Start at the repository root. Tested on Linux x86-64 with CPython 3.12.3, MuJoCo 4.1.0 and Gymnasium 1.4.0. Run these commands in one shell. Importing the local `stone` package registers the environments. Use a separate environment from the catalog builder.

```sh
cd runners/stone
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 LP_NUM_THREADS=1
python -m stone.paper_quickstart
```

Proprioception-only replay needs no rendering. Vision, opening training and the full unit suite require an OpenGL backend. The example uses EGL on headless Linux. Use a locally supported backend on a desktop. The quick check verifies action hashes, initial steps and 23 stage snapshots.

```sh
export MUJOCO_GL=egl
python -m stone.paper_quickstart --vision
python -m unittest discover -s stone/tests -v
```

## Gymnasium interfaces

| Environment ID | Use and inputs |
| --- | --- |
| `StonePackingGusset-v0` | Fixed 0.5 ms steps. Default 54-dimensional proprioception. `images=True` adds head and two wrist RGB images at 256 × 256 by default. |
| `StonePackingGussetStage-v0` | Restore a stage state and audit history only at reset. Optional `budget` sets a local truncation. |
| `StonePackingGussetAdaptive-v0` | Diagnostic global step refinement to 0.25 ms on fast motion, keeping control at 25 Hz. |
| `StonePackingGussetState-v0` | 835 privileged values for diagnostics or teachers. |
| `StonePackingGussetGPU-v0` | 54 proprioceptive values, 14 increments, CUDA integration, optional fixed stage. With `render_mode="rgb_array"`, call `env.render()` to inspect live poses. Observations remain proprioceptive. Requires [GPU dependencies](requirements-gpu.txt). |
| `StonePaperOpening-v0` | After scripted approach, two four-way decisions use 34 values from wrist images, wrenches, stage and previous depth. |

```python
import gymnasium as gym
import stone
from stone.paper_gym import episode

with gym.make("StonePackingGusset-v0") as env:
    obs, info = env.reset(seed=0)
    assert obs["proprio"].shape == (54,)
    _, _, actions, transitions = episode("success")
    obs, reward, terminated, truncated, info = env.step(actions[0])
    assert env.observation_space.contains(obs) and info["integrity"]

with gym.make("StonePackingGussetStage-v0",
              stages=("unfold", "insert", "recover_tip"), budget=200) as env:
    obs, info = env.reset(seed=0, options={"stage": "insert"})
    print(info["prefix_steps"])
```

The first five environments take 14 `float32` increments in [−1,1]. Each wrist uses `dx, dy, dz, dyaw, dpitch, dgap, droll`, left first. Each axis is limited to 26 mm translation, 0.084 rad rotation or 5.6 mm gap change per command. Zero increments hold servo targets. Each 40 ms interval contains 80 nominal physics steps.

Proprioception concatenates 14 joint positions, 14 velocities, 14 control targets and two local six-axis wrist wrenches. See the [dataset manifest](stone/reports/gusset/dataset/manifest.json) for order. Train from observations only. Reserve `info`, privileged state, labels and seed for evaluation. The dense reward uses progress differences and action cost. On the CPU sensor interface pass `reward_mode="sparse"` for binary success. Full success requires tray draw, hands-free opening, six load transfers and 0.8 s of stability after withdrawal. Timeout is 200 s.

## Five references and four command interventions

Check all 15,302 transitions for 4.1 including observations, rewards, validity, termination and truncation. Full integration and the independent XML load audit take longer than the quick check. Adjust workers to available CPUs. The following runs use the ignored `work/C10` folder. Choose a fresh directory per run.

```sh
out=../../work/C10
python -m stone.paper_gym success paced tip bridge drop --workers 5 --out "$out/gym"
for mode in success paced tip bridge drop
do
  python -m stone.reproduce "$mode" --out "$out/$mode" --balance
done
python -m stone.reproduce tip --treatment without_xy --out "$out/without_xy"
python -m stone.reproduce bridge --treatment vertical_pick --out "$out/vertical_pick"
python -m stone.reproduce drop --treatment pitch_0pct --out "$out/pitch_0pct"
python -m stone.reproduce success --treatment no_straightening --out "$out/no_straightening"
```

| Trace | Steps | Use and verdict |
| --- | --- | --- |
| success | 3977 | Six accepted cartons. Removing straightening leaves 4. |
| paced | 3977 | Grasp timing fit sharing the first 990 steps with success. Exclude from holdout tests. |
| tip | 1311 | Carton 0 tips at the rim onto the left hand. Removing horizontal push prevents that event. |
| bridge | 2532 | Carton 6 bridges the table and rim without lift. A vertical pick prevents bridging. |
| drop | 3505 | Carton 7 loses contact and exits the table. Suppressing pitch at a commanded 71 mm gap preserves contact. |

[4.1 observations, rewards, stage starts and impulse checks](stone/reports/gusset41/verified.json) were regenerated from the archived actions. The 15,301 original transitions remain available under 3.17. On 4.1 the falling carton is still airborne after the original 3,504 commands. One zero increment holds the servo targets until the table exit is detected. For a fresh rebuild run `python -m stone.v41 --verify --out "$out/rebuilt"`.

`episode_end` marks a file boundary. The last steps of tip and bridge have `demonstration_cut=True` with both `terminated=False` and `truncated=False`. Retain the next observation for bootstrapping and reset between traces. Drop terminates at `off_table` before landing. Use only positive references for successful imitation. Stage starts share history with the references and require separate evaluation.

The [primary dataset](stone/reports/gusset/dataset/manifest.json) and [timing fit](stone/reports/gusset/paced/manifest.json) have separate `actions.npz` and `transitions.npz`. Checkpoints are for curriculum training. Full reruns do not load archived object states. Inspect `comparison.json` for reset, model, trajectory bytes, events and applied forces. See `balance.json` for impulse closure in a separate XML integration. Floating-point, compression or graphics differences across platforms warrant checking the first divergence and physical readings.

## Training and held-out evaluation

Refit from the archived training data or recollect from simulated resets. Use separate output folders. The decisions choose engagement depth and arc length. Early terminal transitions do not bootstrap.

```sh
out=../../work/C10
mkdir -p "$out/refit"
cp stone/reports/gusset/opening/train.jsonl "$out/refit/"
python -m stone.train_opening train --out "$out/refit"
python -m stone.train_opening evaluate --out "$out/refit" --count 64 --workers 4
python -m stone.train_opening all --out "$out/new" --count 64 --workers 4
```

The original 3.17 [opening baseline](stone/reports/gusset/opening/metrics.json) uses finite-horizon fitted Q iteration. Training covers 16 action pairs per seed at 1200–1263, yielding 1,024 records. On 7200–7263 the learned, best fixed and random policies achieve 60, 40 and 6 successes, with 4, 20 and 25 rejections. Each denominator is 64. The empty tray must remain open for at least 0.5 s after release. Score the full-task reference controller separately.

The same frozen policy scored 59/64 on the [4.1 rerun](stone/reports/gusset41/opening/metrics.json). Fixed and random policies scored 40/64 and 6/64. Only seed 7215 changed verdict. Non-pad load reached 74.71 N above the 60 N bound.

## Physics diagnostics and limits

```sh
out=../../work/C10
python -m stone.paper_mechanics --workers 4 --out "$out/mechanics"
python -m stone.reproduce success --hold-s 30 --out "$out/dwell"
python -m stone.reproduce tip --dt-ms 0.25 --out "$out/refine"
```

Timestep and dwell studies run after nominal replay. Check `same_mechanism`, `info.integrity` and `retained_success` under `sensitivity`. Extended dwell delays terminal scoring and checks continuous stability. Coarse timesteps can fail integrity. Never use a rejected trace as a physical failure example.

The [model](stone/scenes/gusset/full.xml) uses a movable rigid deck, passive creases, diagonal gussets, faceted long walls and compliant carton sides. Candidate 2F-85 gripper meshes retain [provenance and hashes](stone/assets/robotiq_2f85/provenance.json) and the [ROS-Industrial license](stone/assets/robotiq_2f85/LICENSE). White arms in the film are illustrative. CPU uses native MuJoCo. The optional block solve applies only to this scene’s CUDA graph.

The [evidence manifest](../../evidence/stone/files.json) binds public inputs, models, readings and videos. Source recordings remain private. Only [aggregate image diagnostics](../../evidence/stone/image-priors.json) are shared. The old and current simulations use different commands, with the corner comparison matched on short-end angle. The final silhouette still falls outside held-out image measurements. Material tests and expert sign-off remain outstanding.

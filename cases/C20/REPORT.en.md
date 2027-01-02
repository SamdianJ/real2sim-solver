# C20 · Wrapped parcel extraction

Technical report v1.0.0 · [中文](REPORT.zh.md) · [JSON Schema](case.en.schema.json) · [Case record](case.en.json) · [Catalog](../../README.md)

## Finding and scope

**Targeted checks**　Median control intervals per second were 398.2 for the headless build and 375.4 with visual assets.

**Key evidence**　The hand is inside by F1998. The package clears the rim near F2030, moves forward by F2063 and is released near F2117.

**Current limitation**　Cell relief is decorative. Gas flow, popping, membrane folding, tearing and carton flexure are omitted. The model cannot predict damage. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**First measurement**　Measure quasi-static compression loops and displacement after release.

> Physical validation inconclusive, real samples 0, RL not_tested.

## 1 Task

Reach into an open carton, grasp the pink wrapped item, clear the front wall and place it on the mat towards the operator.

**Initial conditions**　The box and open flaps are fixed. The package rests freely on the tray and the right tool starts outside.

**Boundary and actuation**　Two sprung side shells approximate the package. The payload has six free coordinates. The left-hand brace is replaced by a fixed carton. Only force-limited Cartesian axes and coupled jaws receive position commands. Workpiece initialization is confined to reset. Full-arm reach and physical force control are unverified.

![Archived simulation keyframes](../../evidence/video/C20.jpg)

[Video source](../../evidence/video/C20.mp4) · [Frame clock](../../evidence/video/C20.csv) · 7.23333 s · 30 fps · Included video

Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming.

[Chinese stage subtitles](../../evidence/video/C20.zh.vtt) · [English stage subtitles](../../evidence/video/C20.en.vtt)

## 2 Entities and state

| Entity and state | Class | Standardization, drawings, material and unknowns |
| --- | --- | --- |
| **Payload**<br>Free pose and lowest corner | Rigid | **Model**　98 × 54 × 64 mm equivalent solid, 94 g Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid core with a circular visual top<br>**Open**　Physical jar dimensions and slip inside the wrap |
| **Equivalent wrap sides**<br>One passive slide per side, positive inward | Articulated rigid | **Model**　Each side is 12 mm thick and 9 g with 7 mm nominal compression travel Image outlines from the head camera with assumed metric scale.<br>**Physics**　Linear stiffness and viscous damping<br>**Open**　Hysteresis, folds and individual cell rupture |
| **Tray, walls and four flaps**<br>Fixed collision surfaces and clearance | Rigid | **Model**　Front wall centred at y = −78 mm, rim height 96 mm Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid flaps and walls<br>**Open**　Flap bending under load |
| **YAM 4310 gripper**<br>Three stage axes and two coupled sliding jaws per tool with separate fingertip touch. | Articulated rigid | **Model**　Half-opening 0–47.5 mm. Stage effort 78 N per axis and finger effort 16 N each. I2RT STL and inertia with piecewise bare-jaw boxes. Sensor volumes have no collision geometry.<br>**Physics**　Rigid jaws and bounded servos.<br>**Open**　Full-arm reach and physical force control are unverified. |
| **Mat**<br>Fixed at z = 0 | Rigid | **Model**　Friction coefficient 0.70 Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid unilateral support<br>**Open**　Real mat restitution |

## 3 Physics and response

**Action, loads and response**　Normal loading compresses the passive slides. Friction transmits upward force to the core. The item clears the rim and transfers its weight to the mat as the sides recover.

**Model**　Native MuJoCo 4.1.0, implicitfast integration, Newton solver and elliptic friction cone. Scene and telemetry code. Solver unchanged.

**Omitted effects**　Cell relief is decorative. Gas flow, popping, membrane folding, tearing and carton flexure are omitted. The model cannot predict damage.

### Proposed solver work

| Layer | Target | Proposed change | Regression check |
| --- | --- | --- | --- |
| Model and stepper | Wrapped parcel extraction | Scene and telemetry code. Solver unchanged. | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Visual assets | Dynamic parity with and without visual details | Add massless collision-free decoration. | Replay reference and disconnection with coordinate differences within 1e-6. |

## 4 Interaction stages and forces

| Stage and source clock | Command | Interaction force | Expected response and readout |
| --- | --- | --- | --- |
| **Reach into the carton**<br>0–1.4 s | Enter with open jaws | Tray reaction upward | Package stays seated<br>Tray reaction |
| **Compress the wrap**<br>1.4–2.56667 s | Squeeze both sides | Inward pressure along Y | Both shells compress<br>Slide positions and grip load |
| **Lift past the rim**<br>2.56667–3.5 s | Raise the package | Friction acts upward | Core clears the tray<br>Bottom height and vertical force |
| **Cross the front wall**<br>3.5–4.5 s | Move toward negative Y | Grip counters inertia | Parcel clears the wall<br>Lowest point at crossing |
| **Set down and release**<br>4.5–7.2 s | Lower and open | Weight transfers to mat | Shells recover at rest<br>Support, compression and drift |

## 5 Calibration and rejection

| Parameter and units | Prior and response | Video constraint | Additional excitation | Reject if |
| --- | --- | --- | --- | --- |
| **Effective side stiffness**<br>N/m | Engineering assumption 960 N/m, no physical identification.<br>Grip compression and support | Hand occlusion confounds indentation and stiffness. | Measure quasi-static compression loops and displacement after release. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Slide damping**<br>N s/m | Engineering assumption 2.7 N s/m, no physical identification.<br>Recovery after release | Short return transients are unresolved at 30 Hz. | Vary loading speed and track for one second after removal. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Core mass**<br>kg | Engineering assumption 0.094 kg, no physical identification.<br>Load during lifting | Mass is confounded with grip margin. | Weigh the unwrapped object and measure its centre of mass. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Jaw sliding friction**<br>1 | Engineering assumption 1.2 1, no physical identification.<br>Limits transferable shear at a given normal load. | Slip is visible. Normal force and friction remain confounded. | Apply three controlled normal loads and record shear force at first slip. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |

### Proposed acquisition channels

Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks.

| Signal | Unit | Min Hz | Instrument | Sign and definition |
| --- | --- | --- | --- | --- |
| Glove counts<br>`glove` | count | 30 | Synchronized gloves | Sum 4×4 channels per digit. Larger values indicate stronger relative activity. |
| Target normal load<br>`normal` | N | 1200 | mj_contactForce | Sum by digit and target, positive under compression. |
| Fingertip load<br>`touch` | N | 1200 | MuJoCo touch | Normal loads inside distal sensor sites, including other objects. |
| Total compression<br>`wrap_crush` | mm | 1200 | MuJoCo state. Proposed validation uses encoders or tracked markers. | Sum inward shell-slide displacements and multiply by 1000 |
| Vertical support<br>`support` | N | 1200 | mj_contactForce | Rotate each force into world coordinates, upward positive on the target. |

## 6 Acceptance criteria

### 6.1 Task feasibility

Require opposed loads above 0.025 N for 80 ms, at least 0.5 mm summed compression and over 3 mm bottom clearance when crossing the wall. Goal error cannot exceed 35 mm. The final 0.2 s must have mat support, release, drift below 5 mm and residual compression under 0.5 mm. Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed.

### 6.2 Physical VVUQ and dynamics

| Dimension | Check |
| --- | --- |
| Verification | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Validation | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| Uncertainty Quantification | Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound. |
| Dynamics | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 3.893 N with maximum overlap 0.222 mm. Maximum fitted event error was 2.62 frames. Glove and simulation contact-window F1 was 0.931, a timing diagnostic only. |

### 6.3 Shortcut detection

| Potential shortcut | Independent check |
| --- | --- |
| Rewrite workpiece state or apply external forces | Check actuator ownership, absence of welds or mocap and zero external and target drives. |
| Credit contact with any surface | Attribute contact pairs and disconnect the tool from the target. |
| Declare success from the final frame alone | Audit intermediate events, retain failure controls and keep invalid episodes. |

### 6.4 Calibration basis and expert review

There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

### 6.5 Success and failure mechanisms

**Success**　Normal loading compresses the passive slides. Friction transmits upward force to the core. The item clears the rim and transfers its weight to the mat as the sides recover.

**Failure**　A missed pinch leaves the package inside. Unstable placement, retained tool contact or residual compression also fail.

**Counterfactual**　Hold a 47.5 mm half-gap and check bilateral loading by F2025.

### 6.6 RL effectiveness

**Status**　This release evaluates scripted single-world playback only. No training configuration or policy is submitted or assessed.

**Observations**　Records joint positions, velocities, commands, fingertip touch and contact pairs. Object state is reserved for offline checks.

**Actions**　At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only.

**Reward and constraints**　No reward function. Loads, motion, intermediate events and terminal state determine the verdict.

**Evaluation**　Fixed-input reference, disconnected-contact and off-target replays only. No held-out policy or baseline evaluation in this release.

## Engine coverage and implemented changes

| Engine and components | Evidence and scope | Outcome | Local changes and limits | Sources |
| --- | --- | --- | --- | --- |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · Newton · elliptic · native touch | Task archive<br>Reach into an open carton, grasp the pink wrapped item, clear the front wall and place it on the mat towards the operator. Two sprung side shells approximate the package. The payload has six free coordinates. The left-hand brace is replaced by a fixed carton. | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 3.893 N with maximum overlap 0.222 mm. | Scene and telemetry code. Solver unchanged. | [Detailed scene](../../runners/ego5/rollouts/C20/scene.xml) · [Contact and refinement](../../evidence/C20/physics.json) · [Single-world runner](../../runners/ego5/rollout.py) · [Replay guide](../../runners/ego5/README.md) |

Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol.

## Protocols and evidence

[E5-1.0](../../runners/ego5/specs/protocol.json)

| Evidence | Scope |
| --- | --- |
| [Head-camera source](../../evidence/C20/source.json) | The hand is inside by F1998. The package clears the rim near F2030, moves forward by F2063 and is released near F2117. |
| [Reference timing](../../evidence/C20/alignment.json) | Maximum fitted event error was 2.62 frames. Glove and simulation contact-window F1 was 0.931, a timing diagnostic only. |
| [Detailed scene](../../runners/ego5/rollouts/C20/scene.xml) | Scene and telemetry code. Solver unchanged. |
| [Contact and refinement](../../evidence/C20/physics.json) | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 3.893 N with maximum overlap 0.222 mm. |
| [Single-world runner](../../runners/ego5/rollout.py) | At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. |
| [Replay guide](../../runners/ego5/README.md) | Playback commands, verification steps and recorded fields. |

Physical measurements and expert approval require separate records. Method references inform test design.

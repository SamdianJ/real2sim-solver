# C18 · Clear lid transfer

Technical report v1.0.0 · [中文](REPORT.zh.md) · [JSON Schema](case.en.schema.json) · [Case record](case.en.json) · [Catalog](../../README.md)

## Finding and scope

**Targeted checks**　Median control intervals per second were 255.7 for the headless build and 243.2 with visual assets.

**Key evidence**　Both hands are at the rim at F441. The board and a separate cover are visible by F452. The right hand releases near F487.

**Current limitation**　Clear surfaces and PCB are visual cues. The convex proxy cannot verify nesting. Rim compliance, actual mass and thread torque are unknown. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**First measurement**　Weigh the cover and lift at two accelerations with a six-axis transducer.

> Physical validation inconclusive, real samples 0, RL not_tested.

## 1 Task

Start with a loose cover. Brace the sample jar with one gripper, remove the clear lid with the other and leave it on the mat to the right.

**Initial conditions**　The jar rests on the mat. The lid rests freely on its rim. Both tools start open.

**Boundary and actuation**　Jar and lid each have six free coordinates. Earlier unscrewing, threads, seals and PCB motion are excluded. Only force-limited Cartesian axes and coupled jaws receive position commands. Workpiece initialization is confined to reset. Full-arm reach and physical force control are unverified.

![Archived simulation keyframes](../../evidence/video/C18.jpg)

[Video source](../../evidence/video/C18.mp4) · [Frame clock](../../evidence/video/C18.csv) · 4.03333 s · 30 fps · Included video

Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming.

[Chinese stage subtitles](../../evidence/video/C18.zh.vtt) · [English stage subtitles](../../evidence/video/C18.en.vtt)

## 2 Entities and state

| Entity and state | Class | Standardization, drawings, material and unknowns |
| --- | --- | --- |
| **Clear lid**<br>World pose, lower edge height and velocity | Rigid | **Model**　32-sided hull, 31 mm radius, 18 mm height, 14 g Image outlines from the head camera with assumed metric scale.<br>**Physics**　Clear rigid polymer with Coulomb rim friction<br>**Open**　Wall thickness, friction and actual inertia |
| **Sample jar**<br>Free pose and tilt | Rigid | **Model**　28 mm radius, 54 mm height, 110 g Image outlines from the head camera with assumed metric scale.<br>**Physics**　Contents lumped into rigid vessel<br>**Open**　Hand support and mass distribution |
| **Two YAM 4310 units**<br>Three stage axes and two coupled sliding jaws per tool with separate fingertip touch. | Articulated rigid | **Model**　Half-opening 0–47.5 mm. Stage effort 78 N per axis and finger effort 16 N each. I2RT STL and inertia with piecewise bare-jaw boxes. Sensor volumes have no collision geometry.<br>**Physics**　Rigid jaws and bounded servos.<br>**Open**　Full-arm reach and physical force control are unverified. |
| **Mat**<br>Fixed at z = 0 | Rigid | **Model**　Friction coefficient 0.70 Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid unilateral support<br>**Open**　Real mat restitution |

## 3 Physics and response

**Action, loads and response**　Unilateral contacts connect two free bodies and the mat. The left tool holds the jar. Right-jaw friction supports the cover before the mat takes the load.

**Model**　Native MuJoCo 4.1.0, implicitfast integration, Newton solver and elliptic friction cone. Scene and telemetry code. Solver unchanged.

**Omitted effects**　Clear surfaces and PCB are visual cues. The convex proxy cannot verify nesting. Rim compliance, actual mass and thread torque are unknown.

### Proposed solver work

| Layer | Target | Proposed change | Regression check |
| --- | --- | --- | --- |
| Model and stepper | Clear lid transfer | Scene and telemetry code. Solver unchanged. | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Visual assets | Dynamic parity with and without visual details | Add massless collision-free decoration. | Replay reference and disconnection with coordinate differences within 1e-6. |

## 4 Interaction stages and forces

| Stage and source clock | Command | Interaction force | Expected response and readout |
| --- | --- | --- | --- |
| **Approach the loose lid**<br>0–0.866667 s | Approach the rim and vessel | Gravity down, mat reaction up | Lid stays seated<br>Lid–pot contact and height |
| **Pinch the rim**<br>0.866667–1.46667 s | Close both tools | Opposed normal loads | Grip without tipping<br>Pair loads and jar tilt |
| **Lift clear**<br>1.46667–1.9 s | Raise right tool and brace the jar | Upward tangential support | Lid separates<br>Bottom clearance over rim |
| **Set down to the right**<br>1.9–2.93333 s | Move right and lower | Transfer weight to mat | Land near goal<br>Mat reaction and XY error |
| **Release and withdraw**<br>2.93333–4 s | Open and retract | Grip force decays | Released lid stays put<br>Final load and drift |

## 5 Calibration and rejection

| Parameter and units | Prior and response | Video constraint | Additional excitation | Reject if |
| --- | --- | --- | --- | --- |
| **Lid mass**<br>kg | Engineering assumption 0.014 kg, no physical identification.<br>Airborne support and impulse | Visible outline does not identify mass. | Weigh the cover and lift at two accelerations with a six-axis transducer. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Vessel and contents mass**<br>kg | Engineering assumption 0.11 kg, no physical identification.<br>Tilt under braking and table reaction | Left-hand support trades off against inertia. | Weigh the empty and loaded jar and pull laterally to incipient tilt. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Jaw sliding friction**<br>1 | Engineering assumption 1.2 1, no physical identification.<br>Limits transferable shear at a given normal load. | Slip is visible. Normal force and friction remain confounded. | Apply three controlled normal loads and record shear force at first slip. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |

### Proposed acquisition channels

Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks.

| Signal | Unit | Min Hz | Instrument | Sign and definition |
| --- | --- | --- | --- | --- |
| Glove counts<br>`glove` | count | 30 | Synchronized gloves | Sum 4×4 channels per digit. Larger values indicate stronger relative activity. |
| Target normal load<br>`normal` | N | 1200 | mj_contactForce | Sum by digit and target, positive under compression. |
| Fingertip load<br>`touch` | N | 1200 | MuJoCo touch | Normal loads inside distal sensor sites, including other objects. |
| Lid lift<br>`lid_lift` | mm | 1200 | MuJoCo state. Proposed validation uses encoders or tracked markers. | Lid centre height relative to 63 mm, upward positive |
| Vertical support<br>`support` | N | 1200 | mj_contactForce | Rotate each force into world coordinates, upward positive on the target. |

## 6 Acceptance criteria

### 6.1 Task feasibility

Require bilateral target loads above 0.025 N for 80 ms with the pot braced and under 12° tilt. Lift at least 16 mm and separate laterally by 65 mm. Land within 25 mm of the goal. Require mat support, released tools and under 4 mm drift for the last 0.2 s. Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed.

### 6.2 Physical VVUQ and dynamics

| Dimension | Check |
| --- | --- |
| Verification | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Validation | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| Uncertainty Quantification | Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound. |
| Dynamics | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 2.929 N with maximum overlap 0.223 mm. Maximum fitted event error was 3.65 frames. Glove and simulation contact-window F1 was 0.892, a timing diagnostic only. |

### 6.3 Shortcut detection

| Potential shortcut | Independent check |
| --- | --- |
| Rewrite workpiece state or apply external forces | Check actuator ownership, absence of welds or mocap and zero external and target drives. |
| Credit contact with any surface | Attribute contact pairs and disconnect the tool from the target. |
| Declare success from the final frame alone | Audit intermediate events, retain failure controls and keep invalid episodes. |

### 6.4 Calibration basis and expert review

There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

### 6.5 Success and failure mechanisms

**Success**　Unilateral contacts connect two free bodies and the mat. The left tool holds the jar. Right-jaw friction supports the cover before the mat takes the load.

**Failure**　Excess opening prevents pinching. The lid rides with the vessel or falls.

**Counterfactual**　Hold the right half-gap at 47.5 mm and check opposition by F450.

### 6.6 RL effectiveness

**Status**　This release evaluates scripted single-world playback only. No training configuration or policy is submitted or assessed.

**Observations**　Records joint positions, velocities, commands, fingertip touch and contact pairs. Object state is reserved for offline checks.

**Actions**　At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only.

**Reward and constraints**　No reward function. Loads, motion, intermediate events and terminal state determine the verdict.

**Evaluation**　Fixed-input reference, disconnected-contact and off-target replays only. No held-out policy or baseline evaluation in this release.

## Engine coverage and implemented changes

| Engine and components | Evidence and scope | Outcome | Local changes and limits | Sources |
| --- | --- | --- | --- | --- |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · Newton · elliptic · native touch | Task archive<br>Start with a loose cover. Brace the sample jar with one gripper, remove the clear lid with the other and leave it on the mat to the right. Jar and lid each have six free coordinates. Earlier unscrewing, threads, seals and PCB motion are excluded. | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 2.929 N with maximum overlap 0.223 mm. | Scene and telemetry code. Solver unchanged. | [Detailed scene](../../runners/ego5/rollouts/C18/scene.xml) · [Contact and refinement](../../evidence/C18/physics.json) · [Single-world runner](../../runners/ego5/rollout.py) · [Replay guide](../../runners/ego5/README.md) |

Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol.

## Protocols and evidence

[E5-1.0](../../runners/ego5/specs/protocol.json)

| Evidence | Scope |
| --- | --- |
| [Head-camera source](../../evidence/C18/source.json) | Both hands are at the rim at F441. The board and a separate cover are visible by F452. The right hand releases near F487. |
| [Reference timing](../../evidence/C18/alignment.json) | Maximum fitted event error was 3.65 frames. Glove and simulation contact-window F1 was 0.892, a timing diagnostic only. |
| [Detailed scene](../../runners/ego5/rollouts/C18/scene.xml) | Scene and telemetry code. Solver unchanged. |
| [Contact and refinement](../../evidence/C18/physics.json) | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 2.929 N with maximum overlap 0.223 mm. |
| [Single-world runner](../../runners/ego5/rollout.py) | At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. |
| [Replay guide](../../runners/ego5/README.md) | Playback commands, verification steps and recorded fields. |

Physical measurements and expert approval require separate records. Method references inform test design.

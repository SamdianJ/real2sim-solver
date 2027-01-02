# C21 · Four trigger cycles

Technical report v1.0.0 · [中文](REPORT.zh.md) · [JSON Schema](case.en.schema.json) · [Case record](case.en.json) · [Catalog](../../README.md)

## Finding and scope

**Targeted checks**　Median control intervals per second were 834.7 for the headless build and 699.5 with visual assets.

**Key evidence**　The trigger is occluded. Four right-index glove peaks at F484, 517, 551 and 589 coincide with middle-finger activity.

**Current limitation**　Travel is an engineering assumption. The gloves support timing alone. They do not give pump pressure or calibrated finger forces. No fluid model is used. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**First measurement**　Record torque versus angle for empty and full bottles.

> Physical validation inconclusive, real samples 0, RL not_tested.

## 1 Task

With the bottle braced, engage the trigger and let it return for four full cycles.

**Initial conditions**　The trigger is released and the tool is open wider than the head.

**Boundary and actuation**　Only squeeze and return are reproduced. A fixture replaces the supporting hand. Mist, droplets, flow and watering efficacy are outside scope. Only force-limited Cartesian axes and coupled jaws receive position commands. Workpiece initialization is confined to reset. Full-arm reach and physical force control are unverified.

![Archived simulation keyframes](../../evidence/video/C21.jpg)

[Video source](../../evidence/video/C21.mp4) · [Frame clock](../../evidence/video/C21.csv) · 5.93333 s · 30 fps · Included video

Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming.

[Chinese stage subtitles](../../evidence/video/C21.zh.vtt) · [English stage subtitles](../../evidence/video/C21.en.vtt)

## 2 Entities and state

| Entity and state | Class | Standardization, drawings, material and unknowns |
| --- | --- | --- |
| **Trigger**<br>Hinge angle, speed and return | Articulated rigid | **Model**　12 g, 194 mm pivot height, upper limit 0.44 rad Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid polymer lever with effective torsion spring<br>**Open**　Pump load, preload and actual torque |
| **Bottle and pump head**<br>Fixed vessel and pivot | Rigid | **Model**　46 mm body radius, nozzle points towards negative X Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid wall without internal liquid dynamics<br>**Open**　Support compliance and fill level |
| **YAM 4310 gripper**<br>Three stage axes and two coupled sliding jaws per tool with separate fingertip touch. | Articulated rigid | **Model**　Half-opening 0–47.5 mm. Stage effort 78 N per axis and finger effort 16 N each. I2RT STL and inertia with piecewise bare-jaw boxes. Sensor volumes have no collision geometry.<br>**Physics**　Rigid jaws and bounded servos.<br>**Open**　Full-arm reach and physical force control are unverified. |

## 3 Physics and response

**Action, loads and response**　Tool contact generates positive torque. A torsion spring and damper resist compression and restore the lever. Distinct down and return thresholds suppress double counting.

**Model**　Native MuJoCo 4.1.0, implicitfast integration, Newton solver and elliptic friction cone. Scene and telemetry code. Solver unchanged.

**Omitted effects**　Travel is an engineering assumption. The gloves support timing alone. They do not give pump pressure or calibrated finger forces. No fluid model is used.

### Proposed solver work

| Layer | Target | Proposed change | Regression check |
| --- | --- | --- | --- |
| Model and stepper | Four trigger cycles | Scene and telemetry code. Solver unchanged. | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Visual assets | Dynamic parity with and without visual details | Add massless collision-free decoration. | Replay reference and disconnection with coordinate differences within 1e-6. |

## 4 Interaction stages and forces

| Stage and source clock | Command | Interaction force | Expected response and readout |
| --- | --- | --- | --- |
| **Align at the nozzle**<br>0–1 s | Align the moving jaw | No trigger loading | Lever remains released<br>Initial angle |
| **Stroke and return 1**<br>1–2.13333 s | Squeeze and release 1 | Jaw pushes along positive X against restoring torque | Cross both thresholds and complete return 1<br>Trigger load, angle and peak frame |
| **Stroke and return 2**<br>2.13333–3.26667 s | Squeeze and release 2 | Jaw pushes along positive X against restoring torque | Cross both thresholds and complete return 2<br>Trigger load, angle and peak frame |
| **Stroke and return 3**<br>3.26667–4.46667 s | Squeeze and release 3 | Jaw pushes along positive X against restoring torque | Cross both thresholds and complete return 3<br>Trigger load, angle and peak frame |
| **Stroke and return 4**<br>4.46667–5.56667 s | Squeeze and release 4 | Jaw pushes along positive X against restoring torque | Cross both thresholds and complete return 4<br>Trigger load, angle and peak frame |
| **Hold clear**<br>5.56667–5.9 s | Open and wait | Trigger force decays | No extra cycle<br>Final angle and load |

## 5 Calibration and rejection

| Parameter and units | Prior and response | Video constraint | Additional excitation | Reject if |
| --- | --- | --- | --- | --- |
| **Return stiffness**<br>N m/rad | Engineering assumption 0.28 N m/rad, no physical identification.<br>Trigger travel and peak reaction | Spring load and pump pressure are confounded. | Record torque versus angle for empty and full bottles. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Trigger damping**<br>N m s/rad | Engineering assumption 0.008 N m s/rad, no physical identification.<br>Time to return after release | Glove unloading need not coincide with mechanical return. | Measure passive return from three initial angles at high rate. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Jaw sliding friction**<br>1 | Engineering assumption 1.2 1, no physical identification.<br>Limits transferable shear at a given normal load. | Slip is visible. Normal force and friction remain confounded. | Apply three controlled normal loads and record shear force at first slip. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |

### Proposed acquisition channels

Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks.

| Signal | Unit | Min Hz | Instrument | Sign and definition |
| --- | --- | --- | --- | --- |
| Glove counts<br>`glove` | count | 30 | Synchronized gloves | Sum 4×4 channels per digit. Larger values indicate stronger relative activity. |
| Target normal load<br>`normal` | N | 1200 | mj_contactForce | Sum by digit and target, positive under compression. |
| Fingertip load<br>`touch` | N | 1200 | MuJoCo touch | Normal loads inside distal sensor sites, including other objects. |
| Trigger angle<br>`trigger` | rad | 1200 | MuJoCo state. Proposed validation uses encoders or tracked markers. | Positive for a squeeze towards the neck |

## 6 Acceptance criteria

### 6.1 Task feasibility

Complete exactly four loaded strokes through 0.27 rad with return below 0.065 rad. Leave the trigger free of contact for 0.2 s and finish below 0.065 rad. Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed.

### 6.2 Physical VVUQ and dynamics

| Dimension | Check |
| --- | --- |
| Verification | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Validation | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| Uncertainty Quantification | Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound. |
| Dynamics | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 4.674 N with maximum overlap 0.133 mm. Maximum fitted event error was 1.50 frames. Glove and simulation contact-window F1 was 0.818, a timing diagnostic only. |

### 6.3 Shortcut detection

| Potential shortcut | Independent check |
| --- | --- |
| Rewrite workpiece state or apply external forces | Check actuator ownership, absence of welds or mocap and zero external and target drives. |
| Credit contact with any surface | Attribute contact pairs and disconnect the tool from the target. |
| Declare success from the final frame alone | Audit intermediate events, retain failure controls and keep invalid episodes. |

### 6.4 Calibration basis and expert review

There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

### 6.5 Success and failure mechanisms

**Success**　Tool contact generates positive torque. A torsion spring and damper resist compression and restore the lever. Distinct down and return thresholds suppress double counting.

**Failure**　A light tap or sustained squeeze without return does not count as a full cycle.

**Counterfactual**　Enforce at least 40 mm half-opening and check the first cycle at F506.

### 6.6 RL effectiveness

**Status**　This release evaluates scripted single-world playback only. No training configuration or policy is submitted or assessed.

**Observations**　Records joint positions, velocities, commands, fingertip touch and contact pairs. Object state is reserved for offline checks.

**Actions**　At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only.

**Reward and constraints**　No reward function. Loads, motion, intermediate events and terminal state determine the verdict.

**Evaluation**　Fixed-input reference, disconnected-contact and off-target replays only. No held-out policy or baseline evaluation in this release.

## Engine coverage and implemented changes

| Engine and components | Evidence and scope | Outcome | Local changes and limits | Sources |
| --- | --- | --- | --- | --- |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · Newton · elliptic · native touch | Task archive<br>With the bottle braced, engage the trigger and let it return for four full cycles. Only squeeze and return are reproduced. A fixture replaces the supporting hand. Mist, droplets, flow and watering efficacy are outside scope. | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 4.674 N with maximum overlap 0.133 mm. | Scene and telemetry code. Solver unchanged. | [Detailed scene](../../runners/ego5/rollouts/C21/scene.xml) · [Contact and refinement](../../evidence/C21/physics.json) · [Single-world runner](../../runners/ego5/rollout.py) · [Replay guide](../../runners/ego5/README.md) |

Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol.

## Protocols and evidence

[E5-1.0](../../runners/ego5/specs/protocol.json)

| Evidence | Scope |
| --- | --- |
| [Head-camera source](../../evidence/C21/source.json) | The trigger is occluded. Four right-index glove peaks at F484, 517, 551 and 589 coincide with middle-finger activity. |
| [Reference timing](../../evidence/C21/alignment.json) | Maximum fitted event error was 1.50 frames. Glove and simulation contact-window F1 was 0.818, a timing diagnostic only. |
| [Detailed scene](../../runners/ego5/rollouts/C21/scene.xml) | Scene and telemetry code. Solver unchanged. |
| [Contact and refinement](../../evidence/C21/physics.json) | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 4.674 N with maximum overlap 0.133 mm. |
| [Single-world runner](../../runners/ego5/rollout.py) | At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. |
| [Replay guide](../../runners/ego5/README.md) | Playback commands, verification steps and recorded fields. |

Physical measurements and expert approval require separate records. Method references inform test design.

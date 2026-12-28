# C22 · Hinged cap opening

Technical report v1.0.0 · [中文](REPORT.zh.md) · [JSON Schema](case.en.schema.json) · [Case record](case.en.json) · [Catalog](../../README.md)

## Finding and scope

**Targeted checks**　Median control intervals per second were 865.3 for the headless build and 796.5 with visual assets.

**Key evidence**　Thumb and index loads rise near F342. The lid turns around F353 and remains attached at the rear hinge by F373.

**Current limitation**　Hinge friction approximates retention. Bistable snap mechanics, physical opening torque, sealing and fatigue are unverified. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**First measurement**　Run forward and reverse full-travel torque sweeps.

> Physical validation inconclusive, real samples 0, RL not_tested.

## 1 Task

Engage beneath the front tab of a condiment bottle and leave the hinged cap open after withdrawal.

**Initial conditions**　The bottle is steady. The white lid is seated and the right jaw is clear.

**Boundary and actuation**　Only rotation about the attached hinge is modeled. The lid stays connected in the recording. No screw motion, seal rupture or dispensing. Only force-limited Cartesian axes and coupled jaws receive position commands. Workpiece initialization is confined to reset. Full-arm reach and physical force control are unverified.

![Archived simulation keyframes](../../evidence/video/C22.jpg)

[Video source](../../evidence/video/C22.mp4) · [Frame clock](../../evidence/video/C22.csv) · 4.13333 s · 30 fps · Included video

Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming.

[Chinese stage subtitles](../../evidence/video/C22.zh.vtt) · [English stage subtitles](../../evidence/video/C22.en.vtt)

## 2 Entities and state

| Entity and state | Class | Standardization, drawings, material and unknowns |
| --- | --- | --- |
| **Flip lid and tab**<br>Angle and velocity about negative X | Articulated rigid | **Model**　20 mm radius and 7 g with tab Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid polymer lid with dry hinge friction<br>**Open**　Real snap fit and hysteresis |
| **Bottle and seat**<br>Fixed seat and hinge pivot | Rigid | **Model**　Pivot at y = 20 mm, height 189 mm Image outlines from the head camera with assumed metric scale.<br>**Physics**　Rigid support<br>**Open**　Hand support, neck compliance and sealing load |
| **YAM 4310 gripper**<br>Three stage axes and two coupled sliding jaws per tool with separate fingertip touch. | Articulated rigid | **Model**　Half-opening 0–47.5 mm. Stage effort 78 N per axis and finger effort 16 N each. I2RT STL and inertia with piecewise bare-jaw boxes. Sensor volumes have no collision geometry.<br>**Physics**　Rigid jaws and bounded servos.<br>**Open**　Full-arm reach and physical force control are unverified. |

## 3 Physics and response

**Action, loads and response**　One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active.

**Model**　Native MuJoCo 4.1.0, implicitfast integration, Newton solver and elliptic friction cone. Scene and telemetry code. Solver unchanged.

**Omitted effects**　Hinge friction approximates retention. Bistable snap mechanics, physical opening torque, sealing and fatigue are unverified.

### Proposed solver work

| Layer | Target | Proposed change | Regression check |
| --- | --- | --- | --- |
| Model and stepper | Hinged cap opening | Scene and telemetry code. Solver unchanged. | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Visual assets | Dynamic parity with and without visual details | Add massless collision-free decoration. | Replay reference and disconnection with coordinate differences within 1e-6. |

## 4 Interaction stages and forces

| Stage and source clock | Command | Interaction force | Expected response and readout |
| --- | --- | --- | --- |
| **Approach the front tab**<br>0–1.36667 s | Approach laterally | No target load | Lid stays closed<br>Contact pair and angle |
| **Engage from below**<br>1.36667–2.16667 s | Enter under the lip | Upward normal force | Break static friction<br>Attributed tab load |
| **Pivot the lid open**<br>2.16667–2.96667 s | Sweep upwards | Moment around negative X | Lid passes vertical<br>Opening angle and load peak |
| **Withdraw and verify retention**<br>2.96667–4.1 s | Withdraw sideways and wait | Tool unloads and the hinge resists return | Lid stays open unaided<br>Minimum final angle and load |

## 5 Calibration and rejection

| Parameter and units | Prior and response | Video constraint | Additional excitation | Reject if |
| --- | --- | --- | --- | --- |
| **Hinge friction torque**<br>N m | Engineering assumption 0.0048 N m, no physical identification.<br>Breakaway and unloaded retention | Friction and a detent may look alike. | Run forward and reverse full-travel torque sweeps. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Rotational damping**<br>N m s/rad | Engineering assumption 0.0014 N m s/rad, no physical identification.<br>Opening rate and post-release drift | Finger speed affects apparent resistance. | Compare resistance at a fixed angle and two speeds. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Jaw sliding friction**<br>1 | Engineering assumption 1.2 1, no physical identification.<br>Limits transferable shear at a given normal load. | Slip is visible. Normal force and friction remain confounded. | Apply three controlled normal loads and record shear force at first slip. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |

### Proposed acquisition channels

Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks.

| Signal | Unit | Min Hz | Instrument | Sign and definition |
| --- | --- | --- | --- | --- |
| Glove counts<br>`glove` | count | 30 | Synchronized gloves | Sum 4×4 channels per digit. Larger values indicate stronger relative activity. |
| Target normal load<br>`normal` | N | 1200 | mj_contactForce | Sum by digit and target, positive under compression. |
| Fingertip load<br>`touch` | N | 1200 | MuJoCo touch | Normal loads inside distal sensor sites, including other objects. |
| Lid angle<br>`cap_open` | deg | 1200 | MuJoCo state. Proposed validation uses encoders or tracked markers. | Convert radians to degrees with opening positive |

## 6 Acceptance criteria

### 6.1 Task feasibility

Require fingertip load above 0.025 N for 30 ms and a peak angle of at least 100°. After withdrawal retain at least 95° throughout the last 0.2 s. Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed.

### 6.2 Physical VVUQ and dynamics

| Dimension | Check |
| --- | --- |
| Verification | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Validation | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| Uncertainty Quantification | Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound. |
| Dynamics | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 7.094 N with maximum overlap 0.121 mm. Maximum fitted event error was 0.55 frames. Glove and simulation contact-window F1 was 0.604, a timing diagnostic only. |

### 6.3 Shortcut detection

| Potential shortcut | Independent check |
| --- | --- |
| Rewrite workpiece state or apply external forces | Check actuator ownership, absence of welds or mocap and zero external and target drives. |
| Credit contact with any surface | Attribute contact pairs and disconnect the tool from the target. |
| Declare success from the final frame alone | Audit intermediate events, retain failure controls and keep invalid episodes. |

### 6.4 Calibration basis and expert review

There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

### 6.5 Success and failure mechanisms

**Success**　One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active.

**Failure**　Missing the lip leaves the cap seated. A transient lift or a tool propping it up fails.

**Counterfactual**　Shift X by 40 mm and inspect retention by F378.

### 6.6 RL effectiveness

**Status**　This release evaluates scripted single-world playback only. No training configuration or policy is submitted or assessed.

**Observations**　Records joint positions, velocities, commands, fingertip touch and contact pairs. Object state is reserved for offline checks.

**Actions**　At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only.

**Reward and constraints**　No reward function. Loads, motion, intermediate events and terminal state determine the verdict.

**Evaluation**　Fixed-input reference, disconnected-contact and off-target replays only. No held-out policy or baseline evaluation in this release.

## Engine coverage and implemented changes

| Engine and components | Evidence and scope | Outcome | Local changes and limits | Sources |
| --- | --- | --- | --- | --- |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · Newton · elliptic · native touch | Task archive<br>Engage beneath the front tab of a condiment bottle and leave the hinged cap open after withdrawal. Only rotation about the attached hinge is modeled. The lid stays connected in the recording. No screw motion, seal rupture or dispensing. | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 7.094 N with maximum overlap 0.121 mm. | Scene and telemetry code. Solver unchanged. | [Detailed scene](../../runners/ego5/rollouts/C22/scene.xml) · [Contact and refinement](../../evidence/C22/physics.json) · [Single-world runner](../../runners/ego5/rollout.py) · [Replay guide](../../runners/ego5/README.md) |

Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol.

## Protocols and evidence

[E5-1.0](../../runners/ego5/specs/protocol.json)

| Evidence | Scope |
| --- | --- |
| [Head-camera source](../../evidence/C22/source.json) | Thumb and index loads rise near F342. The lid turns around F353 and remains attached at the rear hinge by F373. |
| [Reference timing](../../evidence/C22/alignment.json) | Maximum fitted event error was 0.55 frames. Glove and simulation contact-window F1 was 0.604, a timing diagnostic only. |
| [Detailed scene](../../runners/ego5/rollouts/C22/scene.xml) | Scene and telemetry code. Solver unchanged. |
| [Contact and refinement](../../evidence/C22/physics.json) | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 7.094 N with maximum overlap 0.121 mm. |
| [Single-world runner](../../runners/ego5/rollout.py) | At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. |
| [Replay guide](../../runners/ego5/README.md) | Playback commands, verification steps and recorded fields. |

Physical measurements and expert approval require separate records. Method references inform test design.

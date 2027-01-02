# C19 · Progressive tape peel

Technical report v1.0.0 · [中文](REPORT.zh.md) · [JSON Schema](case.en.schema.json) · [Case record](case.en.json) · [Catalog](../../README.md)

## Finding and scope

**Targeted checks**　Median control intervals per second were 187.5 for the headless build and 184.7 with visual assets.

**Key evidence**　The right hand holds the edge at F314. Tape rises by F345, bends back at F417 and exposes much of the seam by F550.

**Current limitation**　A 1D strip omits transverse deformation and self-contact. Fracture is a custom material update. A standalone XML viewer cannot break the tendons without the supplied stepper. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**First measurement**　Run 90° and 180° constant-speed peel tests with load cells.

> Physical validation inconclusive, real samples 0, RL not_tested.

## 1 Task

Peel a previously loosened tape tail back over the carton seam while leaving its far end attached.

**Initial conditions**　The carton is fixed in place of the bracing hand. Nine surface bonds start intact and two overhanging segments are loose.

**Boundary and actuation**　Only in-plane bending and progressive separation after edge release. Initial picking, cutting, wrinkling, tearing and box motion are outside scope. Only force-limited Cartesian axes and coupled jaws receive position commands. Workpiece initialization is confined to reset. Full-arm reach and physical force control are unverified.

![Archived simulation keyframes](../../evidence/video/C19.jpg)

[Video source](../../evidence/video/C19.mp4) · [Frame clock](../../evidence/video/C19.csv) · 8.13333 s · 30 fps · Included video

Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming.

[Chinese stage subtitles](../../evidence/video/C19.zh.vtt) · [English stage subtitles](../../evidence/video/C19.en.vtt)

## 2 Entities and state

| Entity and state | Class | Standardization, drawings, material and unknowns |
| --- | --- | --- |
| **Paper tape**<br>Eleven joint angles and free-edge path | 1D deformable | **Model**　Each tile is 20 mm long, 45 mm wide, 2 mm effective thickness and 1.2 g Image outlines from the head camera with assumed metric scale.<br>**Physics**　Inextensible segmented bending strip<br>**Open**　Actual gauge, damping, torsion and tearing |
| **Braced carton and adhesive interface**<br>Fixed body and nine irreversible damage flags | Rigid | **Model**　Carton top 103.7 mm high, tape centre at 105 mm Image outlines from the head camera with assumed metric scale.<br>**Physics**　Tension-only springs with irreversible release<br>**Open**　Physical peel energy and rate dependence |
| **YAM 4310 gripper**<br>Three stage axes and two coupled sliding jaws per tool with separate fingertip touch. | Articulated rigid | **Model**　Half-opening 0–47.5 mm. Stage effort 78 N per axis and finger effort 16 N each. I2RT STL and inertia with piecewise bare-jaw boxes. Sensor volumes have no collision geometry.<br>**Physics**　Rigid jaws and bounded servos.<br>**Open**　Full-arm reach and physical force control are unverified. |

## 3 Physics and response

**Action, loads and response**　The jaws pinch the tab from above and below. Torsional springs and damping resist bending. Each spatial tendon has 4 mm slack length and loses stiffness when local extension exceeds 2.5 mm. The far end pivots without translating.

**Model**　Native MuJoCo 4.1.0, implicitfast integration, Newton solver and elliptic friction cone. Custom tendon rupture during stepping, no kernel patch.

**Omitted effects**　A 1D strip omits transverse deformation and self-contact. Fracture is a custom material update. A standalone XML viewer cannot break the tendons without the supplied stepper.

### Proposed solver work

| Layer | Target | Proposed change | Regression check |
| --- | --- | --- | --- |
| Model and stepper | Progressive tape peel | Custom tendon rupture during stepping, no kernel patch. | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Visual assets | Dynamic parity with and without visual details | Add massless collision-free decoration. | Replay reference and disconnection with coordinate differences within 1e-6. |

## 4 Interaction stages and forces

| Stage and source clock | Command | Interaction force | Expected response and readout |
| --- | --- | --- | --- |
| **Pinch the loose edge**<br>0–1.03333 s | Pinch the loose edge | Vertical opposed loads | Tool captures the tab<br>Opposing terminal-tile loads |
| **Initiate separation**<br>1.03333–2.06667 s | Start lifting | Upward traction | Near bond releases first<br>First damage time |
| **Pull back over the seam**<br>2.06667–4.26667 s | Pull back along the seam | Upward and inward traction | Ribbon bends and peel front advances<br>Angles and live bonds |
| **Change pull direction**<br>4.26667–6.8 s | Redirect the pull | Mixed bending and tension | Release continues without rebonding<br>Break order and lengths |
| **Keep the far end attached**<br>6.8–8.1 s | Leave the far bond | Attached end resists tension | Seam exposed with far end retained<br>Edge height and active bonds |

## 5 Calibration and rejection

| Parameter and units | Prior and response | Video constraint | Additional excitation | Reject if |
| --- | --- | --- | --- | --- |
| **Bond stiffness**<br>N/m | Engineering assumption 260 N/m, no physical identification.<br>Peel front and peak load | The visible front cannot separate stiffness and rupture extension. | Run 90° and 180° constant-speed peel tests with load cells. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Rupture extension**<br>m | Engineering assumption 0.0025 m, no physical identification.<br>First release and energy | The threshold trades off against stiffness and segment length. | Synchronize close-up crack-front images and normal pull force. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Segment bending stiffness**<br>N m/rad | Engineering assumption 0.0016 N m/rad, no physical identification.<br>Local curvature and peel angle | Occlusion and bond load confound local curvature. | Perform adhesive-free cantilever tests at two free lengths. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| **Jaw sliding friction**<br>1 | Engineering assumption 1.2 1, no physical identification.<br>Limits transferable shear at a given normal load. | Slip is visible. Normal force and friction remain confounded. | Apply three controlled normal loads and record shear force at first slip. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |

### Proposed acquisition channels

Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks.

| Signal | Unit | Min Hz | Instrument | Sign and definition |
| --- | --- | --- | --- | --- |
| Glove counts<br>`glove` | count | 30 | Synchronized gloves | Sum 4×4 channels per digit. Larger values indicate stronger relative activity. |
| Target normal load<br>`normal` | N | 1200 | mj_contactForce | Sum by digit and target, positive under compression. |
| Fingertip load<br>`touch` | N | 1200 | MuJoCo touch | Normal loads inside distal sensor sites, including other objects. |
| Released fraction<br>`fraction` | 1 | 1200 | MuJoCo state. Proposed validation uses encoders or tracked markers. | Number of bonds released by local extension divided by nine |

## 6 Acceptance criteria

### 6.1 Task feasibility

Require at least 80 ms of opposed loading. Release six to eight of nine bonds from the loose side inward at three or more distinct instants. Finish with the edge elevated at least 70 mm. Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed.

### 6.2 Physical VVUQ and dynamics

| Dimension | Check |
| --- | --- |
| Verification | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. |
| Validation | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |
| Uncertainty Quantification | Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound. |
| Dynamics | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 1.755 N with maximum overlap 0.113 mm. Maximum fitted event error was 1.02 frames. Glove and simulation contact-window F1 was 0.911, a timing diagnostic only. |

### 6.3 Shortcut detection

| Potential shortcut | Independent check |
| --- | --- |
| Rewrite workpiece state or apply external forces | Check actuator ownership, absence of welds or mocap and zero external and target drives. |
| Credit contact with any surface | Attribute contact pairs and disconnect the tool from the target. |
| Declare success from the final frame alone | Audit intermediate events, retain failure controls and keep invalid episodes. |

### 6.4 Calibration basis and expert review

There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

### 6.5 Success and failure mechanisms

**Success**　The jaws pinch the tab from above and below. Torsional springs and damping resist bending. Each spatial tendon has 4 mm slack length and loses stiffness when local extension exceeds 2.5 mm. The far end pivots without translating.

**Failure**　Without a tab pinch the seal stays on the box. Losing all bonds by pulling too far also fails.

**Counterfactual**　Park the open wrist at its start and check the first bond by F380.

### 6.6 RL effectiveness

**Status**　This release evaluates scripted single-world playback only. No training configuration or policy is submitted or assessed.

**Observations**　Records joint positions, velocities, commands, fingertip touch and contact pairs. Object state is reserved for offline checks.

**Actions**　At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only.

**Reward and constraints**　No reward function. Loads, motion, intermediate events and terminal state determine the verdict.

**Evaluation**　Fixed-input reference, disconnected-contact and off-target replays only. No held-out policy or baseline evaluation in this release.

## Engine coverage and implemented changes

| Engine and components | Evidence and scope | Outcome | Local changes and limits | Sources |
| --- | --- | --- | --- | --- |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · Newton · elliptic · native touch | Task archive<br>Peel a previously loosened tape tail back over the carton seam while leaving its far end attached. Only in-plane bending and progressive separation after edge release. Initial picking, cutting, wrinkling, tearing and box motion are outside scope. | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 1.755 N with maximum overlap 0.113 mm. | Custom tendon rupture during stepping, no kernel patch. | [Detailed scene](../../runners/ego5/rollouts/C19/scene.xml) · [Contact and refinement](../../evidence/C19/physics.json) · [Single-world runner](../../runners/ego5/rollout.py) · [Replay guide](../../runners/ego5/README.md) |

Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol.

## Protocols and evidence

[E5-1.0](../../runners/ego5/specs/protocol.json)

| Evidence | Scope |
| --- | --- |
| [Head-camera source](../../evidence/C19/source.json) | The right hand holds the edge at F314. Tape rises by F345, bends back at F417 and exposes much of the seam by F550. |
| [Reference timing](../../evidence/C19/alignment.json) | Maximum fitted event error was 1.02 frames. Glove and simulation contact-window F1 was 0.911, a timing diagnostic only. |
| [Detailed scene](../../runners/ego5/rollouts/C19/scene.xml) | Custom tendon rupture during stepping, no kernel patch. |
| [Contact and refinement](../../evidence/C19/physics.json) | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 1.755 N with maximum overlap 0.113 mm. |
| [Single-world runner](../../runners/ego5/rollout.py) | At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. |
| [Replay guide](../../runners/ego5/README.md) | Playback commands, verification steps and recorded fields. |

Physical measurements and expert approval require separate records. Method references inform test design.

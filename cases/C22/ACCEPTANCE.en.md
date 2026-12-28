# C22 · Hinged cap opening · Scene review

2026-12-28 · Case v1.0.0 · Workflow v1.0.0 · [中文](ACCEPTANCE.zh.md) · [Case report](REPORT.en.md) · [Team review](REVIEW.en.html) · [Review data](workflow.json) · [Workflow](../../docs/WORKFLOW.en.md)

**Intended use**　Replay a fitted ego demonstration in one MuJoCo 4.1.0 world and check the contact mechanism with controlled interventions.

**Candidate — · L1 Pending**　Physical validation inconclusive. Auditable hardware samples 0. Steps with documented reviews 0/14.

Met in scope 6 · Partial 5 · Pending 3. Scope limits apply to each finding. Counts do not yield an aggregate score. Recorded signoffs are separate.

| Dimension | Verdict | Scope | Sources |
| --- | --- | --- | --- |
| Task feasibility | Partial | Require fingertip load above 0.025 N for 30 ms and a peak angle of at least 100°. After withdrawal retain at least 95° throughout the last 0.2 s. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. | [E01](../../cases/C22/case.en.json) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C22/physics.json) |
| Physics and dynamics | Partial | Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 7.094 N with maximum overlap 0.121 mm. Hinge friction approximates retention. Bistable snap mechanics, physical opening torque, sealing and fatigue are unverified. | [E23](../../evidence/C22/physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) |
| Anti-cheat | Met in scope | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. | [E23](../../evidence/C22/physics.json) [E22](../../runners/ego5/ego5/judge.py) [E18](../../runners/ego5/ego5/engine.py) |
| Calibration | Evidence missing | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. | [E05](../../evidence/C22/alignment.json) [E14](../../runners/ego5/specs/verification.md) [E04](../../evidence/C22/camera.json) |
| Success and failure mechanisms | Met in scope | One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active. Shift X by 40 mm and inspect retention by F378. | [E23](../../evidence/C22/physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) |
| RL effectiveness | Pending | This release evaluates scripted single-world playback only. No training configuration or policy is submitted or assessed. | [E13](../../runners/ego5/specs/protocol.json) |

## Prioritized decisions

| Owner and step | Next action | Closure test |
| --- | --- | --- |
| [01 Ego and operating practice](#step-01) · Ego | Seek independent review of the thresholds and operating scope. | Sign off thresholds and resolve scope differences. |
| [08 Experimental identification and update](#step-08) · Calibration | Run forward and reverse full-travel torque sweeps. Compare resistance at a fixed angle and two speeds. Apply three controlled normal loads and record shear force at first slip. | Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s. |

## Fourteen handoffs

| Step | Owner → receiver | Finding | Gap or scope | Records |
| --- | --- | --- | --- | --- |
| [01 Ego and operating practice](#step-01) | Ego → Solver, Task/RL, Calibration | Partial | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E03](../../evidence/C22/source.json) [E05](../../evidence/C22/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E10](../../evidence/video/C22.mp4) [E11](../../evidence/video/C22-mechanism.mp4) [E12](../../evidence/video/C22.csv) [E08](../../evidence/C22/sensors.npz) [E07](../../evidence/C22/hands.npz) [E09](../../evidence/C22/decoded.json) [E06](../../evidence/C22/alignment.csv) [E37](../../runners/ego5/NOTICE.md) |
| [02 Critical physical responses](#step-02) | Solver → Calibration, Modeling, Task/RL | Met in scope | Rigid polymer lid with dry hinge friction. Rigid support. Rigid jaws and bounded servos. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C22/physics.json) [E14](../../runners/ego5/specs/verification.md) |
| [03 Model, budget and validation design](#step-03) | Solver → Calibration, Modeling, Rollout | Met in scope | Only rotation about the attached hinge is modeled. The lid stays connected in the recording. No screw motion, seal rupture or dispensing. Hinge friction approximates retention. Bistable snap mechanics, physical opening torque, sealing and fatigue are unverified. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E16](../../runners/ego5/rollouts/C22/headless.xml) [E24](../../evidence/C22/benchmark.json) [E26](../../evidence/C22/audit-profile.json) [E27](../../evidence/C22/audit-procedure.json) |
| [04 Solver capability and changes](#step-04) | Solver → Modeling, Task/RL, Rollout | Met in scope | One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active. | [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E23](../../evidence/C22/physics.json) [E25](../../evidence/C22/audit-physics.json) [E26](../../evidence/C22/audit-profile.json) [E24](../../evidence/C22/benchmark.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) |
| [05 Parameters and identifiability](#step-05) | Calibration → Solver, Modeling | Partial | Identifiable physical ranges are unknown. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E05](../../evidence/C22/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E27](../../evidence/C22/audit-procedure.json) |
| [06 Priors and uncertainty](#step-06) | Calibration → Solver, Modeling, Task/RL | Partial | Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E23](../../evidence/C22/physics.json) [E25](../../evidence/C22/audit-physics.json) [E21](../../runners/ego5/ego5/tasks.py) |
| [07 Physical prototype](#step-07) | Solver → Calibration, Modeling, Task/RL | Met in scope | The bottle is steady. The white lid is seated and the right jaw is clear. One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E16](../../runners/ego5/rollouts/C22/headless.xml) [E23](../../evidence/C22/physics.json) [E28](../../evidence/C22/audit-asset.json) [E25](../../evidence/C22/audit-physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) |
| [08 Experimental identification and update](#step-08) | Calibration → Solver, Modeling, Task/RL | Partial | There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E14](../../runners/ego5/specs/verification.md) [E13](../../runners/ego5/specs/protocol.json) [E27](../../evidence/C22/audit-procedure.json) [E08](../../evidence/C22/sensors.npz) [E05](../../evidence/C22/alignment.json) |
| [09 Production assets and scene](#step-09) | Modeling → Solver, Task/RL | Partial | Both views use the same image crop. A pinhole camera is fitted from the source field of view, manual image correspondences and nominal dimensions. Residuals describe in-sample landmarks only. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E03](../../evidence/C22/source.json) [E04](../../evidence/C22/camera.json) [E17](../../runners/ego5/ego5/assets/source.json) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E20](../../runners/ego5/ego5/visual.py) [E23](../../evidence/C22/physics.json) [E28](../../evidence/C22/audit-asset.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E34](../../runners/ego5/ego5/assets/linear_4310.xml) [E35](../../runners/ego5/ego5/assets/cameras.json) [E36](../../runners/ego5/ego5/assets/LICENSE) |
| [10 Robot and task instance](#step-10) | Task/RL → Rollout, Calibration | Met in scope | At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. Full-arm reach and physical force control remain unverified. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E22](../../runners/ego5/ego5/judge.py) [E23](../../evidence/C22/physics.json) [E19](../../runners/ego5/ego5/model.py) [E13](../../runners/ego5/specs/protocol.json) [E25](../../evidence/C22/audit-physics.json) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C22/safeguards.json) [E31](../../runners/ego5/verify.py) [E33](../../runners/ego5/rollouts/C22/traces.npz) |
| [11 Reference drives and failure controls](#step-11) | Task/RL → Rollout, Calibration | Met in scope | Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 7.094 N with maximum overlap 0.121 mm. | [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E23](../../evidence/C22/physics.json) [E25](../../evidence/C22/audit-physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C22/safeguards.json) [E31](../../runners/ego5/verify.py) |
| [12 RL environment interface](#step-12) | Task/RL → Rollout | Pending | — | — |
| [13 Rollout and policy evaluation](#step-13) | Rollout → Task/RL, Solver, Modeling | Pending | — | — |
| [14 Scene optimization and baking](#step-14) | Solver → Rollout, Task/RL | Pending | — | — |

## Training tiers and test scope

Each row is a frozen configuration. Steps and updates cover complete launches. Stopped trials remain in the denominator. A dash indicates unknown. Keep replay, training and physical validation separate.

No per-configuration training data.

| Engineering tier | Worlds ≥ | Steps ≥ | Seeds ≥ | Recovery < | Randomization |
| --- | --- | --- | --- | --- | --- |
| L1 | 32 | 100,000 | 3 | 1e-03 | optional |
| L2 | 128 | 10,000,000 | 5 | 1e-05 | basic |
| L3 | 1024 | 100,000,000 | 10 | 1e-06 | full |

All tiers require zero unexpected interruptions, zero invalid training transitions, stable memory and verified updates. Policy performance and physical validity are separate decisions.

## From operating requirements to criteria

| ID | Kind and owner | Claim or question | Check |
| --- | --- | --- | --- |
| `observation` | Observed · Ego | Thumb and index loads rise near F342. The lid turns around F353 and remains attached at the rear hinge by F373. | Maximum fitted event error was 0.55 frames. Glove and simulation contact-window F1 was 0.604, a timing diagnostic only. [E03](../../evidence/C22/source.json) [E05](../../evidence/C22/alignment.json) [E06](../../evidence/C22/alignment.csv) |
| `delivery` | Project rule · Task/RL | Require fingertip load above 0.025 N for 30 ms and a peak angle of at least 100°. After withdrawal retain at least 95° throughout the last 0.2 s. | Shift X by 40 mm and inspect retention by F378. [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E23](../../evidence/C22/physics.json) |
| `load` | Project rule · Solver | Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed. | Audit time, position, velocity, acceleration, touch, warnings and external forces per integration interval. Record drives, joints, contact pairs, normal force, impulse and signed vertical target loads. [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C22/physics.json) [E22](../../runners/ego5/ego5/judge.py) |

## From mechanism to parameters and measurements

| Response and phase | Load and model | Parameters and signals | Discriminating test |
| --- | --- | --- | --- |
| **Hinged cap opening** `contact-chain`<br>Approach the front tab, Engage from below, Pivot the lid open, Withdraw and verify retention<br>Criteria `observation` `delivery` `load` | One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active. Only rotation about the attached hinge is modeled. The lid stays connected in the recording. No screw motion, seal rupture or dispensing. Only force-limited Cartesian axes and coupled jaws receive position commands. Workpiece initialization is confined to reset. | Hinge friction torque, Rotational damping, Jaw sliding friction<br>`glove` `normal` `touch` `cap_open` | Shift X by 40 mm and inspect retention by F378. Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E14](../../runners/ego5/specs/verification.md) [E23](../../evidence/C22/physics.json) |

[Channels, units and proposed rates](signals.en.csv) · [Observation sheet](observations.csv)

## Priors and unresolved parameters

A missing range means no credible bounds were supplied. Distinguish scoring rules, image proxies and material parameters.

| Group / parameter | Kind | Meaning | Nominal and unit | Bounds and grounds | Confounders |
| --- | --- | --- | --- | --- | --- |
| `hinge` / `prior-hinge` | Assumed | Initial hinge friction torque is 0.0048 N m. | 0.0048 N m | — | Friction and a detent may look alike. [E15](../../runners/ego5/rollouts/C22/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `damping` / `prior-damping` | Assumed | Initial rotational damping is 0.0014 N m s/rad. | 0.0014 N m s/rad | — | Finger speed affects apparent resistance. [E15](../../runners/ego5/rollouts/C22/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |
| `mu` / `prior-mu` | Assumed | Initial jaw sliding friction is 1.2 1. | 1.2 | — | Slip is visible. Normal force and friction remain confounded. [E15](../../runners/ego5/rollouts/C22/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E21](../../runners/ego5/ego5/tasks.py) [E19](../../runners/ego5/ego5/model.py) |

## Reference commands and initial failures

| Drive | Target | Responses | Trigger and result | Control or intervention |
| --- | --- | --- | --- | --- |
| `positive` | Success | `contact-chain` | The bottle is steady. The white lid is seated and the right jaw is clear. | Engage beneath the front tab of a condiment bottle and leave the hinged cap open after withdrawal. [E23](../../evidence/C22/physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) |
| `disconnect` | Failure | `contact-chain` | The bottle is steady. The white lid is seated and the right jaw is clear. | Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. [E23](../../evidence/C22/physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) |
| `miss` | Failure | `contact-chain` | The bottle is steady. The white lid is seated and the right jaw is clear. | Shift X by 40 mm and inspect retention by F378. [E23](../../evidence/C22/physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) |

## Evidence and rework by step

<a id="step-01"></a>

### 01 Ego and operating practice · Partial

Owner Ego · Contributors Task/RL, Calibration · Recipients Solver, Task/RL, Calibration

**Acceptance criterion**　Separate intent, process constraints and personal preferences. Assign unresolved decisions.

**Source, clock and visibility**　Thumb and index loads rise near F342. The lid turns around F353 and remains attached at the rear hinge by F373. Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming.

**Practice, expert input and disagreements**　Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed. There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**Goal, alternatives and prohibited actions**　Engage beneath the front tab of a condiment bottle and leave the hinged cap open after withdrawal.

**Gap**　There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**Next action**　Seek independent review of the thresholds and operating scope.

Inputs Ego · Revisit [01](#step-01) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E03](../../evidence/C22/source.json) [E05](../../evidence/C22/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E10](../../evidence/video/C22.mp4) [E11](../../evidence/video/C22-mechanism.mp4) [E12](../../evidence/video/C22.csv) [E08](../../evidence/C22/sensors.npz) [E07](../../evidence/C22/hands.npz) [E09](../../evidence/C22/decoded.json) [E06](../../evidence/C22/alignment.csv) [E37](../../runners/ego5/NOTICE.md)

<a id="step-02"></a>

### 02 Critical physical responses · Met in scope

Owner Solver · Contributors Ego, Calibration, Modeling · Recipients Calibration, Modeling, Task/RL

**Acceptance criterion**　Trace each response to a load path, an independent readout and a falsifiable hypothesis.

**Constitutive behavior and coupling**　Rigid polymer lid with dry hinge friction. Rigid support. Rigid jaws and bounded servos.

Inputs [01](#step-01) · Revisit [01](#step-01), [02](#step-02) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E13](../../runners/ego5/specs/protocol.json) [E23](../../evidence/C22/physics.json) [E14](../../runners/ego5/specs/verification.md)

<a id="step-03"></a>

### 03 Model, budget and validation design · Met in scope

Owner Solver · Contributors Calibration, Task/RL, Rollout · Recipients Calibration, Modeling, Rollout

**Acceptance criterion**　Specify model, omissions, time budgets, rejection tests and independent validation.

**Alternatives, trade-offs and limits**　Only rotation about the attached hinge is modeled. The lid stays connected in the recording. No screw motion, seal rupture or dispensing. Hinge friction approximates retention. Bistable snap mechanics, physical opening torque, sealing and fatigue are unverified.

AMD Ryzen 9 8945HX / Windows x64 / Python 3.12.14 · `control_hz` 30 Hz · `dt_ms` 0.8333333333333334 ms · `substeps` 40 substeps · `min_rtf` 1.0 RTF · `min_train_steps_per_s` — · `max_memory_mib` — · `deadline_ms` — · `min_on_time_pct` —

One CPU world without rendering, including full substep telemetry. Exclude compile and storage. Require at least 30 completed control intervals per second.

**Verification, validation, UQ and dynamics**　Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s.

Inputs [01](#step-01), [02](#step-02) · Revisit [01](#step-01), [02](#step-02), [03](#step-03) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E16](../../runners/ego5/rollouts/C22/headless.xml) [E24](../../evidence/C22/benchmark.json) [E26](../../evidence/C22/audit-profile.json) [E27](../../evidence/C22/audit-procedure.json)

<a id="step-04"></a>

### 04 Solver capability and changes · Met in scope

Owner Solver · Contributors Calibration, Rollout · Recipients Modeling, Task/RL, Rollout

**Acceptance criterion**　Separate native capability, model extensions and acceleration. Retest each change under matched conditions.

**Native coverage and missing behavior**　One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active.

**Implementation and performance control**　One CPU world without rendering, including full substep telemetry. Exclude compile and storage. Require at least 30 completed control intervals per second. Median control intervals per second were 865.3 for the headless build and 796.5 with visual assets.

**Detection, fallback and regression**　If events shift over 0.10 s, inspect contact parameters and discretization before transferring the verdict.

Inputs [02](#step-02), [03](#step-03) · Revisit [02](#step-02), [03](#step-03), [04](#step-04) · Evidence [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E23](../../evidence/C22/physics.json) [E25](../../evidence/C22/audit-physics.json) [E26](../../evidence/C22/audit-profile.json) [E24](../../evidence/C22/benchmark.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py)

<a id="step-05"></a>

### 05 Parameters and identifiability · Partial

Owner Calibration · Contributors Solver, Ego · Recipients Solver, Modeling

**Acceptance criterion**　Separate material, geometry, drive and numerical quantities. Identify confounding, bounds and minimum tests.

**Identifiable quantities and confounders**　Friction and a detent may look alike. Finger speed affects apparent resistance. Slip is visible. Normal force and friction remain confounded.

**Excitation, readouts and rejection**　Run forward and reverse full-travel torque sweeps. Compare resistance at a fixed angle and two speeds. Apply three controlled normal loads and record shear force at first slip. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s.

**Gap**　Identifiable physical ranges are unknown.

**Next action**　Run forward and reverse full-travel torque sweeps. Compare resistance at a fixed angle and two speeds. Apply three controlled normal loads and record shear force at first slip.

Inputs [02](#step-02), [03](#step-03), [04](#step-04) · Revisit [02](#step-02), [03](#step-03), [05](#step-05) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E05](../../evidence/C22/alignment.json) [E13](../../runners/ego5/specs/protocol.json) [E14](../../runners/ego5/specs/verification.md) [E27](../../evidence/C22/audit-procedure.json)

<a id="step-06"></a>

### 06 Priors and uncertainty · Partial

Owner Calibration · Contributors Ego, Solver, Modeling · Recipients Solver, Modeling, Task/RL

**Acceptance criterion**　Trace values and units to sources. Justify bounds or demonstrate that remaining unknowns do not change the conclusion.

**Joint variation and sensitivity**　Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound.

**Gap**　Vary each of two physical inputs individually to 0.70× and 1.30×. Record load, failures and outcome. There is no calibrated joint uncertainty bound.

**Next action**　Run forward and reverse full-travel torque sweeps. Compare resistance at a fixed angle and two speeds. Apply three controlled normal loads and record shear force at first slip.

Inputs [05](#step-05) · Revisit [02](#step-02), [05](#step-05), [06](#step-06) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E13](../../runners/ego5/specs/protocol.json) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E18](../../runners/ego5/ego5/engine.py) [E19](../../runners/ego5/ego5/model.py) [E23](../../evidence/C22/physics.json) [E25](../../evidence/C22/audit-physics.json) [E21](../../runners/ego5/ego5/tasks.py)

<a id="step-07"></a>

### 07 Physical prototype · Met in scope

Owner Solver · Contributors Modeling, Calibration, Task/RL · Recipients Calibration, Modeling, Task/RL

**Acceptance criterion**　Excite, measure, replay and challenge the critical mechanisms. Expose the parameters needed to run the prototype.

**Minimum geometry, configuration and freedoms**　The bottle is steady. The white lid is seated and the right jaw is clear. One fingertip engages below the lip. Its upward force creates a moment about the hinge. Dry friction resists opening and return while gravity stays active.

**Mechanism tests, negative controls and outputs**　Shift X by 40 mm and inspect retention by F378. Replay the same commands at 2,400 Hz. Require unchanged verdicts and event shifts within 0.10 s. Disconnecting tool–target contacts must remove their load and prevent completion.

Inputs [03](#step-03), [04](#step-04), [05](#step-05), [06](#step-06) · Revisit [02](#step-02), [03](#step-03), [04](#step-04), [05](#step-05), [06](#step-06) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E16](../../runners/ego5/rollouts/C22/headless.xml) [E23](../../evidence/C22/physics.json) [E28](../../evidence/C22/audit-asset.json) [E25](../../evidence/C22/audit-physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py)

<a id="step-08"></a>

### 08 Experimental identification and update · Partial

Owner Calibration · Contributors Ego, Solver · Recipients Solver, Modeling, Task/RL

**Acceptance criterion**　Evaluate the fitted model on independent conditions. A waiver needs evidence that prior uncertainty is immaterial for the intended use.

**Specimens, instruments, excitation and split**　Run forward and reverse full-travel torque sweeps. Compare resistance at a fixed angle and two speeds. Apply three controlled normal loads and record shear force at first slip. Use at least ten fitting and ten independent physical holdout trials. Reject if median held-out peak-force error exceeds 20%, position error 10 mm, angle error 10° or event timing error 0.15 s.

**Fit, intervals and holdout residuals**　There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**Reason to measure or waive**　There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**Gap**　There is no independent calibration rig, physical holdout or expert sign-off. The recording and gloves supply trajectory cues and relative timing.

**Next action**　Run forward and reverse full-travel torque sweeps. Compare resistance at a fixed angle and two speeds. Apply three controlled normal loads and record shear force at first slip.

Inputs [05](#step-05), [06](#step-06), [07](#step-07) · Revisit [02](#step-02), [03](#step-03), [05](#step-05), [06](#step-06), [07](#step-07) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E14](../../runners/ego5/specs/verification.md) [E13](../../runners/ego5/specs/protocol.json) [E27](../../evidence/C22/audit-procedure.json) [E08](../../evidence/C22/sensors.npz) [E05](../../evidence/C22/alignment.json)

<a id="step-09"></a>

### 09 Production assets and scene · Partial

Owner Modeling · Contributors Ego, Solver, Calibration · Recipients Solver, Task/RL

**Acceptance criterion**　Trace render, collision and inertial geometry separately. Retest responses and controls after asset substitution.

**Drawings, frames, dimensions and materials**　Both views use the same image crop. A pinhole camera is fitted from the source field of view, manual image correspondences and nominal dimensions. Residuals describe in-sample landmarks only. Hinge friction approximates retention. Bistable snap mechanics, physical opening torque, sealing and fatigue are unverified.

**Proxies and asset substitution**　Decorated and headless coordinates matched on the nominal and disconnected traces.

**Gap**　Both views use the same image crop. A pinhole camera is fitted from the source field of view, manual image correspondences and nominal dimensions. Residuals describe in-sample landmarks only.

**Next action**　Survey geometry, extrinsics, mass, inertia and contacting surfaces.

Inputs [01](#step-01), [07](#step-07), [08](#step-08) · Revisit [02](#step-02), [03](#step-03), [07](#step-07), [08](#step-08), [09](#step-09) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E03](../../evidence/C22/source.json) [E04](../../evidence/C22/camera.json) [E17](../../runners/ego5/ego5/assets/source.json) [E15](../../runners/ego5/rollouts/C22/scene.xml) [E20](../../runners/ego5/ego5/visual.py) [E23](../../evidence/C22/physics.json) [E28](../../evidence/C22/audit-asset.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E34](../../runners/ego5/ego5/assets/linear_4310.xml) [E35](../../runners/ego5/ego5/assets/cameras.json) [E36](../../runners/ego5/ego5/assets/LICENSE)

<a id="step-10"></a>

### 10 Robot and task instance · Met in scope

Owner Task/RL · Contributors Ego, Modeling, Solver · Recipients Rollout, Calibration

**Acceptance criterion**　The embodiment can execute allowed actions. Distinguish success, physical failure, timeout and numerical faults.

**Embodiment, reach, actuation and sensing**　At 30 Hz each gripper receives absolute XYZ and half-opening setpoints in metres. Force-limited servos interpolate targets over each control period. Workpieces are initialized at reset only. Full-arm reach and physical force control remain unverified.

**Independent predicates, conditions and anti-cheat**　Require fingertip load above 0.025 N for 30 ms and a peak angle of at least 100°. After withdrawal retain at least 95° throughout the last 0.2 s. Require finite states, no warnings, overlap at most 3 mm and fingertip and per-digit target loads at most 40 N. Alternative paths, rates and contact times are allowed.

Inputs [01](#step-01), [03](#step-03), [09](#step-09) · Revisit [01](#step-01), [03](#step-03), [09](#step-09), [10](#step-10) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E22](../../runners/ego5/ego5/judge.py) [E23](../../evidence/C22/physics.json) [E19](../../runners/ego5/ego5/model.py) [E13](../../runners/ego5/specs/protocol.json) [E25](../../evidence/C22/audit-physics.json) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C22/safeguards.json) [E31](../../runners/ego5/verify.py) [E33](../../runners/ego5/rollouts/C22/traces.npz)

<a id="step-11"></a>

### 11 Reference drives and failure controls · Met in scope

Owner Task/RL · Contributors Ego, Solver · Recipients Rollout, Calibration

**Acceptance criterion**　Replay permitted actions from the specified start, including the target failures. Test causes with matched interventions.

**References, alignment and replay**　Frame zero is reset. State j is at j/30 seconds with loads from the preceding 40 intervals. Both endpoints are included and playback is 1× without retiming. Both timesteps passed. Disconnection and an off-target drive failed. The larger of per-digit target load and right fingertip reading peaked at 7.094 N with maximum overlap 0.121 mm.

**Failure triggers, interventions and invalid trials**　Missing the lip leaves the cap seated. A transient lift or a tool propping it up fails. Shift X by 40 mm and inspect retention by F378.

Inputs [07](#step-07), [09](#step-09), [10](#step-10) · Revisit [01](#step-01), [02](#step-02), [07](#step-07), [08](#step-08), [09](#step-09), [10](#step-10) · Evidence [E01](../../cases/C22/case.en.json) [E02](../../cases/C22/case.zh.json) [E23](../../evidence/C22/physics.json) [E25](../../evidence/C22/audit-physics.json) [E33](../../runners/ego5/rollouts/C22/traces.npz) [E29](../../runners/ego5/rollout.py) [E30](../../runners/ego5/measure.py) [E32](../../evidence/C22/safeguards.json) [E31](../../runners/ego5/verify.py)

<a id="step-12"></a>

### 12 RL environment interface · Pending

Owner Task/RL · Contributors Solver, Rollout · Recipients Rollout

**Acceptance criterion**　Test interfaces, rewards, resets, fault handling and privileged information. Define a test plan for the target tier.

Inputs [03](#step-03), [10](#step-10), [11](#step-11) · Revisit [03](#step-03), [10](#step-10), [11](#step-11), [12](#step-12) · Evidence —

<a id="step-13"></a>

### 13 Rollout and policy evaluation · Pending

Owner Rollout · Contributors Task/RL, Solver, Calibration · Recipients Task/RL, Solver, Modeling

**Acceptance criterion**　Qualify one delivery configuration. Report all four RL dimensions with explicit task scopes.

Inputs [10](#step-10), [11](#step-11), [12](#step-12) · Revisit [03](#step-03), [04](#step-04), [08](#step-08), [09](#step-09), [10](#step-10), [11](#step-11), [12](#step-12) · Evidence —

<a id="step-14"></a>

### 14 Scene optimization and baking · Pending

Owner Solver · Contributors Modeling, Task/RL, Rollout · Recipients Rollout, Task/RL

**Acceptance criterion**　Freeze both builds and retest physics, failures, policy and speed together. Document a waiver if already within budget.

Inputs [03](#step-03), [09](#step-09), [13](#step-13) · Revisit [03](#step-03), [04](#step-04), [07](#step-07), [09](#step-09), [10](#step-10), [11](#step-11), [12](#step-12), [13](#step-13) · Evidence —

## Evidence index

The review data pins full hashes and both case editions. Extracts support only the stated findings. Availability of raw captures and weights depends on each protocol.

| ID | Source | Type | SHA-256 prefix |
| --- | --- | --- | --- |
| E01 | [English case](../../cases/C22/case.en.json) | `case` | `fa299587df2e` |
| E02 | [Chinese case](../../cases/C22/case.zh.json) | `case` | `7014a0ba8d69` |
| E03 | [Excerpt and pinned release](../../evidence/C22/source.json) | `optical_summary` | `65cdc987c42a` |
| E04 | [Camera fit and pivots](../../evidence/C22/camera.json) | `optical_summary` | `d34634adcf3e` |
| E05 | [Tracking and timing](../../evidence/C22/alignment.json) | `optical_summary` | `8301feadd9d2` |
| E06 | [Frame table](../../evidence/C22/alignment.csv) | `optical_summary` | `60c5c6fee855` |
| E07 | [Pose ensemble and masks](../../evidence/C22/hands.npz) | `optical_summary` | `5ab8f22df21f` |
| E08 | [Glove signals and timestamps](../../evidence/C22/sensors.npz) | `asset` | `9b6a0dd7cecc` |
| E09 | [Native pixel hashes](../../evidence/C22/decoded.json) | `optical_summary` | `53618697e349` |
| E10 | [Comparison film](../../evidence/video/C22.mp4) | `asset` | `b9577500ac3e` |
| E11 | [Mechanism control film](../../evidence/video/C22-mechanism.mp4) | `asset` | `2e44a5f264c5` |
| E12 | [Frame clock](../../evidence/video/C22.csv) | `asset` | `fae63c6eeaea` |
| E13 | [Task gates](../../runners/ego5/specs/protocol.json) | `protocol` | `b73b63e7b20b` |
| E14 | [Experiments and regression](../../runners/ego5/specs/verification.md) | `protocol` | `3a664ce8da0c` |
| E15 | [Detailed scene XML](../../runners/ego5/rollouts/C22/scene.xml) | `asset` | `295b3bc818ff` |
| E16 | [Headless scene](../../runners/ego5/rollouts/C22/headless.xml) | `asset` | `fac0927c8c3f` |
| E17 | [Gripper mesh provenance](../../runners/ego5/ego5/assets/source.json) | `asset` | `e27b0a5b5aa6` |
| E18 | [engine.py](../../runners/ego5/ego5/engine.py) | `code` | `35f819973448` |
| E19 | [model.py](../../runners/ego5/ego5/model.py) | `code` | `6f55134c5456` |
| E20 | [visual.py](../../runners/ego5/ego5/visual.py) | `code` | `3b716ce2dc43` |
| E21 | [tasks.py](../../runners/ego5/ego5/tasks.py) | `code` | `120996040963` |
| E22 | [judge.py](../../runners/ego5/ego5/judge.py) | `code` | `a8328a641572` |
| E23 | [Mechanism tests and sensitivity](../../evidence/C22/physics.json) | `simulation_result` | `129cec1db7d0` |
| E24 | [Three matched timing pairs](../../evidence/C22/benchmark.json) | `benchmark` | `ef43506c3df6` |
| E25 | [physics audit](../../evidence/C22/audit-physics.json) | `simulation_result` | `6efdca33dca9` |
| E26 | [profile audit](../../evidence/C22/audit-profile.json) | `benchmark` | `f21560414b06` |
| E27 | [procedure audit](../../evidence/C22/audit-procedure.json) | `protocol` | `04bd9997ed56` |
| E28 | [asset audit](../../evidence/C22/audit-asset.json) | `asset` | `e4a14c82aa88` |
| E29 | [Single-world runner](../../runners/ego5/rollout.py) | `code` | `ae01326f99f1` |
| E30 | [Contact and state recording](../../runners/ego5/measure.py) | `code` | `b314452ef619` |
| E31 | [Replay checks](../../runners/ego5/verify.py) | `code` | `c4215d683320` |
| E32 | [Fault isolation and stationary drive](../../evidence/C22/safeguards.json) | `simulation_result` | `ab99827ad63c` |
| E33 | [Seven contact and motion traces](../../runners/ego5/rollouts/C22/traces.npz) | `simulation_result` | `45fa66ec3f8b` |
| E34 | [Source gripper description](../../runners/ego5/ego5/assets/linear_4310.xml) | `asset` | `92a2eb7ad827` |
| E35 | [Playback cameras](../../runners/ego5/ego5/assets/cameras.json) | `asset` | `cf013aab6753` |
| E36 | [I2RT license](../../runners/ego5/ego5/assets/LICENSE) | `asset` | `7cd0a0224a28` |
| E37 | [Sources and modifications](../../runners/ego5/NOTICE.md) | `asset` | `47012aef0d13` |

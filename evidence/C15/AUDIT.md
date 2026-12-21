# C15 · Public assessment checklist

Each numbered item is one audit unit. The population is the full list for that metric. Check every item against its cited record. A violation means the requirement is contradicted or a predicted diagnostic fails. A missing test stays open. Documentation items concern explicit specifications, even when a proposed experiment has not run. Measured items use full episodes, interventions or recorded checks as indicated. Only the simulation and R1 rows report executed tests.

[Protocol](protocol.json) · [Study design and channels](study.json) · [Nominal log](nominal.json) · [Compiled model and sampled ranges](instrumentation.json) · [R1 plan](REPLAY.md) · [R1 logs](replay.json) · [Interleaved test](mixed.json) · [Provenance](README.md)

## Task and mechanisms

Evidence from [AUDIT.md](AUDIT.md).

### 01.1 · task_boundaries

1. Start at F145 with open right fingers and a free sponge on the tray. See input.json and nominal.params.
2. Pick the long edges and wipe both rows.
3. End with the object held clear of the board. Return and handover are excluded.
4. Either row order and different passes are legal if the loaded travel, coverage and withdrawal predicates hold.

### 01.2 · operating_practice

1. The demonstrator's intermittent middle-finger contact and stroke timing informed glove.json.
2. A supported start, opposed hold and loaded sliding are required regardless of cadence.
3. Acceptable real residual ink and safe pressure on a wet specimen remain open operating decisions.

### 02.1 · material_models

1. The bulk uses a homogeneous damped elastic law. Self-contact, pore failure, moisture dependence and permanent set remain unmodelled.
2. Rigid finger, board and ledge surfaces interact by normal contact and sliding friction. Ink reacts to local pressure and motion without feeding back into friction.

### 02.2 · contact_constraints

1. Tray supports the free sponge until opposed finger contact permits lift.
2. Robot joint coupling constrains RH56 motion. No sponge attachment transfers force.
3. After wrist turnover the lower face slides on the board. Require continued hold as the face unloads.

### 02.3 · load_paths

1. Finger motors close opposing surfaces, compressing the passive lattice.
2. Tangential contact supports gravity as the tray unloads.
3. Arm motion along world +X loads the face against board reaction in −X. In-plane motion supplies sliding.

### 02.4 · response_observability

1. Squeeze the same way at three moduli and compare minimum width through lift. A softer sponge should narrow more.
2. Remove hand contact and check the tray and lift events. The sponge should stay on the ledge.
3. Hold still and check that travel and coverage remain zero. Distinguish this idle control from a stationary loaded bench test, which is outside R1.

### 03.1 · model_scope

1. A 2 × 4 × 2 cell lattice gives 45 free nodes and 135 translations to permit local compression. The 81 embedded vertices and 192 tetrahedra sample contact and signed volume.
2. The six-axis UR5e and twelve coupled hand joints admit reach and motor-limit checks. Rigid links omit soft fingertip compliance.

### 03.3 · model_limits

1. Study.calibration identifies depth, normal load, damping and ink ambiguities.
2. The fitted glove schedule and camera share the source clip. No transfer, hardware force or independent depth claim.
3. The release branch separates rebound from task success. Temporal refinement does not bound mesh error.

### 04.1 · solver_coverage

1. MuJoCo 4.1.0 uses native trilinear 3D Flex with discrete integration and Newton solve. No self-collision or layered constitutive law.
2. Elliptic contact supplies normal and two tangential components. Native touch and contact feed digit signals. The 6 × 6 maps are interpolations.
3. The 240 Hz stroke criterion is application code. Ink removal is a task proxy.

## Parameters and experiments

Evidence from [study.json](study.json).

### 05.1 · parameter_units

1. Mechanical values in protocol.model include 0.035 kg, 118000 Pa, Poisson ratio 0.18, 0.003 s damping and the three friction coefficients. Readouts are support, width, slip and recoil.
2. Actuation at 30 Hz targets a fingertip-based load proxy near 3 N during wiping. The score uses a separate 3.5 N reference.
3. The 1200 Hz physics and 240 Hz erasure clocks are numerical choices. Compare peak loads under refinement.

### 05.3 · parameter_confounding

1. Perspective confounds size with depth.
2. Grip force and modulus both affect visible compression.
3. Friction and normal load jointly affect slip.
4. Glove peaks are uncalibrated and a release transient is missing from the matched source segment.

### 05.4 · excitation_design

1. Review calibration[camera] — Synchronize a side camera and scale, then hold out another recording. Readout — Back centre pixel residuals and finger outlines. Reject missing or inconsistent first-frame landmarks.
2. Review calibration[mass] — Weigh dry and wet samples and measure all three dimensions. Readout — World Z support after lifting and compression. Refit if the measured ranges exclude the assumptions.
3. Review calibration[elastic] — Measure force, displacement and bulging under symmetric compression. Readout — Minimum local width, thickness and element volume ratio. Fail on element inversion. Reject a material model outside measured repeat ranges.
4. Review calibration[damping] — Hold, open the jaws rapidly and record width with a high-speed side view. Readout — Width recovery, tray support and settled drift after opening. Reject recovery duration or residual compression outside specimen repeatability.
5. Review calibration[friction] — Drag each interface under known loads and record breakaway and steady forces. Readout — Lift slip, tangential forces and wiping load. Fail on post-lift slip over 12 mm. Rerun if measured friction differs.
6. Review calibration[touch] — Use identical probe commands for rigid and Flex samples. Check simulation with mj_contactForce and hardware with a load cell. Readout — Per-digit normal loads, resultants and positions. Reject spatial reconstruction if slots overflow or independent resultants disagree.
7. Review calibration[ink] — Perform single passes at known pressures and speeds. Readout — Segment disappearance times and loads. Reject scoring that erases under stationary, separated or wrong-face contact.

### 06.1 · prior_sources

1. Mass, dimensions, damping, friction and modulus are assumptions in calibration. Treat Poisson ratio, radius and contact solver constants in nominal.foam as engineering choices.
2. Camera and motion priors derive from the recorded episode and tracking hash in input.json. Digit timing derives from glove.json.
3. The 65 Pa and 2.5 mm erasure gates are operational definitions. They do not identify ink chemistry.

### 08.1 · experiment_design

1. Proposed fitting set A uses weighed dry specimens, symmetric compression and release, then separate drags against finger, ledge and board. Record widths, forces and speeds using the study channel definitions.
2. Proposed holdout set B uses separate dry specimens and a new camera sequence. Freeze material estimates from A before instrumented single passes on B. Compare recovery and forces with specimen repeatability and inspect residual ink. Treat wet specimens as a separate stratum. No samples collected.

### 14.2 · baking_limits

1. Cache only the compiled rest model by embodiment, foam settings and hand contact flag. Copy per instance and set timestep before reset.
2. Invalidate compiled models on source, mesh or solver changes. Invalidate the fitted schedule when glove channel order, source, clock or tracking changes.
3. Recompute contacts, node motion, feedback and erasure every run. The command tape is restricted to replay controls. No acceleration or waiver claim.

## Visual provenance

Evidence from [README.md](README.md).

### 09.2 · visual_assets

1. Visual assets identifies the UR5e, RH56 mechanism and separate visual mesh with revisions.
2. The generated skin follows the node lattice. Distal collision geometry carries load.
3. The board and projected strokes use episode 20. Sensor sites and display ink carry no load.

## Control contract

Evidence from [protocol.json](protocol.json).

### 01.4 · acceptance_boundaries

1. Require all support, lift, row, travel and withdrawal gates in success.
2. Use failure limits including overload, lost hold and inversion. R1 records a rejected grasp.
3. Forbid object drives, pose injection and erasure by elapsed time. Check contact removal and idle in R1.

### 07.2 · prototype_parameters

1. Model contains SI mass, dimensions, stress constants, rest centre and contact settings.
2. The solver, iteration limits, tolerances and step rates are explicit.
3. Nominal params and registration give the reset. actions.csv preserves the complete robot input.

### 10.2 · control_interface

1. The 12 normalized float32 actions in [−1,1] specify three world translations at 24 mm per axis, three left-composed rotations at 0.15 rad per component and six absolute motor targets in instrumentation actuator order.
2. At 30 Hz, proprio has 36 entries and tcp and command have nine each, in metres and two rotation columns. IMU holds specific force and angular rate. See instrumentation.observation_shapes.
3. Touch reports positive mean and peak N. World resultant is finger-on-object. Centres use distal metres. Each map spreads normal loads over 36 mm. Average 40 or 80 solves per action.

### 10.3 · task_predicates

1. Require tray support, opposed acquisition and six sustained lift steps.
2. At the moving bottom face enforce 1–12 N, 65 Pa, 0.85 mm gap, local speed and 2.5 mm slide gates.
3. Require 95% per row, 97.5% mean, 2 s load, 0.34 m travel and six held withdrawal steps at least 16 mm clear with board load below 0.05 N.
4. Physical failure takes precedence over success. Timeout at step 955 only if neither terminal condition applies.

### 12.4 · observation_access

1. Reference inputs are the fitted prior, initial registration, command pose, touch and fingertip resultant. Keep object pose, true board force and scores in diagnostics.
2. For a prospective L1 run freeze this RH56 release, proprio observations, glove prior and reset law. Train residual control in 32 worlds over at least 100000 completed steps and three seeds. Record stops, recoveries, invalid samples and memory. Keep source pose labels out of the learner. This plan is unexecuted.

## Nominal diagnostics

Evidence from [nominal.json](nominal.json).

### 04.2 · solver_extensions

1. Check native force resultants against mj_contactForce over 963518 contacts. report.max_contact_check_N is zero.
2. Check report.max.overflow for truncated contact slots. Maximum overflow is zero.

### 07.1 · prototype_geometry

1. Instrumentation geometry confirms 135 free translations, an unactuated node map, zero node gravity compensation and no mocap.
2. Report records deformation to 33.028 mm minimum width and a positive minimum signed volume ratio. The separate study.release recovered 99.87% of compression.

## Robot limits

Evidence from [instrumentation.json](instrumentation.json).

### 10.1 · robot_feasibility

1. Reach without IK clipping and remain within all 18 simulated joint bounds.
2. All 12 sampled motor targets and actuator outputs stay within model limits. Force reached the limit on 54 channel samples. No continuous-time or physical margin claim.
3. Check unintended load and penetration in nominal.report.max against protocol.failure. They reached 0 N and 0.385 mm respectively.

## Controlled replays

Evidence from [replay.json](replay.json).

### 04.3 · numerical_validity

1. At 1200 Hz the replay completes with positive minimum J and all physical gates intact.
2. At 2400 Hz refine reproduces all six event steps with no warning or gate crossing. Compare absolute limits only.

### 06.3 · sensitivity_sweep

1. Soft at 90 kPa reaches 32.404 mm minimum through step 176.
2. Nominal at 118 kPa reaches 33.040 mm over the same window.
3. Firm at 150 kPa reaches 33.887 mm. All finish and the predicted ordering holds.

### 07.4 · prototype_controls

1. Compare no-contact to replay at unchanged reset and inputs. No grasp or erasure occurs.

### 10.4 · shortcut_controls

1. Reject wrong-length, non-finite and out-of-range commands before advancing.
2. Reject a deliberately inconsistent clock as a numerical fault.
3. Route excessive fingertip force to physical termination in slippery.

### 11.1 · reset_drive

1. Reset once per test and drive the robot with the recorded 899 actions. Nominal replay has 35960 ticks and the complete state hash matches instrumentation. Passive force checks remain true.

### 11.2 · success_replays

1. One nominal replay reproduces all six events and six final held clearance samples. See replay.snapshots and nominal.events.

### 11.4 · interventions

1. Removing contact prevents pickup throughout the command stream.
2. Multiplying finger friction by 0.04 causes overload at step 146 before pickup. Keep the failed episode.

### 12.1 · environment_api

1. The nominal reset and all observations fit the declared spaces. All 899 actions step successfully with 40 solves each.

### 12.2 · reward_termination

1. Potential changes reward approach, hold, lift, proximity and row coverage with time, effort and board-load costs. A separate +4 success bonus at withdrawal gives final reward 3.99945.
2. The physical failure penalty of 2 yields −1.99188 at the slippery stop. Terminated only.
3. Idle stays unclean and truncates at step 955 without the failure penalty. Truncated only.

## Failure reproduction and isolation

Evidence from [mixed.json](mixed.json).

### 11.3 · failure_replays

1. The repeated slippery episode reproduces the complete position digest through first failure at step 146. The preceding interval peak of 19.525 N rises to 29.986 N, beyond 24 N.

### 12.3 · fault_isolation

1. Reset only the stopped instance, retaining its terminal observation.
2. Reject a post-terminal action and reject a NaN after reset without advancing.
3. Check that the other instance is unchanged and then matches a separate control after the next step.

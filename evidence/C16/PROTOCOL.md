# C16 · Evidence and audit rules

This retrospective review uses the dual-arm configuration of [C16-ego-1.0](protocol.json). The event thresholds come from the archived report, `score.Judge.summary(require_pairs=True)` and `capture.aggregate`. They apply to one fitted clip. No pre-registration before trajectory fitting is claimed. The additional robot feasibility check compares each joint against the exact scene limits. It leaves the original task score unchanged.

## Event gates

Start with hands clear and a resting box at the [model pose](model.json). The mat lies at z=0. Positive x is right, positive y away and positive z up. F0 is reset. For frame k the state is at k/30 seconds, after 40k integration steps at 1,200 Hz or 80k at 2,400 Hz. Pre-integration loads are averaged over the interval ending at k, peak touch uses the largest per-digit sample. Angles in the trace are degrees. The fitted target is the componentwise median over the last 20 planar reference samples.

1. In F103–140 inclusive, left thumb normal load on the parcel and the summed left index, middle and ring load must both exceed 0.065 N in at least 70% of frames. Require at least six frames of summed right finger normal load above 0.065 N in F155–209. Generic touch cannot substitute for contact with the parcel.
2. Require yaw increase ≥16°, movement toward the operator >21 mm, final XY error ≤8 mm, yaw error ≤4°, maximum tilt ≤4° and centre elevation relative to half-height ≤3 mm. Require finite positions, velocities and touch, no dynamics warnings and peak digit touch <12 N. These two items decide task success.
3. For successful instrumented captures, require absolute mean vertical imbalance <0.002 N, mean table support during the turn >45% of weight and object-contact timing F1 >0.89. The support window uses pre-integration times in [103/30, 140/30) s. Active glove channels peak above 0.24 after normalization. Compare activity >0.22 against digit normal force >0.065 N. Glove counts give relative timing only.
4. Validate direct integration against batched positions with maximum absolute difference <10⁻⁶ in generalized coordinates. Compare stated task and support gates at both rates. Report force changes separately. Require no object drive, applied force, weld or pose update after reset. Replaying robot commands is allowed.

## Document audit

Each numbered item is a checked document element. The count is the number reviewed in full. An absent or contradictory definition violates the audit. These counts describe the specified scope. The [source](source.json), [inputs](inputs.json), [MJCF extract](model.json), [contact events](audit.json) and [video notes](../video/README.md) identify the configuration.

| Check | Items | Reviewed elements |
| --- | ---: | --- |
| 01.1 task_boundaries | 4 | 1. Resting box, hands clear. 2. Slide and rotate by left pinch. 3. End holding with a right brace. 4. Alternative paths, finger timing and grip strengths are allowed within the gates. |
| 01.2 operating_practice | 3 | 1. Episode 29 has left thumb onset F92, right ring activity F162–189 and a late reach toward tape. 2. Require opposition and bracing, without requiring a specific right digit or peeling. 3. Acceptable surface damage and operator approval of these alternatives remain open. |
| 01.4 acceptance_boundaries | 3 | 1. Motion and load gates above. 2. Prohibit external object actuation and interpreting finger self-contact as a hold. 3. An accurate endpoint with a missed brace fails, as does a stationary carton. |
| 02.1 material_models | 2 | 1. The sealed rigid parcel transmits grasp loads and torque with no denting. 2. Dry sliding and torsional friction on the mat resist motion. Deformation of tape, pads and packaging is excluded from this short turn. |
| 02.2 contact_constraints | 3 | 1. Left distal hulls close on the free box. 2. The underside may slide and yaw against the mat. 3. The right hand loads the end face during redistribution. No welded support. |
| 02.3 load_paths | 3 | 1. Left servos generate normal force and tangential traction for translation and torque. 2. The mat supplies upward reaction against gravity. 3. Right digit compression braces the new orientation. |
| 02.4 response_observability | 3 | 1. Removing hand contact should suppress free yaw. 2. A carried box would lose mat reaction, measured from contact impulses. 3. Missing right-hand force despite accurate XY identifies loss of brace. |
| 03.1 model_scope | 3 | 1. Two 6+22 joint chains realize grasp changes. 2. Six free box velocities allow slipping, lifting and tipping. 3. Rigid contact resolves load transfer without a material damage model. |
| 03.3 model_limits | 3 | 1. No denting or tape separation. 2. Monocular geometry and occluded digit poses are uncertain. 3. Independent drives and uncalibrated glove channels restrict hardware claims. |
| 04.1 solver_coverage | 3 | 1. MuJoCo 4.1.0 implicitfast, Newton, elliptic friction, 35 iterations and tolerance 1e−9. 2. Native touch volumes and contact-pair forces resolve load transfer with different specificity. 3. Local mounts and joint drives approximate tendon coupling. No solver fork or GPU path. |
| 05.1 parameter_units | 4 | 1. Assumed 0.168 kg mass and 8 mm downward COM offset affect support and tilt. 2. Sliding inputs 1.27, 0.345 and 0.34 at tips, carton and mat affect slip before mixing. 3. Joint limits in radians and efforts in N·m bound contact generation. 4. Integration step and contact time constants in seconds affect overlap. |
| 05.3 parameter_confounding | 2 | 1. Higher grasp force and higher friction can both increase traction. 2. An assumed 170 mm length sets scale, while focal length and distance also change projected size. Same-clip fits cannot separate these factors. |
| 07.2 prototype_parameters | 2 | 1. model.json defines rest pose in metres and wxyz, inertia in kg·m², collision half-sizes, friction and drive limits. 2. The protocol fixes control order, step and plan hash. |
| 09.2 visual_assets | 2 | 1. The linked Menagerie robots use custom mounts and distal collision hulls. 2. Tape shares the rigid carton transform. Its appearance does not add a collision mechanism. |

## Interface

1. Accept 56 normalized values in [−1,1] at 30 Hz, left then right. Absolute travel caps are 0.107 rad for arms and 0.175 rad for fingers per period. Residual mode ramps corrections over 40 commands with per-side scales 0.025 rad × 3, 0.052 rad × 3 and 0.115 rad × 22. Clip both to model ranges.
2. Positions, rates and controls each have shape (56,) in rad, rad/s and rad. Touch has shape (2,5) in N and phase (1,). Proprioception excludes reference glove signals and object state. Vision adds RGB. State adds privileged pose (1,7), velocity (1,6) and paired loads (1,2,5).
3. Score opposition during transport and right bracing at the end. Apply the motion and safety gates independently. The shaping reward weights tracking by 0.60 and grip by 0.34 with penalties for action changes and peaks above 6 N. At the last transition add +20 for success or −8 for failure. A numerical fault returns the last good observation and −50. The task has no timeout truncation.

The 10.2 audit covers items 1 and 2. The 10.3 audit covers event gates 1 and 2 and interface item 3.

## Execution audit

The populations below are runs, pairs or probes, as specified. Each mismatch to the stated expectation is a violation. See [replay](replay.json), [audit](audit.json), [trace](trace.csv), [sweep](perturbation.csv) and [recount](recount.py).

| Check | Tested | Expected observations and results | Violations |
| --- | ---: | --- | ---: |
| 04.2 solver_extensions | 1 | The native contact model should transmit motion while the mat retains support. Baseline passes task and support gates, with 1.404 N mean support during turning. | 0 |
| 04.3 numerical_validity | 2 | Full and halfstep meet the event, support and batch criteria. Zero warnings. Hand–object peak overlap 0.062 and 0.054 mm. This tests event agreement only. | 0 |
| 06.3 sensitivity_sweep | 289 | Check input, verdict and numerical status for nominal and six groups of 48. All present, including 50 task failures. No pass-rate gate. | 0 |
| 07.1 prototype_geometry | 2 | Verify a free box on a passive mat and two reachable contact faces. The baseline trace shows left opposition followed by right loading. Model nq=63, nv=62, nu=56, no equality or mocap bodies. | 0 |
| 07.4 prototype_controls | 1 | Same initial pose and command bytes, robot–parcel contact cut. Expect zero hand load and loss of rotation. Both observed. | 0 |
| 10.1 robot_feasibility | 4 | Test reach through both hands, joint positions within exact MJCF ranges, bounded controls and efforts, and no contact outside robot–parcel and mat–parcel pairs. Reach, commands/efforts and contacts pass. Five joints cross bounds, 6,376 samples over 4,064 steps. Peak excess 0.00017617 rad. See replay.robot_checks. | 1 |
| 10.4 shortcut_controls | 3 | Reject bad actions before stepping, stop on an injected numerical warning and reject a physically incomplete grip without a numerical warning. See replay.isolation and gym.failure. | 0 |
| 11.1 reset_drive | 3 | Full, halfstep and nocontact use the reference start and robot-only controls. Check time at every substep, absence of applied forces and state agreement against archived traces. | 0 |
| 11.2 success_replays | 1 | Reproduce one complete reference, including opposition, motion, brace and terminal conditions. The same trial via Gym is a consistency check. | 0 |
| 11.3 failure_replays | 1 | Medium 813 misses right bracing. No right load from F155, first impossible to reach the six-frame threshold after F204. Original, replay and Gym agree. | 0 |
| 11.4 interventions | 1 | Matched collision cut predicts neither opposed grasp nor transfer. No counterfactual task success or numerical stop. The multi-input 813 disturbance is excluded. | 0 |
| 12.1 environment_api | 3 | Check state, vision and proprio observation spaces with reset and stepping. The 320×180 RGB check covers eight steps. Gymnasium warns of unbounded continuous observation ranges. | 0 |
| 12.2 reward_termination | 3 | Stationary, zero residual and disturbed episodes reach 209 steps with finite rewards, termination and no truncation. Only the reference succeeds. | 0 |
| 12.3 fault_isolation | 3 | Reject stepping after the injected warning, retain terminal data through reset and allow the neighboring instance to complete. The injected warning tests software, with no claim of a natural solver fault or distributed execution. | 0 |

A second calibrated camera, measured mass distribution, finger calibration and independent starts are needed to test transfer. No quantitative independent validation, optimization budget or policy benchmark is attached.

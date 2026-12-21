# C13 evidence audit

This is a retrospective self-assessment. Counts in the first table are **documentation items** checked against the case brief, model inventory and engineering protocols. Each listed population item was examined once. A missing item would be a violation. Numerical thresholds come from [native.json](native.json), not fitted to the trial outcomes. The second table distinguishes runs, pairs and software probes. The [source list](inputs.json) gives hashes of the original case, runner and data. No external review or bench measurements are included.

## Design

| Check | Items | Population | Audited finding |
| --- | ---: | --- | --- |
| 01.1 | 4 | Initial state, goal, end state, alternatives | Start at frame 260 with a free plug between the fingers. Seat it while held. Finish with the hand withdrawn and plug stable for 15 ticks. Any approach path and opening schedule satisfying the gates are allowed. |
| 01.2 | 3 | Observed practice, engineering requirement, open decision | The recorded right wrist markers separate after the approach. The simulation requires unloading after seating, with no particular marker trajectory. Whether the real connector needs a latch or pull test is unresolved. |
| 01.4 | 3 | Success, failure, shortcuts | Use the event and dwell criteria below. Reject early release, jam, unseating or guard violations. Forbid object drives, external forces and hidden fixture coordinates in the actor. See native.json and the negative controls. |
| 02.1 | 3 | Plug, interface, tail | Rigid nose and walls transfer compressive load. Frictional pads support weight until release. Ball-joint springs and damping approximate passive bending and twist. Plastic damage, adhesion and conductor behavior are excluded. |
| 02.2 | 4 | Pad pair, rim, floor, free tail | Two pads pinch the handle. Four separate wall contacts constrain lateral motion. A seat takes vertical load. Ten passive links can move under gravity and contact, with no far-end constraint. No object weld is permitted. |
| 02.3 | 3 | Transport, descent, release | Jaw drives create normal load and friction carries weight. The arm lowers the plug in −Z and a lateral error loads the rim. After opening, the fixed floor supports the plug in +Z. Residual cable motion can disturb seating. |
| 02.4 | 3 | Support, alignment, retention | At fixed commands reduce friction and look for earlier plug–TCP separation. Offset the estimated port and look for a wall force peak. Freeze the release cue and compare hand load and clearance. These readings come from contacts and state, independently of the command. |
| 03.1 | 3 | Arm, plug, cable | Six arm joints and two coupled sliders preserve the bounded grasp. A free rigid plug allows slip and jamming. Ten 8 mm ball-jointed links capture local sag in the CPU contact solver while omitting long-span loading. |
| 03.3 | 3 | Contact geometry, tail, sensing | Approximate 12 × 15 mm nose and 15 × 18 mm aperture omit real tolerances. Truncation removes cable routing loads. Optical tactile images are generated proxies and measured pad delays are unknown. |
| 03.4 | 2 | Numerical verification, independent bench plan | Replay equal-duration tapes at 1200 and 2400 Hz. Reject changes in success, any safety breach or depth outside 15.4–16.6 mm. Independently gauge the port and instrument slow insertion and slip onset with the rejection rules below. The bench test remains a plan. |
| 04.1 | 3 | Rigid contact, joints, integration | MuJoCo 4.1.0 with native Newton solver, elliptic cone and implicitfast integration. Rigid floor and wall contacts approximate seating, passive ball joints approximate tail compliance. No kernel extension or physical latch. |
| 05.1 | 5 | Friction, depth, tail, controller, integration | Pad friction 1.45 (dimensionless) affects grip. Seat depth 16 mm sets stroke. Each joint uses 0.00135 N·m/rad and 0.000027 N·m·s/rad for sag and damping. At 30 Hz the 8 mm per-axis command bound limits motion. At 1200 Hz peak contact forces depend on integration step. |
| 05.3 | 5 | Camera, grip, delay, port, tail | Single-view scale and occlusion confound extrinsics. Preload trades against sliding friction. Marker timing mixes sensor lag and jaw motion. Hidden chamfer affects apparent depth. A projected centerline cannot separate twist and out-of-plane bending. |
| 05.4 | 5 | Five calibration groups from the original C13 report §5 | Independent targets must average ≤12 px error and ≤1 frame lag. Compare load-cell slip onset at several pinches with ≤20% error. Step an indenter and reject variable lag or delay above 1/30 s. Gauge slow seating in 15.4–16.6 mm. Compare stereo tip sag under cantilever loading and twist with ≤5 mm error. These are proposed rejection rules. |
| 09.2 | 3 | Robot, plug and socket, surrounding scene | The YAM file hashes and MIT source revision are in yam.json. Colors, drive gains and carriage contact boxes were adapted. Plug and socket use contact primitives with decorative gold pins. Neighboring connectors and the parked left arm reproduce context from Xense. Surveyed geometry is unavailable. |
| 10.2 | 4 | Actions, sensors, units and frames, timing | See native.json §action and §observations. Seven float32 commands in [−1,1] specify world position increments, rotation-vector increments (0.035 rad per axis) and one absolute jaw target broadcast to both sliders. RGB is uint8. TCP positions use world metres and two rotation columns. Two 3D forces use world N averaged over 40 substeps at 30 Hz. |
| 10.3 | 4 | Hold, seating, release and clearance, failure | Apply the event predicates below and native.json §task_gates independently of reward. Depletion of the recording is distinct from timeout. |
| 12.4 | 3 | Inputs, exclusions, planned tier | The native actor uses head and right wrist RGB, TCP, previous command and two pad forces. Exclude fixture perturbations, plug pose, seat force, judge and recorded pixels. A future L1 launch would use this YAM configuration with 32 worlds, ≥100,000 complete transitions, ≥3 completed seeds and recovery share below 0.001. No such launch is reported. |

## Predicates

World +Z is up. Start the free object at (0.516, 0.007, 0.094) m relative to a fixed world frame, with nominal port (0.505, −0.070, 0.055) m. Apply the seeded offsets in [trials.csv](trials.csv). The 26.48 g workpiece includes an 18 g handle, 6 g nose, 0.9 g strain relief and ten 0.158 g links. Nose and tail sliding friction coefficients of 0.38 and 0.48 are design inputs. Each tail link has radius 2.55 mm, pitch 8 mm and a 1.2 rad joint limit. Integration uses 35 Newton iterations maximum and tolerance 1e−10.

1. Both pad window means must exceed 1 N to establish holding. Before seating, separation above 7 mm or four missed holds ends the episode.
2. Seat while held. At the nose, each lateral error must be ≤1.65 mm, |yaw| <0.095 rad, tilt <0.055 rad, depth 15.4–16.6 mm and mean seat load >0.1 N.
3. After seating require all hand loads together to stay below 0.05 N mean and 0.12 N peak with opening ≥27 mm. With the plug still seated and free, require withdrawal ≥35 mm, speed <9 mm/s and spin <0.16 rad/s for 15 consecutive steps.
4. Penetration >1.9 mm or unintended load >3 N takes precedence over physical failure. Jam occurs above 16 N seat or 10 N wall load. If seated and no longer held, depth below 10 mm or loss of alignment fails. Timeout occurs after 278 steps without a terminal event.

The reward combines alignment, insertion and withdrawal potential changes, load and action penalties, a 0.001 step cost, +10 for success and −5 for failure. The judge determines the event separately. A penetration stop is an invalid mechanical intervention even when correctly detected by the episode API.

## Simulation

Read [trials.csv](trials.csv) by condition and seed, [replay.json](replay.json) by action key or mixed test, and [replay.py](replay.py) for the actual probes. Every item in each population was examined. Only the stated violations enter the manifest. The two sampled clocks, 1200 and 2400 Hz, test the same model with identical input tapes for the refinement pairs alone.

| Check | Items | Population | Test and observations | Violations |
| --- | ---: | --- | --- | ---: |
| 04.2 | 32 | Native contact adequacy | Each CEM run must show a loaded seat while held, free withdrawal and the full dwell under native passive mechanics. | 0 |
| 04.3 | 8 | Matched refinement pairs | Same actions, start and duration at both rates. Both must pass the original geometry, contact and terminal limits. This only checks the seating decision. | 0 |
| 06.3 | 32 | Joint sensitivity sample | For each CEM seed verify the randomized start, fixture displacement and friction and retain outcome, peak and drift. This tests response coverage over design perturbations, with no inferred prior distribution. | 0 |
| 07.1 | 3 | Robot, plug, cable | See inputs.json model. Eight robot drives, one free object, ten bend joints and zero workpiece actuation. Replay checks the transmission, no weld or mocap, no external loads and nonzero passive tail motion. | 0 |
| 07.2 | 3 | Reset, solver, operative parameters | See native.json initial, solver and gates, inputs.json model, and the mechanical assumptions below. Reset parameters and solver clock are compared to the run at replay. | 0 |
| 07.4 | 6 | Matched friction pairs | Same CEM action prefix and initial geometry. At 1% pad friction require earlier loss before seating with the grasp-loss gate crossed and no penetration stop. | 0 |
| 10.4 | 5 | Three invalid actions, clock fault, physical jam | The mixed test must reject wrong shape, NaN, excessive action and a deliberate clock discontinuity. The offset test must independently identify a rim jam for seed 730100. | 0 |
| 11.1 | 94 | All native tapes | Check reset, drive hash, 30 Hz control, 40 or 80 physics ticks, passive object and time mapping at every control boundary. | 0 |
| 11.2 | 32 | All CEM starts | Match entry, seating while held, release and withdrawal in order. Require original terminal metrics and the 15-tick dwell. | 0 |
| 11.3 | 22 | All negative controls | Reproduce first stop reason and tick for every low_friction, offset, open and blank_rgb replay. A penetration stop must be distinguished from loss of grasp, wall jam and truncation. Reproducing a guard stop does not validate its physics. | 0 |
| 11.4 | 18 | All mechanical intervention pairs | For each matched CEM success, predict early release under open jaws or reduced friction and a jam under +6 mm bias. Require the predicted event without a guard violation. Three open controls exceed 1.9 mm first. All 18 stay in the denominator. | 3 |
| 12.1 | 94 | Gymnasium replay | Reset and step each tape through the proprioceptive interface. Check every observation against its declared space, all normalized actions and clocks. No vision inference during this check. | 0 |
| 12.2 | 78 | All ordinary episodes | Exclude the 16 fixed-duration refinement runs. At each step compare reward with the reported metric. Check episode return, terminal event and truncation against the ledger. Only timeout truncates. | 0 |
| 12.3 | 3 | Interleaved worlds | Test independent reset while the neighbor continues, preservation of a terminal observation and isolation of a rejected clock fault. Only two local instances were tested. | 0 |

For 07.3 the measured quantity is the **minimum terminal nose depth in mm** over the 32 CEM starts. Compare with the protocol's inclusive 15.4–16.6 mm band. The per-trial test also checks every upper bound. This is a diagnostic response to the simulated descent. It is not a port measurement.

The proprioceptive interface uses float32 arrays. TCP and previous command have shape (9,), joint positions and rates (16,), state (20,), opening (1,), pad maps (2,4,4), pad forces and moments (2,3) each. The archived software probes in [replay.json](replay.json) report the exception types and neighboring world's final step. They do not demonstrate distributed fault tolerance.

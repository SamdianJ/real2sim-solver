# C10 · Stone · Opening a folded tray and packing six cartons with two grippers

Technical report v1.1.0 · [中文](REPORT.zh.md) · [JSON Schema](case.en.schema.json) · [Case record](case.en.json) · [Catalog](../../README.md)

## Finding and scope

The current runner uses MuJoCo 4.1.0. The archived films and sweeps retain the 3.17.0 clock. See the [4.1 migration and Newton / MJWarp GPU report](../../runners/stone/GPU.md).

The archived runner defaults to sat_bidir. The sat_edges_ridge_grouped experiments used a separate build. See the [cross-team assessment](ACCEPTANCE.en.md).

**Targeted checks**　MuJoCo 4.1.0 and Newton with MJWarp both open the tray and deliver six cartons with passive gussets and simulated contact forces. The CUDA training path includes local contact corrections.

**Key evidence**　Two related successes and three failures were each checked on 4.1 CPU and GPU. The frozen opening policy went from 60/64 on 3.17 to 59/64 on the same 4.1 held-out starts.

**Current limitation**　Die line and measured loads are missing. The final row spreads too little and bridge compression approaches the limit. Single-precision contact near grazing remains uncertain.

**First measurement**　Inspect a flattened tray for diagonals and glue lines, then synchronize fold angles, opening loads and residual deflection.

> Physical validation inconclusive, real samples 0, RL tested.

## 1 Task

Draw the top folded tray from the stack and move it to the work area. Spread the short ends from inside. Observe the corners unfolding, the long sides rising first and the rebound on release. Place five cartons, make a gap, then insert the sixth at an angle. Straighten the row and withdraw both hands. The cartons must stand unsupported by the hands.

**Initial conditions**　The tabletop is z=0. Positive x points right and positive y away from the operator. There are 11 folded trays on the left and two rows of 5 cartons on the right. Time starts after 0.48 s of settling. Five references share seed 0 and one initial pose. The film shows success. The other references are the related timing fit paced and three failure demonstrations. The successful pick order is 0, 5, 1, 6, 2, 7 with zero-based indices.

**Boundary and actuation**　Each wrist has three translations, three rotations and a gap command. Only wrist and gripper increments enter at 25 Hz. Integration determines the actual gap, contact loads, wall angles and carton poses. Proxy geometry checks reach. The white arms in the film are illustrative. Timeout is 200 s. All trays and cartons have free roots. The table is finite and gravity acts along −z.

![Archived simulation keyframes](../../evidence/video/C10.jpg)

[Video source](../../evidence/video/C10.mp4) · [Frame clock](../../evidence/stone/success-clock.csv) · 159.2 s · 12.5 fps · Included video

The success rollout has 1,990 frames at 12.5 fps. Frame i maps to control step min(2i,3977). Time starts after settling. The final frame at 159.12 s shows simulation time 159.08 s.

[Chinese stage subtitles](../../evidence/video/C10.zh.vtt) · [English stage subtitles](../../evidence/video/C10.en.vtt)

## 2 Entities and state

| Entity and state | Class | Standardization, drawings, material and unknowns |
| --- | --- | --- |
| **Two wrists and gripper linkages**<br>Wrist pose, rate, driver angle, actual gap and torque | Articulated rigid | **Model**　2F-85 is a candidate standard part Public linkage meshes and reconstructed wrist limits, with an 85 mm maximum gap<br>**Physics**　Rigid links and torque-limited closed chains<br>**Open**　Hardware identity, full arm motion and backlash |
| **Four finger pads**<br>Normal load, slip and contact patch | 3D tet | **Model**　Replaceable parts on the jaws Approximately 37.5 × 22 × 8 mm without measured drawings<br>**Physics**　Presumed compliant grip layer approximated with finite pads and soft contact<br>**Open**　Texture, wear and pressure distribution. No tetrahedral mesh is solved |
| **Target tray and primary creases**<br>Free pose, four fold angles, aperture and deck reactions | 2D shell | **Model**　Custom die-cut tray Assumed crease spacing of 450 × 250 mm, height 52 mm, walls 3 mm and deck 4 mm<br>**Physics**　Printed board with a rigid deck and passive folds<br>**Open**　Die line, grain, moisture and deck warp |
| **Four diagonal gussets**<br>Diagonal angle, seam extension and self-contact | 2D shell | **Model**　Integral corner pieces Corner pieces are visible in wrist views. Triangular flaps are modeled at 1.5 mm thickness<br>**Physics**　Folded board transferring load through compliant seams<br>**Open**　Glue lines, tab layout and peel strength |
| **Two long walls**<br>Local rotations, midpoint bow and residual deflection | 2D shell | **Model**　Part of the tray Per wall the lower 24% is continuous, with 6 upper cells and 13 massive triangular collision facets<br>**Physics**　Elastic root and bending between neighboring facets<br>**Open**　Local buckling and permanent dents |
| **10 reserve trays**<br>Settling, entrainment and relative slip | 2D shell | **Model**　Stack of similar trays Estimated stack count. Each reserve tray uses four hinges<br>**Physics**　Board-to-board frictional contact<br>**Open**　Preload, thickness variation and compaction |
| **10 loaded cartons**<br>Pose, tilt, upper and lower compression and handoff history | 2D shell | **Model**　Unconfirmed product size Assumed envelope of 78.74 × 238.76 × 344.17 mm and mass of 0.84 kg per carton<br>**Physics**　Combined shell and payload inertia with four passive sliding surfaces for compression<br>**Open**　Fill state, center of mass, crushing and bag movement |
| **Bench and near edge**<br>Support loads, moments and edge clearance | Rigid | **Model**　Fixed fixture 1.8 × 0.736 m with the near edge at y=−0.350 m<br>**Physics**　Assumed rigid surface and dry friction<br>**Open**　Flatness, surface coating and friction |

## 3 Physics and response

**Action, loads and response**　Interlayer friction controls whether lower trays follow the draw. Outward pad forces on the ends tension the gussets and raise the long walls. Their midpoints bow under load and rebound. Pad friction carries each carton until its load transfers to the deck. Six nominal widths total 472.44 mm against about 447 mm of clear span. The 25.44 mm difference depends on assumed dimensions. Insertion involves wall bow, rotation of adjacent cartons and side compression. After loss of grip, the remaining supports determine tipping, bridging or a fall.

**Model**　The earlier four panels had springs on differences between adjacent fold angles, favoring synchronous rotation. Trapezoidal ends now transfer force through diagonal flaps and zero-rest-length seams at 1800 N/m and 0.55 N·s/m, with passive restraint near 1.2 mm. For angular offset u about the midpoint of two wells and half-spacing h, V=k(u²−h²)²/(4h²). Add viscous damping, dry friction and overfold resistance. Facets along the upper walls have internal ties with restraint near 0.9 mm. Upper and lower carton travel is 16.5/11 mm with stiffness 2200/1700 N/m and damping 9/12 N·s/m.

**Omitted effects**　Entity classes describe the dominant physical response. The solver uses reduced facets, hinges and contacts. The deck can slide and rotate as a rigid body. Grain, plastic damage, moisture, glue failure, contents shifting, pad aging and arm servo delay are omitted. Damage limits and long-term creep remain unknown.

### Proposed solver work

| Layer | Target | Proposed change | Regression check |
| --- | --- | --- | --- |
| Configuration · implemented | Gussets, wall bending and pad friction | Use native Newton, elliptic cones and implicitfast. Replace adjacent-angle coupling with internal ties and passive folds. Control at 25 Hz and integrate at 0.5 ms. | Check 38 local conditions, seven step sizes for four traces, opening work and six handoffs. Keep friction fixed across trajectories. |
| External adapter · diagnostic | Rapid contact and peak seam stretch | The hold2 rule samples speed each control interval. If estimated step travel exceeds 1/8 of board thickness, the whole system switches to 0.25 ms. Return after three low-speed intervals with identical wrist targets and gates. | Compare seam errors, impulse, events and extra substeps for identical commands. Published transitions use fixed steps. |
| Kernel · conditional proposal | History-dependent creasing and anisotropy | Use cyclic loading to separate geometry and elastic error. If residual angles persist, try a history-dependent passive law. Consider kernel changes only if existing interfaces cannot integrate it stably. | Check loop area, residual angle, unloading work and mesh refinement on the same coupon, then rerun the three failures and their controls. |
| Verification · recomputed | Missing fill or premature stopping | Rebuild cone forces and Hessians at eight task starts. Check step, gain or gradient before each skipped factorization. | Check 23,851 stopping decisions. Re-solve 320 directions in double precision, with maximum normwise backward error 1.88e-09. |
| Adapter · checked | Polynomial stiffness and wrist sensors | Import the layout from an in-memory copy into Newton. Verify the mapping and integrate the original compiled MJCF with all physical geometry. | Check 28 parameter arrays, joint order, four sensors and 78 explicit contact pairs. |
| CUDA kernels · checked | Newton directions and degenerate convex contacts | Rebuild the Jacobian support graph on every forward and refresh numerical values on every iteration. Assess native and corrected contacts separately. | Compare against dense solves, 17 frozen poses and 170 offsets. Audit substep handoff, external force and impulse. |
| Contact · checked | Interrupted grips and reversed normals during exploration | Detect reversed witnesses from current geometry. Retry eligible small-hull pairs along multiple initial directions. Preserve the original contact tolerance, opposing loads and seating gates. | The earlier correction passed 26 of 97 grip fixtures. The current one passed all 97 and 970 signed offsets. Two additional exploration cases passed with 20 offsets. |
| Contact · checked | Spurious penetration between neighboring cartons | For eligible mesh contacts exceeding a projection bound, test face normals and edge cross-products independently. Only accept a consistent retry. Keep the 1.6 mm rejection limit. | The three incidents showed about 6.89 mm on native EPA and 3.70 to 4.74 µm by double-precision geometry. Three presets replayed 45 poses each. Three experimental variants tested 117 each. All retained every row at the six genuine over-limit poses. |
| Parallel worlds · checked | Empty solver work and divergent collision tests | Rebuild structure at every substep and retain all fill. Group broad-phase tests over at most 32 worlds. | At 33 and 64 worlds, compare all candidates and contacts with native NXN on three starts per size. Check complete episodes per world. |
| Contact · rejection replay | False depth alarm and reversed normal during learning | Reproduce each rejection in the full scene. When an independent separating axis test confirms overlap, reinitialize GJK/EPA while retaining frame, penetration and force checks. | Across 50 poses the depth fixture retained all native clipped rows. In the reversal fixture the original normal dot product changed from -0.999987 to 1.000000. Local collision tests only. |
| Contact · underestimated depth | Shallow EPA witness between nearly parallel thin meshes | Apply the same separating-axis and second-search criteria to overestimates and underestimates. Match all clipped points to the CPU manifold, then check the ideal convex surface independently. | Replayed both learn14 rejections. The four-point manifold agreed within 0.036 µm on position. CPU and GPU surface errors of 20.67 and 20.66 µm both failed the 2 µm check. |

## 4 Interaction stages and forces

| Stage and source clock | Command | Interaction force | Expected response and readout |
| --- | --- | --- | --- |
| **Draw the top tray**<br>0–6.68 s | Engage the lip and pull toward the near edge | Left pad pulls toward −y against friction and support from the stack | Expose the lip with little entrainment<br>97.1 mm loaded draw, nearest reserve moves at most 0.35 mm |
| **Transfer and set down**<br>6.68–18.28 s | Pinch the rim, lift, turn and lower | Tangential pad forces oppose gravity until the table takes the load | Tray clears the stack and lies flat<br>About 0.613 m carried with 2.48 s of continuous airborne support |
| **Spread the ends**<br>18.28–23.24 s | Insert both hands and follow outward arcs | Opposing horizontal loads tension the flaps and rotate the long sides | Long walls rise first, then the ends cross the barrier<br>Audit records 2.512 s of simultaneous loading and a peak 26.37° lead of mean long-wall angle |
| **Bow the sides and release**<br>23.24–39.6 s | Press the middle of both long walls from inside, then back off | Outward pad forces oppose elastic root moments | Centers bow outward and rebound. Empty tray stays open<br>Peak bow 12.40/12.41 mm, longest hands-free open interval 10.8 s |
| **First handoff**<br>39.6–55 s | Lift the first carton and release it onto the deck | Upward friction gives way to deck support while lateral reaction moves the tray | Carton seats while the tray can slide<br>Lift at 44.46 s, handoff at 53.21 s and about 44.5 mm of tray travel |
| **Place four more**<br>55–124.88 s | Alternate stock rows and unload one at a time | Pad support, lateral compression and upward deck reactions | Keep earlier cartons upright through five handoffs<br>Further handoffs at 69.31, 90.26, 103.41 and 123.28 s |
| **Widen the gap**<br>124.88–130.4 s | Push the upper parts of the first two cartons with the left hand | A lateral push creates a moment about the foot, opposed by gravity and friction | Top clearance increases and may close on release<br>Nominal top gap grows from 38.51 to 135.57 mm before local compression corrections |
| **Insert the last carton**<br>130.4–148.24 s | Lift the sixth carton, tilt into the gap and lower | Neighbors and rim compress the sides. Tangential friction opposes insertion | Mouth compresses as weight transfers onto the deck<br>Lift at 135.34 s and sixth handoff at 145.23 s |
| **Straighten and withdraw**<br>148.24–159.08 s | Straighten the row and wait with grippers clear | The table carries gravity loads through the cartons and deck | Stable stock and a compact upright row of six<br>No hand contact for the final 0.8 s. Mean table support is 50.695 N |

## 5 Calibration and rejection

| Parameter and units | Prior and response | Video constraint | Additional excitation | Reject if |
| --- | --- | --- | --- | --- |
| **Stack friction and preload**<br>1, N | Assume friction 0.48 with unknown preload<br>Draw onset and entrainment | Relative marks show slip. Preload and friction are confounded | Weigh trays, vary preload and reserve a stack height for validation | Slip trend or entrainment direction reverses in the held-out stack |
| **Pad friction and grip force**<br>1, N | Pad coefficient 0.90 with unknown actual normal force<br>Lift, slip and contact loss | Gap and relative motion are visible. Mass and friction are inseparable | Measure unloaded gap and reduce grip under known weights | A shared grip curve fails to predict slip order on independent loads |
| **Crease stiffness and loss**<br>N·m/rad, N·m | Short-end k=0.15, long walls scaled by 0.52, friction loss 0.012<br>Breakover, refolding and self-holding | Rebound is visible. Angular speed alone cannot identify torque | Cycle a coupon at several speeds and measure residual angle | Torque at fixed angle and speed depends systematically on history |
| **Gusset layout and seam stiffness**<br>mm, N/m | Assume 1.5 mm tabs and 1800 N/m seams<br>Lead of the long walls driven by the ends | Blue-band visibility constrains order, with occlusion and camera pose effects | Inspect a flattened tray and glue lines, then track both corners under measured load | No corresponding load path or lead requires interpenetration |
| **Wall bending and residual bow**<br>N, mm | Six-cell discretization with unknown board stiffness<br>Midpoint bow under load | Perspective and bending are mixed in a single view | Clamp the deck and use stereo on centered and offset load cycles | Bow fails to converge on refinement or measured rebound reverses |
| **Table friction and tray mass**<br>1, kg | Assume surface coefficient 0.44 and deck mass 0.085 kg<br>Tray displacement and yaw at first handoff | Known mark spacing gives travel, with unknown impulse | Measure tray drag, carton sliding and first handoff separately | Matching the observations requires switching friction between phases |
| **Carton thickness, weight and compression**<br>mm, kg, N/m | Assume width 78.74 mm, mass 0.84 kg and stiffness 2200/1700 N/m<br>Gap, insertion force and closure | Top gap is visible. Local crush and global tilt are hard to separate | Weigh and compress both sections, holding out an insertion angle | Insertion requires excess travel, deep penetration or hidden support |
| **Drift after withdrawal**<br>mm, s | Score over 0.8 s and observe 30 s more<br>Slow rebound and delayed instability | Clip length limits drift estimates | Extend recording with synchronized deck load | Immediate collapse on withdrawal or sustained loss of deck support |
| **Grip loss and secondary supports**<br>s, N | Simulated contact history and edge geometry<br>Tipping, bridging and free flight | Order is visible. Occlusion hides load paths | Use a low catch fixture with synchronized images, wrist and bench reactions | An integrity violation precedes the event, bridging lacks sustained support or contact remains in free flight |

### Proposed acquisition channels

Use the proposed minima for planning. Set the actual sample rate after bandwidth, anti-aliasing and synchronization checks.

| Signal | Unit | Min Hz | Instrument | Sign and definition |
| --- | --- | --- | --- | --- |
| Draw displacement<br>`draw_y` | mm | 120 | Overhead markers and scale | Top tray displacement toward the near edge relative to the next layer is positive |
| Right jaw gap<br>`gap_r` | mm | 250 | Jaw encoder and gauge blocks | Measured pad separation, positive on opening. Log the target separately |
| Pad normal force<br>`pad_n` | N | 1000 | Thin force transducer | Positive into the object, separate for each finger and wrist |
| Wrist vertical force<br>`wrist_fz` | N | 1000 | Two six-axis wrist transducers | Rotate into world axes, tare tool weight and count upward load on the object positive |
| Wall fold angle<br>`fold_q` | deg | 240 | Stereo fiducials | Zero when folded inward, increasing to 90° upright on each wall |
| Crease torque<br>`fold_m` | N·m | 1000 | Torquemeter and angular encoder | Subtract fixture gravity torque and count opening torque positive |
| Short-strip delay<br>`lag` | s | 60 | Synchronized wrist RGB | First sustained crossing at or below 20% for at least 0.12 s. Subtract long from short and flag censored events |
| Midpoint bow<br>`bow` | mm | 240 | Three-point stereo tracking | Project into the tray frame. Outward distance from the endpoint chord is positive |
| Carton compression<br>`compression` | mm | 500 | Platen displacement gauge | Unloaded minus current width for each upper and lower section |
| Deck support<br>`deck_fz` | N | 1000 | Segmented force plate | Upward reaction is positive. Tare the empty tray and synchronize with pad loads |
| Carton tilt<br>`tilt` | deg | 240 | Synchronized multi-view markers | Unsigned angle between carton axis and world up, zero when upright |
| Edge clearance<br>`edge_y` | mm | 240 | High-speed side view | Near-edge y minus carton-center y, positive beyond the edge |

## 6 Acceptance criteria

### 6.1 Task feasibility

Integrate continuously from the same reset. Require a loaded draw exceeding 50 mm, at least 40 ms of opposing load and at least 160 ms of hands-free opening. Each carton needs grip, lift and carry, with both pads still contacting during at least 8 ms of deck support at 30% of weight or more. Six cartons must fit the deformed lower footprint, with gap below 1.5 mm, support above 45% of weight, tilt below 4° and walls within 8° of upright. Require alignment, compactness, low speeds, upright stock, a flat tray and clear hands for 20 consecutive steps.

### 6.2 Physical VVUQ and dynamics

| Dimension | Check |
| --- | --- |
| Verification | In the 3.17 archive, replay five references from normalized actions and check 15,301 transitions. Reintegrate independently from XML. Four primary traces retain their mechanisms in all 16 runs at 0.25, 0.3125, 0.4 and 0.5 ms. The falling carton center still differs by up to 47.01 mm from nominal. All four violate limits at 1 ms. Of 38 local tests, 5 violate limits. At 0.5 ms, refinement from 6 to 12 cells gives peak bow near 12.38–12.46 mm. On 4.1, independent CPU integration reproduces all 15,302 transitions. GPU checks compare scorers per transition and check degenerate contacts against double-precision geometry. Reconstruct the constraint equations and verify 320 sampled Newton directions and 23,851 stopping decisions. |
| Validation | Video supports part of the response. When the long blue strip reaches 20% of baseline in the template left wrist, remaining short-strip fractions are 75% in the recording, 0% in the older model and 78.3% with gussets. Lags are 0.90, 0 and 1.76 s. Of 97 additional recordings, all 38 with both wrists measurable show the long side first. The final top-to-rim span ratio of 1.025 falls below 1.119–1.276 in 12 held-out examples. Physical validation is inconclusive without bench loads, independent review and public source recordings. |
| Uncertainty Quantification | In the 3.17 archive, the project uses Uncertainty Qualification to bound applicability. Across 16 seeds with paired initial conditions and parameters, assumed ±1% and ±8% spreads give 96 runs, with 73 matches, 2 other valid outcomes and 21 rejections. At ±1% both fixed actions and feedback are tested. At ±8% only feedback is tested. Counts include all rejections and cannot establish production probabilities. On 4.1 CUDA the optimized native-contact path delivered the first carton in 19/20 windows, the corrected path in 20/20. Floating-point reductions may differ with the same seed. An insertion sample differed by 11.47 N in a wrist component. One withdrawal lost continuous support for carton 1 at the last step. Follow-up probes cannot recover missing loads in that original run. Against CPU, video-paced position RMS was 0.0728 mm. Peak drop discrepancy was 18.36 mm on box7 at 140.20 s. Results on frozen micrometer-scale fixtures do not generalize to arbitrary grasps. In 196,608 local CUDA probes the two-axis screen missed 13 depth discrepancies. With exhaustive axes the strict control rejected 50 probes and sat rejected 0. This cannot estimate hardware failure rates. |
| Dynamics | In the 3.17 archive, subtract gravity and contact impulses from each free subtree’s momentum change. On the four primary traces, per-interval axis force residuals stay below 0.001 N and critical-window axis moment residuals at or below 0.00311 N·m. Final table load of 50.695 N agrees with the weight of tray and six cartons. The bridge exceeds the 11 mm lower soft stop by 0.287 mm, within the 0.5 mm allowance. This compression needs a bench test. For 4.1 CUDA, linear momentum of 21 free trees was checked over 40 ms intervals. Peak axis-equivalent force residual was 0.01793 N across five drives. |

### 6.3 Shortcut detection

| Potential shortcut | Independent check |
| --- | --- |
| Drive walls by frame or weld a carton to the hand | Verify 14 wrist and gripper drives, 11 free trays and 10 free cartons. Reject external forces, mocap bodies and payload gravity compensation. Recompute state hashes from commands. |
| Prop the tray with cartons or hold a carton at the end | Require empty self-holding first. Audit handoff at substep resolution, exclude hand contacts in the final window and add a 30 s dwell. |
| Exploit penetration, seam separation or excess compression | Limit depth to 1.6 mm, corner seams to 3 mm, facet joins to 2.5 mm and compression to 17/11.5 mm. Preserve the first violation. Reject 9 of 23 command controls. |
| Infer failure from script names or count checkpoint completion as a full run | Reclassify from lift, contact, tilt and edge crossings. The tip and bridge recordings end at demonstration cuts while Gym remains recoverable. Full evaluation starts at reset. |
| Leak privileged state or discard invalid attempts | Supply only sensor observations. Exclude info, seeds, true fold angles and demonstration labels. Compare all three policies on paired held-out starts and count invalid attempts. |
| Skip contact updates, allow missing grip samples or select only fast windows | Match the initial state, action hash and 80 substeps in full timings. Keep rejected trials and check overlapping grip and support per substep. Separate window throughput. |

### 6.4 Calibration basis and expert review

Reviewers should inspect die lines, glue, loading and cyclic fold curves before testing whether one parameter set explains sliding, rebound and insertion loads. There is no formal sign-off. Candidate gripper geometry and aggregate optical measurements guide the model. Strip clearance uses a sustained threshold against the median of five baseline samples. Occlusion, projection and wrist pose affect it. Only verifiable physical bench measurements count as real samples.

### 6.5 Success and failure mechanisms

**Success**　In the 3.17 archive, success and the timing fit paced each complete six handoffs in 3,977 steps over 159.08 s. They share the first 990 steps. Maximum center drift over 30 additional seconds is 0.520 and 0.681 mm respectively. Removing straightening leaves only 4 accepted cartons. Omitting just the final squeeze still succeeds.

**Failure**　In the 3.17 archive, in tip the right grip is lost at 50.12 s and tilt exceeds 62° at 50.36 s, followed by support from a left non-pad link. In bridge right contact loss is sampled at 98.64 s without a lift. The table and rim share load without hands for 2.2 s, ending at 4.224 and 4.016 N. In drop the grip is lost at 139.80 s. After 9 free intervals totaling 0.36 s, off-table termination occurs at 140.16 s. Landing is unobserved. The 4.1 CPU and corrected GPU report tip, bridge and grip loss at 50.32, 98.92 and 139.84 s. Off-table termination is at 140.20 s.

**Counterfactual**　In the 3.17 archive, edit wrist commands only, keeping physical settings fixed. Removing horizontal push limits peak tilt to 40.56°. A vertical lift after the same shallow pinch gives 1.70°. Canceling pitch during the surge at a commanded gap of 71 mm preserves contact through the observation window. These tests ask whether the events disappear. They do not require full recovery. In four 4.1 GPU interventions all three target failures disappeared and omitting straightening reduced accepted cartons from six to four.

### 6.6 RL effectiveness

**Status**　Only two-handed opening has a policy evaluation. The full Gymnasium task provides demonstrations and 23 stage starts. A reference controller achieves six-carton completion. No end-to-end packing policy was trained.

**Observations**　The full task uses 54 proprioceptive values for position, velocity, control targets and two six-axis wrist wrenches, with optional head and wrist RGB. The 835-value state is diagnostic. Opening uses 34 values for stage, prior depth, wrist image features and wrenches. The 4.1 GPU policy receives 54 proprioceptive values. GPU Gym supports separate read-only RGB rendering. The CPU interface provides calibrated three-view observations.

**Actions**　Full actions are 14 normalized increments. For each wrist, left then right, use dx, dy, dz, yaw, pitch, gap and roll. After a scripted approach, opening makes two four-way decisions for finger depth and arc length.

**Reward and constraints**　Full-task reward uses potential differences for draw, opening, grasp, placement and dwell minus action cost. Add 12 for success, subtract 5 on terminal failure and cancel positive progress on integrity rejection. A sparse success reward is optional. Opening scores terminal success, invalid contact or ordinary failure with a peak pad load penalty. CUDA uses potential differences. The device path auto-resets on the terminal step and preserves the last observation for timeout bootstrapping.

**Evaluation**　In the 3.17 archive, training seeds 1200–1263 cover 16 action pairs each for 1,024 records. On the same 64 held-out starts at 7200–7263, fitted Q iteration, the best fixed pair and random actions succeed 60, 40 and 6 times, with 4, 20 and 25 invalid attempts. Full policy testing still needs unseen layouts, materials and complete physical tasks. On the same held-out set the frozen policy and baselines on 4.1 CPU succeeded 59, 40 and 6 times, with 5, 20 and 25 invalid attempts. Across 11 completed CUDA trials, checks recomputed actions, advantages and weights over 275 updates and 140,800 transitions. The archive keeps 5 interrupted trials separate even after reruns. This verifies the learning loop only.

## Engine coverage and implemented changes

| Engine and components | Evidence and scope | Outcome | Local changes and limits | Sources |
| --- | --- | --- | --- | --- |
| **MuJoCo** 3.17.0<br>Newton · elliptic · implicitfast · Gymnasium 1.4.0 | Task archive<br>Full bimanual task and opening training with free trays and cartons, closed-chain grippers and a fixed timestep. | Two related successful references and three failure mechanisms. Policy evaluation covers opening only. Results are sensitive to timestep and materials. | Release build with no kernel changes. Added gussets, faceted walls, rate-limited drives, contact auditing and Gym interfaces. | [Loads and failure events](../../evidence/stone/mechanisms.json) · [Timing fit](../../evidence/stone/paced-summary.json) · [Seven timestep settings](../../evidence/stone/steps.csv) · [Facet refinement and controls](../../evidence/stone/tests.json) · [Opening policy evaluation](../../runners/stone/stone/reports/gusset/opening/metrics.json) |
| **MuJoCo** 3.17.0<br>hold2 · global substepping | Diagnostic<br>External speed-triggered global substeps. The 15 diagnostic combinations include changes to impedance ratio and a gentler bridge command. | Fixed steps exceed facet-join limits at impratio 18 and 22 for bridging. Refinement retains the event within limits in both cases. Nominal bridging refines 15/2532 intervals. | A Python scheduler changes step size, interpolation and audit duration together. The contact kernel is unchanged. Stability under arbitrary policies remains untested. | [Speed-triggered global substeps](../../evidence/stone/adaptive.csv) |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · elliptic · Gymnasium 1.4.0 | Task archive<br>Double-precision 4.1 reference for two positive and three negative demonstrations plus the frozen opening policy. | Observations and rewards agree for 15,302 transitions. Independent XML integration gave zero maximum position and velocity error. Drop requires a 40 ms hold. | Release kernels. Version-specific sensors and 23 new restart states. | [4.1 replay and verification](../../runners/stone/stone/v41.py) · [Full MJCF](../../runners/stone/stone/scenes/gusset/full.xml) · [4.1 independent check](../../runners/stone/stone/reports/gusset41/verified.json) · [4.1 held-out opening results](../../runners/stone/stone/reports/gusset41/opening/metrics.json) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · baseline | Diagnostic<br>Single-world timing control with native contacts and 0.5 ms steps on the video-paced commands. | Both search8 controls delivered six cartons at a median full-episode RTF of 0.454. The unsuccessful shared-GPU trial is retained separately. | Newton provides the layout and control maps. Dynamics use the original compiled model. SolverMuJoCo runs each substep. | [Newton and MJWarp integration](../../runners/stone/stone/gpu/bridge.py) · [CUDA measurements and rejected trials](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [CUDA per-cycle samples](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · symbolic · Schur | Diagnostic<br>Native contacts, fixed reset and video-paced actions, including host reward and logging. | Both search8 trials passed. Median RTF 0.815 and paired speedup 1.79×. First handoff succeeded in 19 of 20 repeat windows. | Reschedule collision and constraint work, then eliminate blocks from the live Jacobian, retaining numerical fill. | [CUDA measurements and rejected trials](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [CUDA per-cycle samples](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) · [Sparse Newton direction](../../runners/stone/stone/gpu/symbolic.py) · [Offline cross-check](../../runners/stone/stone/gpu/evidence.py) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · sat_bidir · CUDA Graphs | Task archive<br>Host and CUDA scoring checked on the five complete demonstrations. Two successes and three intended failures. | The dual host and impulse checks covered 1,224,160 substeps with no overflows or zero normals. Across five separate CUDA versus host checks, maximum reward difference was 2.04e-07. Median RTF on the CUDA-scored rollout was 0.982. Separate reversed-order pairs with equal logging took 355.76 s vs 162.28 s at the median, a 2.19× speedup. With fixed contact handling all four solver comparisons passed. Median throughput rose from 15.27 to 24.58 steps/s (1.609×). Two further 25 Hz runs met 56.32% / 57.41% of deadlines including backlog. Maximum lateness was 37370.20 ms. Timings exclude policy inference. | Extend symbolic with coincident-witness handling, EPA retry and zero-normal completion. Check depth and orientation independently and recompute witnesses on reversed small-hull contacts. Check suspicious deep mesh penetrations in double precision. Handoff and penetration gates are unchanged. | [CUDA measurements and rejected trials](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [CUDA per-cycle samples](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) · [Newton and MJWarp integration](../../runners/stone/stone/gpu/bridge.py) · [Sparse Newton direction](../../runners/stone/stone/gpu/symbolic.py) · [Degenerate contacts](../../runners/stone/stone/reports/gusset41/ccd/cases.json) · [Mesh contact depth](../../runners/stone/stone/gpu/mesh_depth.py) · [Insertion depth fixtures](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.json) · [Mesh contact replay](../../runners/stone/stone/gpu/verify_depth.py) · [Insertion coordinates](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.npz) · [Degenerate manifold handling](../../runners/stone/stone/gpu/manifold.py) · [Interrupted grip audit](../../runners/stone/stone/gpu/grip_checks.py) · [CUDA training interface](../../runners/stone/stone/gpu/tensor.py) · [Offline cross-check](../../runners/stone/stone/gpu/evidence.py) · [25 Hz deadline checks](../../runners/stone/stone/gpu/cadence.py) · [Mesh perturbations](../../runners/stone/stone/gpu/verify_sweep.py) · [Frozen contact replay](../../runners/stone/stone/gpu/verify_faults.py) · [4.1 side-by-side playback](../../evidence/stone/cpu-cuda.mp4) · [Frame clock and peak position differences](../../evidence/stone/cpu-cuda.csv) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · sat_bidir_grouped · CUDA Graphs | Diagnostic<br>64 parallel worlds interleaving both positive command streams. Three schedules in both orders. Separate handoff, mixed-stage reset and policy-update tests. | Repeated from identical starts, sat_bidir, sat_bidir64 and sat_bidir_grouped completed 128/128, 127/128 and 128/128 respectively. Median aggregate rates were 232.1, 302.0 and 523.7 transitions/s. Within-group full-rollout ratio for sat_bidir_grouped vs sat_bidir was 2.256×. In sat_bidir64, world 34 lost the two-sided grip record on carton 0 at 49.9215 s. CPU distance and an independent SAT check agreed on 88.24 µm of overlap. The GPU had no contact row at that pad. Treat the miss as numerical and exclude speed ratios involving this preset. Failed attempts in previous groups are retained. In batch3, carton 1 in world 22 lost continuous support in the last step of run four. Run five had one shared-GPU sample. The new group checked 225,068 previously eligible carton-period pairs during withdrawal, with 0 support losses. Only the first loss per world is sampled. Reviewed 0 losses and 6 fixed controls with three substeps of poses and contacts each. | Retain sat_bidir contact and scoring rules, schedule elimination and sparse initialization from current constraints, and group collision tests by geometry pair across worlds. | [Full 64-world comparison](../../runners/stone/stone/gpu/batch_speed.py) · [Pair assignment](../../runners/stone/stone/gpu/cohorts.py) · [Elimination work queues](../../runners/stone/stone/gpu/schedule.py) · [Parallel timing gate](../../runners/stone/stone/gpu/qualify.py) · [CUDA per-cycle samples](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) · [CUDA measurements and rejected trials](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [Exploration contact fixtures](../../runners/stone/stone/reports/gusset41/ccd/exploration/cases.json) · [CUDA learning example](../../runners/stone/stone/gpu/learn.py) · [Rejected updates](../../runners/stone/stone/gpu/verify_rejected.py) · [Frozen contact replay](../../runners/stone/stone/gpu/verify_faults.py) · [Parallel history and wrist signals](../../runners/stone/stone/reports/gusset41/gpu/batches.npz) · [Earlier parallel histories](../../runners/stone/stone/reports/gusset41/gpu/history.npz) · [Learning samples](../../runners/stone/stone/reports/gusset41/gpu/learners.npz) · [Pre-reset observations](../../runners/stone/stone/reports/gusset41/gpu/pre_reset.npz) · [Parallel rollouts and withdrawal samples](../../runners/stone/stone/reports/gusset41/gpu/witnessed.npz) · [Equation and contact samples](../../runners/stone/stone/reports/gusset41/gpu/diagnostics.npz) · [Support loss verification](../../runners/stone/stone/gpu/support_checks.py) · [Pre-reset contact records](../../runners/stone/stone/reports/gusset41/gpu/probes.npz) · [Reset and support audit](../../runners/stone/stone/gpu/incidents.py) · [Mesh contact depth](../../runners/stone/stone/gpu/mesh_depth.py) · [Mesh contact replay](../../runners/stone/stone/gpu/verify_depth.py) · [Newton stopping and direction checks](../../runners/stone/stone/gpu/systems.py) · [Newton reconstruction](../../runners/stone/stone/gpu/rebuild.py) |

Actuation, degrees of freedom, controls and gates differ across engines. Compare within a protocol.

## Rollouts, controls and policy evaluation

### 4.1 double precision and CUDA

Each of five command streams ran on CPU and CUDA. Both use 25 Hz actions with 80 collision updates per cycle. Event, carton and timestamp matched for 3 of the three failure modes. Position differences cover the tray and ten carton origins. The final column gives the maximum axis-equivalent force residual from free-tree linear momentum on CUDA.

| Trace | Steps | Event | Accepted CPU / GPU | RMS / mm | Max / mm | Residual / mN |
| --- | --- | --- | --- | --- | --- | --- |
| `paced` | 3977 | [Six stable](../../runners/stone/stone/reports/gusset41/paced/manifest.json) | 6 / 6 | 0.073 | 1.288 | 16.389 |
| `success` | 3977 | [Six stable](../../runners/stone/stone/reports/gusset41/success/manifest.json) | 6 / 6 | 0.105 | 0.837 | 12.989 |
| `tip` | 1311 | [tip_over_rim · 50.32 s](../../runners/stone/stone/reports/gusset41/tip/manifest.json) | 0 / 0 | 0.037 | 0.751 | 13.345 |
| `bridge` | 2532 | [bridge_from_stock · 98.92 s](../../runners/stone/stone/reports/gusset41/bridge/manifest.json) | 3 / 3 | 0.097 | 2.390 | 17.929 |
| `drop` | 3505 | [lost_over_edge · 139.84 s](../../runners/stone/stone/reports/gusset41/drop/manifest.json) | 3 / 3 | 0.207 | 18.361 | 12.571 |

The drop replay holds the servo targets for one extra cycle and ends off table at 140.20 s. The largest position difference was 18.36 mm for box7 at 140.20 s. Matched event timing does not guarantee equal poses or forces. A negative check passes by reproducing the intended event. Tip and bridge keep recovery possible. The frozen opening policy scored 59/64 on 4.1 CPU, versus 40/64 fixed and 6/64 random.

[CUDA scoring, performance and degenerate contacts](../../runners/stone/GPU.md)

[Nine synchronized excerpts](../../evidence/stone/cpu-cuda.mp4) · [Per-frame time and error](../../evidence/stone/cpu-cuda.csv)

CPU is on the left and CUDA on the right. The frame map links edited playback to original action steps. Labels show the largest center distance over the base panel and ten cartons.

### Carton contact depth checks

Three frozen pre-integration poses reproduced millimeter-scale penetration in native EPA. CPU MuJoCo and an independent double-precision separating-axis calculation found micrometer-scale overlap. Translations along the normal test separation, shallow and deep overlap. The last column counts genuine penetrations beyond 1.6 mm with every contact row unchanged.

| Preset | Poses | Peak native mm | Peak geometric µm | Max error µm | Over-limit unchanged |
| --- | --- | --- | --- | --- | --- |
| `checked` | 45 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `checked64` | 45 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `grouped` | 45 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `precise` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `precise64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `precise_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_axis` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_axis64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_axis_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_bidir` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_bidir64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_bidir_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |

[Frozen inputs](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.json) · [Replay code](../../runners/stone/stone/gpu/verify_depth.py) · [Contact solver](../../runners/stone/stone/gpu/mesh_depth.py)

CPU and CUDA share the same translation and rotation perturbations around three poses. Compare the old two-axis screen with an exhaustive axis check for native depths over 128 µm. The strict control requires more than 1 µm of overlap. The sat preset also accepts shallower overlap when independent projection and a second EPA solve both confirm it. Depth and displacement errors must each stay within 10% of overlap and 1 µm. These samples test local numerical behavior.

| Device | Queries | Contradictions | Missed by first screen | Contradictions ≤1 µm | Strict rejections | sat rejections | Max unchanged deep error µm |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `cpu` | 196,608 | 10205 | 0 | 42 | 42 | 0 | 0.0105 |
| `cuda:0` | 196,608 | 12858 | 13 | 50 | 50 | 0 | 0.0080 |

### Rejected training rollouts

The learner blocked these batches before updating parameters. Earlier logs lack poses. Retrying the same seed tests a class of errors. Captures count entire control windows saved before automatic reset. Updates start at 1, steps and worlds at 0.

| Trial | Preset | Seed | Update | Step / world | Error bits | Captures |
| --- | --- | --- | --- | --- | --- | --- |
| `learn1` | `convex64` | 204 | 2 | — | — | 0 |
| `learn5` | `grouped` | 204 | 19 | 292 / 6 | `0x802000` | 0 |
| `learn7` | `grouped` | 204 | 7 | 103 / 6 | `0x802000` | 1 |
| `learn10` | `sat_grouped` | 204 | 25 | 388 / 14 | `0x400000` | 1 |
| `learn14` | `sat_axis_grouped` | 206 | 22 | 349 / 11 | `0x802000` | 2 |

Reproduce each rejection at the saved pre-integration pose, retry the search and translate a carton in both directions. Ticks start at zero. Negative gaps indicate overlap. Rejection interrupts clipping, so the recorded witness can differ from the deepest native clipped contact. A normal dot product near −1 indicates reversal relative to the independent separating axis. This replay tests the local event only.

| Trial / tick | Pair | Rejected µm | Native clipped µm | CPU µm | SAT µm | Preset | Retried clipped µm | Normal dot · rejected → retried | Offsets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_grouped` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_axis` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_axis_grouped` | -0.3129 | — → 1.000000 | 38 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_axis` | -1.9757 | -0.999987 → 1.000000 | 10 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_axis_grouped` | -1.9757 | -0.999987 → 1.000000 | 10 |
| `learn14 / 41` | `box2_plus × box7_base_minus` | -694.0815 | -768.1146 | -768.6712 | -768.6712 | `sat_bidir_grouped` | -768.1146 | — → 0.999336 | 10 |
| `learn14 / 43` | `box2_plus × box7_base_plus` | -859.1826 | -1029.2362 | -1028.7882 | -1028.7882 | `sat_bidir_grouped` | -1029.2362 | — → 0.999631 | 10 |
| `learn14 / 41` | `box2_plus × box7_base_minus` | -694.0815 | -768.1146 | -768.6712 | -768.6712 | `sat_bidir` | -768.1146 | — → 0.999336 | 10 |
| `learn14 / 43` | `box2_plus × box7_base_plus` | -859.1826 | -1029.2362 | -1028.7882 | -1028.7882 | `sat_bidir` | -1029.2362 | — → 0.999631 | 10 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_bidir` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_bidir_grouped` | -0.3129 | — → 1.000000 | 38 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_bidir` | -1.9757 | -0.999987 → 1.000000 | 10 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_bidir_grouped` | -1.9757 | -0.999987 → 1.000000 | 10 |

[Frozen rejection replay](../../runners/stone/stone/gpu/verify_faults.py)

### Independent constraint reconstruction

From eight task starts, record every stopping decision in one control period and extract actual directions at the last integration and observation boundary. A float64 reconstruction uses original constraint rows to rebuild inertial terms, elliptic-cone reactions, generalized constraint forces and Hessians, without reading the elimination plan. Skipped factorizations require an independent step, improvement or gradient test. Normwise backward error also checks each complete linear system.

| Preset | Iterations | Skipped factorizations | Directions | Rows | Sliding cones | Backward error |
| --- | --- | --- | --- | --- | --- | --- |
| `convex` | 2160 | 285 | 30 | 15177 | 211 | 1.35e-09 |
| `symbolic` | 2143 | 289 | 28 | 14173 | 207 | 5.5e-11 |
| `cohort64` | 2155 | 289 | 28 | 14173 | 206 | 2.22e-11 |
| `checked` | 2151 | 288 | 28 | 14170 | 206 | 3.15e-11 |
| `grouped` | 2160 | 290 | 28 | 14182 | 202 | 1.51e-10 |
| `sat` | 2161 | 286 | 30 | 15171 | 213 | 1.88e-09 |
| `sat_grouped` | 2149 | 287 | 28 | 14179 | 207 | 7.08e-11 |
| `sat_axis` | 2143 | 287 | 28 | 14176 | 205 | 5.07e-11 |
| `sat_axis_grouped` | 2150 | 286 | 30 | 15171 | 212 | 9.64e-10 |
| `sat_bidir` | 2316 | 301 | 32 | 16148 | 263 | 2.54e-10 |
| `sat_bidir_grouped` | 2163 | 284 | 30 | 15180 | 214 | 9.32e-10 |

These checks verify the sampled equations and implementation. Paperboard, crease and real wrist loads remain unmeasured, so small numerical residuals cannot establish physical fidelity.

### Performance with matched contact handling

The reversed-order single-world comparison switches only constraint Jacobians, Hessian assembly and direction solves. The 64-world comparison switches thread and queue scheduling. All outcomes remain visible, with contact checks over 80 substeps, per-carton handoff history and wrist signals. Compare each experimental group separately because logging differs. Throughput includes unsuccessful transitions.

| Run | Preset | Task passed | Transitions/s | Position RMS mm | Wrist RMS N | Peak wrist difference N | Exclusive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `isolate1/1` | `convex_stock` | 1/1 | 16.54 | 0.1101 | 0.0933 | 2.864 | Yes |
| `isolate1/2` | `convex` | 1/1 | 28.38 | 0.1086 | 0.0823 | 2.118 | Yes |
| `isolate1/3` | `convex` | 1/1 | 28.10 | 0.0497 | 0.0894 | 2.539 | Yes |
| `isolate1/4` | `convex_stock` | 1/1 | 16.54 | 0.0577 | 0.0750 | 2.038 | Yes |
| `isolate2/1` | `checked_stock` | 1/1 | 16.51 | 0.0439 | 0.0760 | 2.432 | Yes |
| `isolate2/2` | `checked` | 1/1 | 28.35 | 0.0733 | 0.0903 | 2.132 | Yes |
| `isolate2/3` | `checked` | 1/1 | 28.01 | 0.1175 | 0.1050 | 3.345 | Yes |
| `isolate2/4` | `checked_stock` | 1/1 | 16.49 | 0.0623 | 0.0683 | 2.064 | Yes |
| `isolate3/1` | `sat_bidir_stock` | 1/1 | 15.27 | 0.0666 | 0.1000 | 3.089 | Yes |
| `isolate3/2` | `sat_bidir` | 1/1 | 24.65 | 0.0681 | 0.0979 | 2.890 | Yes |
| `isolate3/3` | `sat_bidir` | 1/1 | 24.52 | 0.3329 | 0.2351 | 9.353 | Yes |
| `isolate3/4` | `sat_bidir_stock` | 1/1 | 15.28 | 0.0454 | 0.0736 | 2.040 | Yes |
| `batch5/1` | `sat_bidir` | 64/64 | 250.43 | 0.1509 | 0.1251 | 11.930 | Yes |
| `batch5/2` | `sat_bidir64` | 63/64 | 303.05 | 0.1187 | 0.1033 | 10.826 | Yes |
| `batch5/3` | `sat_bidir_grouped` | 64/64 | 520.57 | 0.1371 | 0.1139 | 11.065 | Yes |
| `batch5/4` | `sat_bidir_grouped` | 64/64 | 526.90 | 0.1274 | 0.1092 | 12.696 | Yes |
| `batch5/5` | `sat_bidir64` | 64/64 | 300.97 | 0.1154 | 0.0973 | 12.087 | Yes |
| `batch5/6` | `sat_bidir` | 64/64 | 213.85 | 0.1289 | 0.1052 | 11.168 | Yes |

| Group | Control | Candidate | Qualified ratio | Rejections |
| --- | --- | --- | --- | --- |
| `isolate1` | `convex_stock` | `convex` | 1.708× | Passed |
| `isolate2` | `checked_stock` | `checked` | 1.708× | Passed |
| `isolate3` | `sat_bidir_stock` | `sat_bidir` | 1.609× | Passed |
| `batch5` | `sat_bidir` | `sat_bidir64` | — | task |
| `batch5` | `sat_bidir` | `sat_bidir_grouped` | 2.256× | Passed |
| `batch5` | `sat_bidir64` | `sat_bidir_grouped` | — | task |

One world in batch3 run four lost continuous support on the last step despite close poses and a previous six-carton score. Run five detected another GPU process. This group has no qualified ratio. Peak wrist differences exceed 10 N, so position RMS and successes alone cannot validate force feedback. A 128-world insertion window also retains an automatic reset, with new substep diagnostics to investigate related events. Single-world throughput approaches average real time, while individual cycles still exceed 40 ms.

### Meeting 25 Hz control deadlines

Release one action every 40 ms and timestamp completion after scoring and GPU synchronization. Execute every action. Count the backlog from earlier steps. These separate deadline trials exclude policy inference and rendering.

| Run | Task passed | On time | On-time rate | Active P95 ms | Longest late streak | Max late ms |
| --- | --- | --- | --- | --- | --- | --- |
| `clock1/1` | Yes | 2278/3977 | 57.28% | 70.31 | 780 | 12096.17 |
| `clock1/2` | Yes | 2295/3977 | 57.71% | 69.89 | 780 | 11666.37 |
| `clock2/1` | Yes | 2240/3977 | 56.32% | 129.42 | 780 | 37370.20 |
| `clock2/2` | Yes | 2283/3977 | 57.41% | 129.67 | 780 | 36963.02 |

### 3.17 reference drives and films

The five references share a model and initial state. The last column shows peak per-axis equivalent force residuals from independent XML integration. Events and residuals link to the records.

| Trace | Steps | Time / s | Accepted | Event | Gym status | Residual / mN |
| --- | --- | --- | --- | --- | --- | --- |
| `success` | 3977 | 159.08 | 6 | [success](../../runners/stone/stone/reports/gusset/success/result.json) | success | [0.117](../../runners/stone/stone/reports/gusset/success/balance.json) |
| `paced` | 3977 | 159.08 | 6 | [success](../../runners/stone/stone/reports/gusset/paced/result.json) | success | [0.120](../../runners/stone/stone/reports/gusset/paced/balance.json) |
| `tip` | 1311 | 52.44 | 0 | [tip_over_rim](../../runners/stone/stone/reports/gusset/tip/result.json) | running · cut | [0.143](../../runners/stone/stone/reports/gusset/tip/balance.json) |
| `bridge` | 2532 | 101.28 | 3 | [bridge_from_stock](../../runners/stone/stone/reports/gusset/bridge/result.json) | running · cut | [0.452](../../runners/stone/stone/reports/gusset/bridge/balance.json) |
| `drop` | 3504 | 140.16 | 3 | [off_table](../../runners/stone/stone/reports/gusset/drop/result.json) | off_table | [0.117](../../runners/stone/stone/reports/gusset/drop/balance.json) |

### How gussets change the opening sequence

At a short-end angle near 40°, the long wall is at 34.9° with four panels and 65.7° with gussets. Wrist commands differ, so compare responses only. The CSV retains both source clocks.

![Corner at matched end angle](../../evidence/stone/corner.jpg)

[MP4](../../evidence/stone/corner.mp4) · [Still](../../evidence/stone/corner.jpg) · [CSV](../../evidence/stone/corner-clock.csv)

### Intervening on wrist commands

The original runs on the left and the control on the right. Each frame advances 40 ms at 10 fps playback. The drop freezes at off-table termination while its control continues for 2 s. Held frames are flagged in the CSV.

| Trace | Command edit | Simulation and readings |
| --- | --- | --- |
| [tip](../../evidence/stone/tip-controls.json) | `without_xy` | [MP4](../../evidence/stone/tip.mp4) · [Still](../../evidence/stone/tip.jpg) · [CSV](../../evidence/stone/tip-clock.csv) |
| [bridge](../../evidence/stone/bridge-controls.json) | `vertical_pick` | [MP4](../../evidence/stone/bridge.mp4) · [Still](../../evidence/stone/bridge.jpg) · [CSV](../../evidence/stone/bridge-clock.csv) |
| [drop](../../evidence/stone/drop-controls.json) | `pitch_0pct` | [MP4](../../evidence/stone/drop.mp4) · [Still](../../evidence/stone/drop.jpg) · [CSV](../../evidence/stone/drop-clock.csv) |

### 3.17 two-handed opening subtask

| Policy | Success | Invalid | Other misses | Mean return |
| --- | --- | --- | --- | --- |
| Fitted Q iteration | 60/64 | 4 | 0 | 0.852 |
| Fixed pair | 40/64 | 20 | 4 | 0.380 |
| Random | 6/64 | 25 | 33 | -0.257 |

After a scripted approach the policy learns depth and arc length. The empty tray must remain open for at least 0.5 s after release. The six-carton film uses a reference controller.

## Reproduce from reset

[Setup, training and replay](../../runners/stone/README.md) · [Five reruns and four interventions](../../evidence/stone/reproduction.json)

Use Python 3.12 for 4.1. From the repository root, verify the archive and run the full video-paced sequence on CUDA.

```shell
cd runners/stone
python -m pip install -r requirements-gpu.txt
python -m stone.gpu.evidence check
python -m stone.gpu.bench run --preset sat_bidir --modes paced --out ./gpu41
```

To reproduce 3.17 use a separate Python 3.14 environment at the repository root. Choose a fresh directory for each replay. Supply only wrist commands during integration.

```shell
cd runners/stone
python -m pip install -r requirements-3.17.txt
python -m stone.paper_quickstart
python -m stone.paper_gym success paced tip bridge drop --workers 5
python -m stone.reproduce success --out ../../work/C10/success --balance
```

All public footage is simulated. The corner comparison matches short-end angle across different wrist paths. Physical footage is summarized only. Image geometry alone cannot identify forces.

## Protocols and evidence

[stone-v1](../../evidence/stone/protocol.json) · [stone-41](../../evidence/stone/protocol-4.1.json)

| Evidence | Scope |
| --- | --- |
| [Independent reruns](../../evidence/stone/reproduction.json) | Five traces and four edits re-integrated from reset with full trajectory hashes. |
| [Reproduction entry point](../../runners/stone/stone/reproduce.py) | Integrate normalized commands and optionally audit momentum using a separate XML load. |
| [Full MJCF](../../runners/stone/stone/scenes/gusset/full.xml) | Gripper meshes use relative paths. See the protocol for model and action digests. |
| [Candidate gripper provenance](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) | ROS-Industrial license and individual hashes are preserved. Hardware identity remains open. |
| [Commands and transitions](../../runners/stone/stone/reports/gusset/dataset/manifest.json) | 11,324 steps in four primary traces with demonstration cut flags. |
| [Timing-fit actions](../../runners/stone/stone/reports/gusset/paced/manifest.json) | 3,977 additional steps under the success array key. |
| [Stage starts](../../runners/stone/stone/reports/gusset/starts/verified.json) | Restore checks on 23 curriculum starts. |
| [Loads and failure events](../../evidence/stone/mechanisms.json) | Interval dynamics, tilt, bridge support and free flight for the primary traces. |
| [Handoffs and bow](../../evidence/stone/handoffs.json) | Six lift and deck transfer times, with peak long-wall bow at 30.92 s. |
| [Timing fit](../../evidence/stone/paced-summary.json) | Grasp timing uses the same demonstration and is excluded from independent holdout counts. |
| [Seven timestep settings](../../evidence/stone/steps.csv) | 28 runs across four traces distinguish event matches, state matches and violations. |
| [Facet refinement and controls](../../evidence/stone/tests.json) | 38 local tests starting with a folded tray. |
| [23 command interventions](../../evidence/stone/interventions.csv) | Edited axes, windows, failed gates and outcomes. |
| [96 perturbation trials](../../evidence/stone/perturbations.csv) | Matched seeds with integrity rejections retained. |
| [Grouped counts](../../evidence/stone/validation.json) | Includes rejected controls and the nominal upper gap at spreading. |
| [Speed-triggered global substeps](../../evidence/stone/adaptive.csv) | Fixed-step and hold2 diagnostics. The light label denotes a gentler bridge command. |
| [Opening energy](../../evidence/stone/energy_0.5ms.json) | Stage work and energy residuals over the first 990 steps. |
| [Static feasibility](../../evidence/stone/statics.json) | Feasible contact loads on frozen geometry only test support plausibility. |
| [Opening tempo](../../evidence/stone/tempo.csv) | Vary stroke duration and record strip clearance and gate failures. |
| [Aggregate image constraints](../../evidence/stone/image-priors.json) | Optical diagnostics for a template, 97 further clips and 12 end poses. No raw footage, measured loads or sign-off. |
| [Simulated films and clocks](../../evidence/stone/media.json) | Hashes, keyframes and clocks for five simulated clips. Only comparison data and digests remain for the older version. |
| [Opening training](../../runners/stone/stone/train_opening.py) | Offline finite-horizon fitted Q iteration and paired evaluation. |
| [Opening policy evaluation](../../runners/stone/stone/reports/gusset/opening/metrics.json) | 64 held-out starts shared with fixed and random baselines. |
| [Opening policy sensitivity](../../evidence/stone/transfer.json) | Frozen policy under timestep refinement and wider material variations. |
| [4.1 independent check](../../runners/stone/stone/reports/gusset41/verified.json) | Checks of 23 curriculum states and command replay. See the 4.1 protocol for per-run data. |
| [4.1 side-by-side playback](../../evidence/stone/cpu-cuda.mp4) | CPU on the left and CUDA on the right. Nine excerpts cover gusset unfolding and all three failure modes. |
| [Frame clock and peak position differences](../../evidence/stone/cpu-cuda.csv) | Each video frame maps to a control step and the tray or carton with the largest center difference. |
| [4.1 held-out opening results](../../runners/stone/stone/reports/gusset41/opening/metrics.json) | Same policy and 64 held-out seeds. Evaluation covers opening only. |
| [CUDA measurements and rejected trials](../../runners/stone/stone/reports/gusset41/gpu/summary.json) | Separate native searches, mechanism checks, handoff trials and parallel throughput. |
| [CUDA per-cycle samples](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) | Periods, exclusivity samples, position errors, decisions and rewards. |
| [Parallel history and wrist signals](../../runners/stone/stone/reports/gusset41/gpu/batches.npz) | Per-carton histories, full-run timing and raw peak force windows for both command streams. |
| [Earlier parallel histories](../../runners/stone/stone/reports/gusset41/gpu/history.npz) | Includes batch1, batch2 and the interrupted grip diagnostics. |
| [Parallel rollouts and withdrawal samples](../../runners/stone/stone/reports/gusset41/gpu/witnessed.npz) | Carton histories, pre-integration states, contacts at the first loss of support per world and fixed controls. |
| [Pre-reset observations](../../runners/stone/stone/reports/gusset41/gpu/pre_reset.npz) | Per-transition final observations before auto-reset for return checks. |
| [Equation and contact samples](../../runners/stone/stone/reports/gusset41/gpu/diagnostics.npz) | Samples for reconstructing Newton directions and checking perturbed convex mesh and deck contacts. |
| [Support loss verification](../../runners/stone/stone/gpu/support_checks.py) | Compare device contacts, double-precision gaps and independent separating axes at the frozen pre-step pose. |
| [Learning samples](../../runners/stone/stone/reports/gusset41/gpu/learners.npz) | Observations, actions, advantages and weights for recomputation. |
| [Withdrawal batch4/1 · checked](../../runners/stone/stone/reports/gusset41/gpu/support17.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch4/2 · checked64](../../runners/stone/stone/reports/gusset41/gpu/support18.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch4/3 · grouped](../../runners/stone/stone/reports/gusset41/gpu/support19.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch4/4 · grouped](../../runners/stone/stone/reports/gusset41/gpu/support20.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch4/5 · checked64](../../runners/stone/stone/reports/gusset41/gpu/support21.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch4/6 · checked](../../runners/stone/stone/reports/gusset41/gpu/support22.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch5/1 · sat_bidir](../../runners/stone/stone/reports/gusset41/gpu/support23.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch5/2 · sat_bidir64](../../runners/stone/stone/reports/gusset41/gpu/support24.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch5/3 · sat_bidir_grouped](../../runners/stone/stone/reports/gusset41/gpu/support25.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch5/4 · sat_bidir_grouped](../../runners/stone/stone/reports/gusset41/gpu/support26.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch5/5 · sat_bidir64](../../runners/stone/stone/reports/gusset41/gpu/support27.npz) | Every substep of all ten deck loads during withdrawal. |
| [Withdrawal batch5/6 · sat_bidir](../../runners/stone/stone/reports/gusset41/gpu/support28.npz) | Every substep of all ten deck loads during withdrawal. |
| [Mesh contact depth](../../runners/stone/stone/gpu/mesh_depth.py) | Check depth by independent projection and reject unresolved contradictions. |
| [Insertion depth fixtures](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.json) | Pre-integration poses from three incidents with world and tick indices. |
| [Insertion coordinates](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.npz) | Coordinates for replaying collision before integration. |
| [Mesh contact replay](../../runners/stone/stone/gpu/verify_depth.py) | Check witnesses independently and require unchanged deep-overlap controls. |
| [Pre-reset contact records](../../runners/stone/stone/reports/gusset41/gpu/probes.npz) | Independent insertion and withdrawal windows with all substeps of selected controls and incidents. |
| [Newton stopping and direction checks](../../runners/stone/stone/gpu/systems.py) | Check each skipped factorization against pre-stop data and solve sampled directions in float64. |
| [Newton reconstruction](../../runners/stone/stone/gpu/rebuild.py) | Independently recompute inertia, reaction and Hessian from constraint rows and friction state. |
| [Reset and support audit](../../runners/stone/stone/gpu/incidents.py) | Rebuild drive targets, select all incidents and verify 65 loads per substep. |
| [Degenerate contacts](../../runners/stone/stone/reports/gusset41/ccd/cases.json) | Thirteen poses plus two inter-carton and two large-hull grazing fixtures. |
| [4.1 replay and verification](../../runners/stone/stone/v41.py) | Integrate commands and check XML replays, reward and terminal state. |
| [Newton and MJWarp integration](../../runners/stone/stone/gpu/bridge.py) | Keep the original MJCF and check mappings and coefficients. |
| [Sparse Newton direction](../../runners/stone/stone/gpu/symbolic.py) | Elimination planning from current constraint rows. |
| [CUDA training interface](../../runners/stone/stone/gpu/tensor.py) | On-device reward, termination and same-step masked resets. |
| [Offline cross-check](../../runners/stone/stone/gpu/evidence.py) | Verify command pairs, timing, contact and scoring evidence. |
| [Degenerate manifold handling](../../runners/stone/stone/gpu/manifold.py) | Reorder coincident first witnesses and retry only under geometric conditions. |
| [25 Hz deadline checks](../../runners/stone/stone/gpu/cadence.py) | Measure each completion against its original absolute deadline. |
| [Mesh perturbations](../../runners/stone/stone/gpu/verify_sweep.py) | Recompute contradicted and untouched deep contacts. |
| [Frozen contact replay](../../runners/stone/stone/gpu/verify_faults.py) | Reconstruct rejected poses from pre-reset traces. Check depth, normal and signed offsets. |
| [Rejected updates](../../runners/stone/stone/gpu/verify_rejected.py) | Check error lines separately from full pre-reset captures. |
| [Interrupted grip audit](../../runners/stone/stone/gpu/grip_checks.py) | Recover pad loads and independently examine gaps, direction and witnesses at frozen poses. |
| [Exploration contact fixtures](../../runners/stone/stone/reports/gusset41/ccd/exploration/cases.json) | Two rejected exploration contacts on seeds 204 and 205. |
| [CUDA learning example](../../runners/stone/stone/gpu/learn.py) | Device-side advantages and policy updates with independent recomputation. |
| [Full 64-world comparison](../../runners/stone/stone/gpu/batch_speed.py) | Per-world outcomes, faults and terminations include rejected attempts. |
| [Elimination work queues](../../runners/stone/stone/gpu/schedule.py) | Build work queues and upper-block read sets from current constraints. |
| [Pair assignment](../../runners/stone/stone/gpu/cohorts.py) | Assign the same geometry pair in different worlds to neighboring threads. |
| [Parallel timing gate](../../runners/stone/stone/gpu/qualify.py) | Matched workloads, exclusive use, both orders, all tasks passed and no zero normals. |

Physical measurements and expert approval require separate records. Method references inform test design.

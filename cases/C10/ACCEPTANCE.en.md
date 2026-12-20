# C10 · Stone · Opening a folded tray and packing six cartons with two grippers · Scene review

2026-12-20 · Case v1.1.0 · Workflow v1.0.0 · [中文](ACCEPTANCE.zh.md) · [Case report](REPORT.en.md) · [Team review](REVIEW.en.html) · [Review data](workflow.json) · [Workflow](../../docs/WORKFLOW.en.md)

**Intended use**　Use for tray erection and six-carton mechanism studies and monitored training trials. This review evaluates the grouped 4.1 GPU-only path against L1. Full-arm hardware execution and real-time control are separate claims.

**Candidate gpu-grouped · L1 Failed**　Physical validation inconclusive. Auditable hardware samples 0. Steps with documented reviews 0/14.

Met in scope 4 · Partial 8 · Evidence missing 1 · Failed 1. Scope limits apply to each finding. Counts do not yield an aggregate score. Recorded signoffs are separate.

| Dimension | Verdict | Scope | Sources |
| --- | --- | --- | --- |
| Task feasibility | Met in scope | The wrist proxy transfers all six cartons from folded reset and releases them. Actual full-arm feasibility is open. | [E12](../../evidence/stone/workflow/cpu.json) [E06](../../evidence/stone/handoffs.json) [E05](../../evidence/stone/protocol-4.1.json) |
| Physics and dynamics | Partial | Resolution, contact and solver checks exist. Physical loads, final span and bridge join error limit use. | [E12](../../evidence/stone/workflow/cpu.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E01](../../evidence/stone/image-priors.json) [E14](../../evidence/stone/workflow/drives500.json) |
| Anti-cheat | Met in scope | For existing reference drives, only wrists and grippers are actuated. Require empty-tray hold and per-carton handoff. Retain interventions and violations. Repeat under exploration. | [E05](../../evidence/stone/protocol-4.1.json) [E13](../../evidence/stone/workflow/controls.json) [E07](../../runners/stone/stone/paper_gym.py) [E26](../../runners/stone/stone/audit.py) [E25](../../runners/stone/stone/scenes/gusset/models.json) |
| Calibration | Evidence missing | Optical constraints and planned tests exist. Zero bench samples and no traceable mechanical posterior. | [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) |
| Success and failure mechanisms | Partial | Three failures and matched controls reproduce on CPU. GPU bridging is step-sensitive. Independent hardware failure examples and frequencies are missing. | [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) |
| RL effectiveness | Failed | The learner updates and opening has a holdout. L1 remains unmet. No autonomous full-packing success rate has been measured. | [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json) [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) |

## Prioritized decisions

| Owner and step | Next action | Closure test |
| --- | --- | --- |
| [01 Ego and operating practice](#step-01) · Ego | Confirm operating scope with operators, quality and robot owners. | Record allowed strategies, acceptable lean, embodiment, disputes and signoff. |
| [08 Experimental identification and update](#step-08) · Calibration | Measure gussets, bonds, tray clearance and carton thickness. Start with synchronized opening and unloading. | One parameter set predicts held-out angles, moments and final span. Publish residuals and intervals. |
| [04 Solver capability and changes](#step-04) · Solver | Restart bridge violations and training faults from matched initial states. | Retain failures, check contact orientation, impulses and limits, then rerun references and interventions on one candidate. |
| [13 Rollout and policy evaluation](#step-13) · Rollout | Run L1 on one configuration. Train and evaluate a whole-task policy separately. | All L1 conditions pass on one configuration. Report full-task holdouts against random and fixed controls. |

## Fourteen handoffs

| Step | Owner → receiver | Finding | Gap or scope | Records |
| --- | --- | --- | --- | --- |
| [01 Ego and operating practice](#step-01) | Ego → Solver, Task/RL, Calibration | Partial | Source footage is unavailable for independent extraction. Site practice, allowed alternatives and failure prevalence lack review. | [E01](../../evidence/stone/image-priors.json) [E05](../../evidence/stone/protocol-4.1.json) [E26](../../runners/stone/stone/audit.py) [E06](../../evidence/stone/handoffs.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| [02 Critical physical responses](#step-02) | Solver → Calibration, Modeling, Task/RL | Met in scope | The model addresses interlayer friction, crease energy and loss, gusset loading, flexure, grip, compression and secondary support. Moisture, damage and long-term creep are excluded. | [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E13](../../evidence/stone/workflow/controls.json) [E05](../../evidence/stone/protocol-4.1.json) |
| [03 Model, budget and validation design](#step-03) | Solver → Calibration, Modeling, Rollout | Partial | End-to-end training throughput, memory and allowable missed deadlines lack targets. Force and shape validation remain open. | [E05](../../evidence/stone/protocol-4.1.json) [E19](../../evidence/stone/workflow/native.json) [E01](../../evidence/stone/image-priors.json) [E12](../../evidence/stone/workflow/cpu.json) [E21](../../evidence/stone/workflow/sat.json) |
| [04 Solver capability and changes](#step-04) | Solver → Modeling, Task/RL, Rollout | Partial | GPU training still stops. The precision fix has local checks only. | [E19](../../evidence/stone/workflow/native.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E18](../../evidence/stone/workflow/precision.json) [E22](../../evidence/stone/workflow/strict.json) [E14](../../evidence/stone/workflow/drives500.json) |
| [05 Parameters and identifiability](#step-05) | Calibration → Solver, Modeling | Partial | Individual bounds, sensitivities and correlations are missing. Similar angle traces can imply different torques. | [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) [E05](../../evidence/stone/protocol-4.1.json) |
| [06 Priors and uncertainty](#step-06) | Calibration → Solver, Modeling, Task/RL | Partial | Key material ranges, lot variability and correlations lack measurements. | [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E04](../../evidence/stone/validation.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py) |
| [07 Physical prototype](#step-07) | Solver → Calibration, Modeling, Task/RL | Met in scope | A free tray, four creases, four gussets, compliant walls, two wrists and compressible cartons interact in a runnable model. Effective parameters are set. Step 8 addresses their physical values. | [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E05](../../evidence/stone/protocol-4.1.json) [E13](../../evidence/stone/workflow/controls.json) [E12](../../evidence/stone/workflow/cpu.json) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py) |
| [08 Experimental identification and update](#step-08) | Calibration → Solver, Modeling, Task/RL | Evidence missing | Zero auditable bench samples. No synchronized force data, fit versus holdout residuals or posterior ranges. | [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) |
| [09 Production assets and scene](#step-09) | Modeling → Solver, Task/RL | Partial | Die cut, bond lines, loading and camera errors remain open. The simulated top-to-rim span ratio of 1.025 falls below 1.119–1.276 across 12 held-out clips. | [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) |
| [10 Robot and task instance](#step-10) | Task/RL → Rollout, Calibration | Partial | The proxy performs the simulated task. Actual gripper, arm trajectory, drive limits and site tolerances remain unverified. | [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E26](../../runners/stone/stone/audit.py) [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json) |
| [11 Reference drives and failure controls](#step-11) | Task/RL → Rollout, Calibration | Met in scope | Met for the CPU 4.1 reference task. Two related successes and three failures passed 15/15 from reset at 0.5, 0.25 and 0.125 ms. Each success took 3,977 actions. | [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) [E16](../../evidence/stone/workflow/pairs.json) [E05](../../evidence/stone/protocol-4.1.json) |
| [12 RL environment interface](#step-12) | Task/RL → Rollout | Met in scope | Met for interface checks only. Gymnasium and GPU tensor paths use 54 proprioceptive features and 14 actions. Full state is diagnostic. Rewards use progress and separate final predicates. | [E10](../../runners/stone/stone/gpu/tensor.py) [E07](../../runners/stone/stone/paper_gym.py) [E08](../../runners/stone/stone/reports/gusset41/verified.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) |
| [13 Rollout and policy evaluation](#step-13) | Rollout → Task/RL, Solver, Modeling | Failed | The grouped GPU candidate stopped in 5 of 16 launches. No steady-state memory trend, full data-integrity audit or whole-task learning result. | [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) [E24](../../evidence/stone/workflow/launches.json) [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json) [E20](../../evidence/stone/workflow/throughput.json) |
| [14 Scene optimization and baking](#step-14) | Solver → Rollout, Task/RL | Partial | No one baked build has passed physics, intervention, training and speed checks together. Single-world deadline hit rates are 50.04% and 51.14% at 25 Hz. | [E20](../../evidence/stone/workflow/throughput.json) [E21](../../evidence/stone/workflow/sat.json) [E19](../../evidence/stone/workflow/native.json) [E22](../../evidence/stone/workflow/strict.json) [E16](../../evidence/stone/workflow/pairs.json) |

## Training tiers and test scope

Each row is a frozen configuration. Steps and updates cover complete launches. Stopped trials remain in the denominator. A dash indicates unknown. Keep replay, training and physical validation separate.

| Path | Worlds | Done/all | Stops | Seeds | Steps | Longest full run | Updates | Recovered share | Tier |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `gpu-regular` | 32 | 12/16 | 4 | 12 | 153,600 | 12,800 | 300 | — | Unrated |
| `gpu-grouped` | 32 | 11/16 | 5 | 11 | 140,800 | 12,800 | 275 | — | Unrated |
| `hybrid-regular` | 32 | 4/4 | 0 | 4 | 51,200 | 12,800 | 100 | 2 / 51,200 (3.91e-05) | Unrated |
| `hybrid-grouped` | 32 | 4/4 | 0 | 4 | 51,200 | 12,800 | 100 | 1 / 51,200 (1.95e-05) | Unrated |

| Path | Preset | L1 unmet | Not established | Evidence |
| --- | --- | --- | --- | --- |
| `gpu-regular` | `sat_edges_ridge` | stops | recovery rate, invalid data used, memory trend | [E22](../../evidence/stone/workflow/strict.json) [E24](../../evidence/stone/workflow/launches.json) |
| `gpu-grouped` | `sat_edges_ridge_grouped` | stops | recovery rate, invalid data used, memory trend | [E22](../../evidence/stone/workflow/strict.json) [E24](../../evidence/stone/workflow/launches.json) |
| `hybrid-regular` | `sat_edges_ridge` | steps | invalid data used, memory trend | [E23](../../evidence/stone/workflow/hybrid.json) |
| `hybrid-grouped` | `sat_edges_ridge_grouped` | steps | invalid data used, memory trend | [E23](../../evidence/stone/workflow/hybrid.json) |

**gpu-regular / gpu-grouped** · C10 / MuJoCo 4.1.0 / Newton 1.9.0 / MJWarp 4.1.0 / Warp 1.20.1 / RTX 5070 Ti Laptop　32 worlds, four starts, 25 updates per run, horizon 16. Completed runs record actor and critic updates. Invalid batches were rejected before use. Aborts retain seed and preset, with no full hyperparameters or solver flags. Full integrity and memory trends are missing.

**hybrid-regular / hybrid-grouped** · C10 / MuJoCo 4.1.0 / Newton 1.9.0 / MJWarp 4.1.0 / Warp 1.20.1 / RTX 5070 Ti Laptop　32 worlds, four starts, 25 updates per run, horizon 16. CPU replays are recorded per environment and action. A full data-integrity audit and memory trend are missing. The experiment includes a shared-GPU trial.

| Engineering tier | Worlds ≥ | Steps ≥ | Seeds ≥ | Recovery < | Randomization |
| --- | --- | --- | --- | --- | --- |
| L1 | 32 | 100,000 | 3 | 1e-03 | optional |
| L2 | 128 | 10,000,000 | 5 | 1e-05 | basic |
| L3 | 1024 | 100,000,000 | 10 | 1e-06 | full |

All tiers require zero unexpected interruptions, zero invalid training transitions, stable memory and verified updates. Policy performance and physical validity are separate decisions.

## Independent policy tests

**Subtask** · 4.1 CPU opening after scripted approach　Frozen policy. Training seeds 1200–1263, held out 7200–7263. Matched starts in all arms. [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json)

| Arm | Method ID | Success/all | Valid miss | Invalid |
| --- | --- | --- | --- | --- |
| Policy | `policy` | 59/64 | 0 | 5 |
| Baseline | `blind` | 40/64 | 4 | 20 |
| Baseline | `random` | 6/64 | 33 | 25 |

## From operating requirements to criteria

| ID | Kind and owner | Claim or question | Check |
| --- | --- | --- | --- |
| `top` | Project rule · Ego | Extract the top tray only. | Observe lower-layer motion and unwanted pickup. [E05](../../evidence/stone/protocol-4.1.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `order` | Observed · Ego | Long sides rise first in readable views. | Measure both wrist bands on the original clock and count unreadable trials. [E01](../../evidence/stone/image-priors.json) |
| `self_hold` | Project rule · Task/RL | Require at least 160 ms of hands-off opening before loading. | Check hand separation and persistence. Do not prescribe fold angles. [E05](../../evidence/stone/protocol-4.1.json) [E26](../../runners/stone/stone/audit.py) |
| `assist` | Open · Ego | May the first carton help erect the tray on site? | Review with operations and quality staff. Score a separate task variant if allowed. [E05](../../evidence/stone/protocol-4.1.json) [E01](../../evidence/stone/image-priors.json) |
| `transfer` | Project rule · Task/RL | Require six traceable load transfers. | Check grip, lift, carry and support per carton. Record loss and secondary support separately. [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json) |
| `finish` | Open · Ego | Acceptable lean and package damage after release are unresolved. | Quality staff to review lean and dwell tolerances. Damage is outside the model. [E05](../../evidence/stone/protocol-4.1.json) [E01](../../evidence/stone/image-priors.json) |

## From mechanism to parameters and measurements

| Response and phase | Load and model | Parameters and signals | Discriminating test |
| --- | --- | --- | --- |
| **Draw and transfer** `draw`<br>Draw the top tray, Transfer and set down<br>Criteria `top` | Pad traction overcomes interlayer friction. Lower trays and table supply reactions. Free stacked bodies and pad contacts. Track motion of the next layer. | Stack friction and preload, Pad friction and grip force<br>`draw_y` `gap_r` `pad_n` `wrist_fz` | Vary preload and compare slip and lower-tray pickup. [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E05](../../evidence/stone/protocol-4.1.json) |
| **Fold transmission and recoil** `erect`<br>Spread the ends, Bow the sides and release<br>Criteria `order` `self_hold` `assist` | The wrists load the short sides. Diagonal gussets lift the long sides first. The empty tray remains open after release. Passive creases, diagonal gussets, elastic joins and compliant sidewalls. | Crease stiffness and loss, Gusset layout and seam stiffness, Wall bending and residual bow<br>`fold_q` `fold_m` `lag` `bow` `pad_n` | Compare wall motion at matched short-side angle and persistence after release. Synchronous four-panel motion is the counterexample. [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E14](../../evidence/stone/workflow/drives500.json) |
| **Grip and handoff** `carry`<br>First handoff, Place four more<br>Criteria `transfer` | Pad friction supports the load until the tray floor takes over. Closed-chain grippers, pad friction and tray-floor contacts. | Pad friction and grip force, Table friction and tray mass<br>`gap_r` `pad_n` `wrist_fz` `deck_fz` | Require concurrent pad contact and floor load transfer. Seating alone is insufficient. [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json) |
| **Gap, insertion and stability** `insert`<br>Widen the gap, Insert the last carton, Straighten and withdraw<br>Criteria `transfer` `finish` | Neighboring cartons transmit loads. Walls bend, cartons compress and gaps close after release. Two compression zones and compliant sidewalls. | Carton thickness, weight and compression, Wall bending and residual bow, Drift after withdrawal, Table friction and tray mass<br>`compression` `bow` `tilt` `deck_fz` | Change insertion angle and remove straightening. Check compression, tilt, final span and drift. [E13](../../evidence/stone/workflow/controls.json) [E01](../../evidence/stone/image-priors.json) [E05](../../evidence/stone/protocol-4.1.json) |
| **Three outcomes after grip loss** `loss`<br>First handoff, Place four more, Insert the last carton<br>Criteria `transfer` `finish` | After grip loss, secondary support by the wrist, rim and table distinguishes tipping, bridging and falling. Free motion, support history and a finite table edge. | Pad friction and grip force, Grip loss and secondary supports<br>`pad_n` `tilt` `deck_fz` `edge_y` | Change only horizontal push, lift direction or pitch. Separate invalid intervals from loss of the event. [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) [E14](../../evidence/stone/workflow/drives500.json) |

[Channels, units and proposed rates](signals.en.csv) · [Observation sheet](observations.csv)

## Priors and unresolved parameters

A missing range means no credible bounds were supplied. Distinguish scoring rules, image proxies and material parameters.

| Group / parameter | Kind | Meaning | Nominal and unit | Bounds and grounds | Confounders |
| --- | --- | --- | --- | --- | --- |
| `stack` / `tray_mu` | Assumed | Tray surface input shared by stacked trays | 0.48 | — | Preload and normal load [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `grip` / `pad_mu` | Assumed | Finger-pad friction input | 0.9 | — | Grip force, weight and pad wear [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) |
| `crease` / `crease_k` | Assumed | Positive scale k of the crease curve. The short-side linear term is −k with a separate cubic term. | 0.15 N·m/rad | — | Corner geometry and reference angle [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `crease` / `rail_ratio` | Assumed | Long-side factor for crease scale, damping and friction loss | 0.52 | — | Grain and gusset transmission [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E01](../../evidence/stone/image-priors.json) |
| `crease` / `crease_drag` | Assumed | Short-end rotational damping | 0.018 N·m·s/rad | — | Loading speed and seam damping [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `crease` / `crease_loss` | Assumed | Short-end friction loss torque | 0.012 N·m | — | Rate-dependent loss and hysteresis [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `seam` / `seam_k` | Assumed | Join stiffness with a separate high-extension constraint | 1800 N/m | — | Bond, gusset geometry and crease moment [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `seam` / `seam_c` | Assumed | Seam damping | 0.55 N·s/m | — | Crease loss [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `seam` / `board` | Assumed | Wall thickness. Flaps use half the value. | 0.003 m | — | Bond thickness and preload [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `bow` / `rail_root` | Assumed | Effective root stiffness distributed over the upper wall | 1.65 N·m/rad | — | Boundary, dents and fold angle [E27](../../runners/stone/stone/config.py) [E29](../../runners/stone/stone/paper.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `bow` / `rail_bend` | Assumed | Bending coefficient for second differences of wall rotations | 0.012 N·m²/rad | — | Discretization, perspective and bending [E27](../../runners/stone/stone/config.py) [E29](../../runners/stone/stone/paper.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) |
| `slide` / `table_mu` | Assumed | Friction input of the table geometry. Check the effective pair separately. | 0.44 | — | Pair law, floor mass and handoff impulse [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E06](../../evidence/stone/handoffs.json) |
| `slide` / `base_mass` | Assumed | Base mass only. Walls and flaps add inertia. | 0.085 kg | — | Areal density and preload [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E28](../../runners/stone/stone/gusset.py) |
| `fit` / `tray_x` | Assumed | Longitudinal crease spacing | 0.45 m | — | Fold angle and bowing [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `fit` / `width` | Assumed | Assumed carton width | 0.07874 m | — | Tilt and compression [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `fit` / `mass` | Assumed | Assumed carton mass | 0.84 kg | — | Grip force and center of mass [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E06](../../evidence/stone/handoffs.json) |
| `fit` / `face_k` | Assumed | Upper compression stiffness | 2200 N/m | — | Packaging and contents [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `fit` / `lower_k` | Assumed | Lower compression stiffness | 1700 N/m | — | Contents and stroke limits [E27](../../runners/stone/stone/config.py) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) |
| `dwell` / `dwell` | Protocol | Scoring dwell. Earlier tests separately checked 30 seconds. | 0.8 s | — | Observation time and creep [E27](../../runners/stone/stone/config.py) [E04](../../evidence/stone/validation.json) [E05](../../evidence/stone/protocol-4.1.json) |
| `loss` / `loss_event` | Inferred | Grip loss, tipping and crossing detected by events | — s, N | — | Occlusion and secondary support [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |

## Reference commands and initial failures

| Drive | Target | Responses | Trigger and result | Control or intervention |
| --- | --- | --- | --- | --- |
| `success` | Success | `draw` `erect` `carry` `insert` | Load one by one from folded reset and release after straightening. | Remove straightening and check for fewer accepted cartons. [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |
| `paced` | Success | `draw` `erect` `carry` `insert` | Related timing reference with six required handoffs. | Recheck original timestamps and identical physical criteria. This is a related simulation reference. [E12](../../evidence/stone/workflow/cpu.json) [E14](../../evidence/stone/workflow/drives500.json) [E05](../../evidence/stone/protocol-4.1.json) |
| `tip` | Failure | `carry` `loss` | Lateral push, grip loss, secondary left support and tipping. | Remove lateral motion and test whether tipping disappears. [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |
| `bridge` | Failure | `carry` `loss` | Shallow pickup leaves the table and rim sharing support. | Lift vertically from the same start. Mark join violations invalid. [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) |
| `drop` | Failure | `carry` `loss` | Grip loss while rotating out, then passage over the edge. No landing verdict. | Keep aperture and remove pitch. Check if release persists. [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E16](../../evidence/stone/workflow/pairs.json) |

## Evidence and rework by step

<a id="step-01"></a>

### 01 Ego and operating practice · Partial

Owner Ego · Contributors Task/RL, Calibration · Recipients Solver, Task/RL, Calibration

**Acceptance criterion**　Separate intent, process constraints and personal preferences. Assign unresolved decisions.

**Source, clock and visibility**　The repository movie is simulated. Only anonymous optical aggregates are available. In 38 of 97 additional clips both sides were readable. All 38 showed long sides first.

**Practice, expert input and disagreements**　Erection, handoff and angled insertion are demonstrated. Mandatory process details beyond the six-carton arrangement need site review.

**Goal, alternatives and prohibited actions**　Erect the top tray, transfer six cartons and leave them standing. Wrist paths may vary. Object states may not be assigned.

**Gap**　Source footage is unavailable for independent extraction. Site practice, allowed alternatives and failure prevalence lack review.

**Next action**　Have operators and quality staff review carton-assisted erection, optional straightening and acceptable lean.

Inputs Ego · Revisit [01](#step-01) · Evidence [E01](../../evidence/stone/image-priors.json) [E05](../../evidence/stone/protocol-4.1.json) [E26](../../runners/stone/stone/audit.py) [E06](../../evidence/stone/handoffs.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml)

<a id="step-02"></a>

### 02 Critical physical responses · Met in scope

Owner Solver · Contributors Ego, Calibration, Modeling · Recipients Calibration, Modeling, Task/RL

**Acceptance criterion**　Trace each response to a load path, an independent readout and a falsifiable hypothesis.

**Constitutive behavior and coupling**　The model addresses interlayer friction, crease energy and loss, gusset loading, flexure, grip, compression and secondary support. Moisture, damage and long-term creep are excluded.

Inputs [01](#step-01) · Revisit [01](#step-01), [02](#step-02) · Evidence [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E13](../../evidence/stone/workflow/controls.json) [E05](../../evidence/stone/protocol-4.1.json)

<a id="step-03"></a>

### 03 Model, budget and validation design · Partial

Owner Solver · Contributors Calibration, Task/RL, Rollout · Recipients Calibration, Modeling, Rollout

**Acceptance criterion**　Specify model, omissions, time budgets, rejection tests and independent validation.

**Alternatives, trade-offs and limits**　Treat paperboard as a shell in reality and a passive panel assembly in simulation. Rigid floor and intact joins limit claims to motion and load paths.

NVIDIA GeForce RTX 5070 Ti Laptop GPU · `control_hz` 25 Hz · `dt_ms` 0.5 ms · `substeps` 80 substeps · `min_rtf` 0.8 RTF · `min_train_steps_per_s` — · `max_memory_mib` — · `deadline_ms` 40 ms · `min_on_time_pct` —

The RTF target applies only to the native-contact reference. The 40 ms control period has a separate deadline test.

**Verification, validation, UQ and dynamics**　Check resolution, balance and limits. Compare optical timing and held-out final shape. Vary geometry and friction to locate verdict changes.

**Gap**　End-to-end training throughput, memory and allowable missed deadlines lack targets. Force and shape validation remain open.

**Next action**　Freeze training budgets and physical tolerances. Define a separate deadline target if online control is needed.

Inputs [01](#step-01), [02](#step-02) · Revisit [01](#step-01), [02](#step-02), [03](#step-03) · Evidence [E05](../../evidence/stone/protocol-4.1.json) [E19](../../evidence/stone/workflow/native.json) [E01](../../evidence/stone/image-priors.json) [E12](../../evidence/stone/workflow/cpu.json) [E21](../../evidence/stone/workflow/sat.json)

<a id="step-04"></a>

### 04 Solver capability and changes · Partial

Owner Solver · Contributors Calibration, Rollout · Recipients Modeling, Task/RL, Rollout

**Acceptance criterion**　Separate native capability, model extensions and acceleration. Retest each change under matched conditions.

**Native coverage and missing behavior**　MuJoCo 4.1.0 with Newton 1.9.0 and MJWarp 4.1.0. The model supplies passive gussets. Contact orientation, thin walls and degeneracies need additional checks.

**Implementation and performance control**　Native contacts retained at 0.5 ms gave paired RTF 0.454 → 0.815. The separate fixed-contact assembly and solve comparison gave 1.48×.

**Detection, fallback and regression**　In both schedules the precision extension reduced flags from 10 to 0 across 729 poses and passed 9/9 restarts. CPU re-integration is a separate hybrid path.

**Gap**　GPU training still stops. The precision fix has local checks only.

**Next action**　Freeze one solver path and replay fault poses, failed seeds, local impulses and full drives.

Inputs [02](#step-02), [03](#step-03) · Revisit [02](#step-02), [03](#step-03), [04](#step-04) · Evidence [E19](../../evidence/stone/workflow/native.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E18](../../evidence/stone/workflow/precision.json) [E22](../../evidence/stone/workflow/strict.json) [E14](../../evidence/stone/workflow/drives500.json)

<a id="step-05"></a>

### 05 Parameters and identifiability · Partial

Owner Calibration · Contributors Solver, Ego · Recipients Solver, Modeling

**Acceptance criterion**　Separate material, geometry, drive and numerical quantities. Identify confounding, bounds and minimum tests.

**Identifiable quantities and confounders**　The case defines 9 calibration groups and 12 proposed channels. Video constrains phase, displacement and tilt. Motion alone confounds friction, grip force and mass.

**Excitation, readouts and rejection**　Plans cover cyclic creases, bilateral corner loading, compression and slip under known loads. Each group has a rejection rule.

**Gap**　Individual bounds, sensitivities and correlations are missing. Similar angle traces can imply different torques.

**Next action**　Separate geometry from seam stiffness, then separate crease energy, dissipation and wrist loading.

Inputs [02](#step-02), [03](#step-03), [04](#step-04) · Revisit [02](#step-02), [03](#step-03), [05](#step-05) · Evidence [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv) [E05](../../evidence/stone/protocol-4.1.json)

<a id="step-06"></a>

### 06 Priors and uncertainty · Partial

Owner Calibration · Contributors Ego, Solver, Modeling · Recipients Solver, Modeling, Task/RL

**Acceptance criterion**　Trace values and units to sources. Justify bounds or demonstrate that remaining unknowns do not change the conclusion.

**Joint variation and sensitivity**　In 96 trials on 3.17.0 at assumed ±1% and ±8% perturbations, 73 matched, 2 were valid with a different result and 21 exceeded limits. These are stress tests.

**Gap**　Key material ranges, lot variability and correlations lack measurements.

**Next action**　Document bounds, sources and correlations for dominant parameters. Resolve combinations that change failure classification first.

Inputs [05](#step-05) · Revisit [02](#step-02), [05](#step-05), [06](#step-06) · Evidence [E01](../../evidence/stone/image-priors.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E04](../../evidence/stone/validation.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py)

<a id="step-07"></a>

### 07 Physical prototype · Met in scope

Owner Solver · Contributors Modeling, Calibration, Task/RL · Recipients Calibration, Modeling, Task/RL

**Acceptance criterion**　Excite, measure, replay and challenge the critical mechanisms. Expose the parameters needed to run the prototype.

**Minimum geometry, configuration and freedoms**　A free tray, four creases, four gussets, compliant walls, two wrists and compressible cartons interact in a runnable model. Effective parameters are set. Step 8 addresses their physical values.

**Mechanism tests, negative controls and outputs**　At the long band’s 20% crossing, short-band fractions are 75% in footage, 0% for four panels and 78.3% with gussets. Lags are 0.90, 0 and 1.76 s. Different action windows limit attribution in the earlier optical comparison. The 4.1 CPU matched interventions passed 12/12.

Inputs [03](#step-03), [04](#step-04), [05](#step-05), [06](#step-06) · Revisit [02](#step-02), [03](#step-03), [04](#step-04), [05](#step-05), [06](#step-06) · Evidence [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E05](../../evidence/stone/protocol-4.1.json) [E13](../../evidence/stone/workflow/controls.json) [E12](../../evidence/stone/workflow/cpu.json) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py) [E29](../../runners/stone/stone/paper.py)

<a id="step-08"></a>

### 08 Experimental identification and update · Evidence missing

Owner Calibration · Contributors Ego, Solver · Recipients Solver, Modeling, Task/RL

**Acceptance criterion**　Evaluate the fitted model on independent conditions. A waiver needs evidence that prior uncertainty is immaterial for the intended use.

**Specimens, instruments, excitation and split**　Plan empty-tray loading at multiple speeds, splitting by specimen and speed. Separately weigh and gauge cartons and measure pad slip.

**Fit, intervals and holdout residuals**　Video constrains timing. No mechanical posterior is available.

**Reason to measure or waive**　Lag and final shape still disagree, so no waiver is supported. The observation sheet is a blank acquisition form.

**Gap**　Zero auditable bench samples. No synchronized force data, fit versus holdout residuals or posterior ranges.

**Next action**　Inspect die cut and glue lines, then record crease moment, both angles and residual opening. Hold out another tray and speed.

Inputs [05](#step-05), [06](#step-06), [07](#step-07) · Revisit [02](#step-02), [03](#step-03), [05](#step-05), [06](#step-06), [07](#step-07) · Evidence [E01](../../evidence/stone/image-priors.json) [E11](../../cases/C10/observations.csv)

<a id="step-09"></a>

### 09 Production assets and scene · Partial

Owner Modeling · Contributors Ego, Solver, Calibration · Recipients Solver, Task/RL

**Acceptance criterion**　Trace render, collision and inertial geometry separately. Retest responses and controls after asset substitution.

**Drawings, frames, dimensions and materials**　Candidate 2F-85 mesh and 11 stacked trays. Nominal stack width is 6 × 78.74 = 472.44 mm. Upright clearance is approximately 450 − 3 = 447 mm. The 25.44 mm difference depends on assumed dimensions. Separately measure carton compression, lean and wall bow.

**Proxies and asset substitution**　Visual surfaces, collision seams and dynamic hinges can be inspected separately. Measured-asset substitution remains untested.

**Gap**　Die cut, bond lines, loading and camera errors remain open. The simulated top-to-rim span ratio of 1.025 falls below 1.119–1.276 across 12 held-out clips.

**Next action**　Measure carton thickness and upright clearance. Check camera and scale. Substitute measured geometry, inertia and walls, then retest span, phase and insertion force.

Inputs [01](#step-01), [07](#step-07), [08](#step-08) · Revisit [02](#step-02), [03](#step-03), [07](#step-07), [08](#step-08), [09](#step-09) · Evidence [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E01](../../evidence/stone/image-priors.json) [E27](../../runners/stone/stone/config.py) [E28](../../runners/stone/stone/gusset.py)

<a id="step-10"></a>

### 10 Robot and task instance · Partial

Owner Task/RL · Contributors Ego, Modeling, Solver · Recipients Rollout, Calibration

**Acceptance criterion**　The embodiment can execute allowed actions. Distinguish success, physical failure, timeout and numerical faults.

**Embodiment, reach, actuation and sensing**　Two six-DoF wrists plus one aperture each. The 2F-85 is a candidate. Arms are proxies.

**Independent predicates, conditions and anti-cheat**　At 25 Hz require opposing loads for 40 ms and hands-off persistence for 160 ms. For each carton require bilateral grip, lift, carry and 8 ms overlap with at least 30% of the weight on the deck. Require tilt below 4° and all final checks for 20 consecutive steps after release.

**Gap**　The proxy performs the simulated task. Actual gripper, arm trajectory, drive limits and site tolerances remain unverified.

**Next action**　Have Task/RL and Ego confirm embodiment and process limits. Check full-arm reach and collisions.

Inputs [01](#step-01), [03](#step-03), [09](#step-09) · Revisit [01](#step-01), [03](#step-03), [09](#step-09), [10](#step-10) · Evidence [E02](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) [E03](../../runners/stone/stone/scenes/gusset/full.xml) [E25](../../runners/stone/stone/scenes/gusset/models.json) [E26](../../runners/stone/stone/audit.py) [E05](../../evidence/stone/protocol-4.1.json) [E06](../../evidence/stone/handoffs.json)

<a id="step-11"></a>

### 11 Reference drives and failure controls · Met in scope

Owner Task/RL · Contributors Ego, Solver · Recipients Rollout, Calibration

**Acceptance criterion**　Replay permitted actions from the specified start, including the target failures. Test causes with matched interventions.

**References, alignment and replay**　Met for the CPU 4.1 reference task. Two related successes and three failures passed 15/15 from reset at 0.5, 0.25 and 0.125 ms. Each success took 3,977 actions.

**Failure triggers, interventions and invalid trials**　GPU at 0.5 ms passed 4/5 regular and 5/5 grouped, then 5/5 each at 0.25 ms. A post-bridge internal join reached 2.553 mm against 2.5 mm. Of 80 interventions 74 passed. Of 20 bridge pairs, 2 regular and 4 grouped were invalid. Exclude them from physical failures.

Inputs [07](#step-07), [09](#step-09), [10](#step-10) · Revisit [01](#step-01), [02](#step-02), [07](#step-07), [08](#step-08), [09](#step-09), [10](#step-10) · Evidence [E12](../../evidence/stone/workflow/cpu.json) [E13](../../evidence/stone/workflow/controls.json) [E14](../../evidence/stone/workflow/drives500.json) [E15](../../evidence/stone/workflow/drives250.json) [E16](../../evidence/stone/workflow/pairs.json) [E05](../../evidence/stone/protocol-4.1.json)

<a id="step-12"></a>

### 12 RL environment interface · Met in scope

Owner Task/RL · Contributors Solver, Rollout · Recipients Rollout

**Acceptance criterion**　Test interfaces, rewards, resets, fault handling and privileged information. Define a test plan for the target tier.

**Observation, action and reward**　Met for interface checks only. Gymnasium and GPU tensor paths use 54 proprioceptive features and 14 actions. Full state is diagnostic. Rewards use progress and separate final predicates.

**Resets, isolation and training path**　CPU checked 23 starts. Each GPU schedule tested 2,520 transitions in 24 mixed worlds. Same-step reset preserves the terminal observation. Strict runs reject faults. Hybrid recovery is separate.

Inputs [03](#step-03), [10](#step-10), [11](#step-11) · Revisit [03](#step-03), [10](#step-10), [11](#step-11), [12](#step-12) · Evidence [E10](../../runners/stone/stone/gpu/tensor.py) [E07](../../runners/stone/stone/paper_gym.py) [E08](../../runners/stone/stone/reports/gusset41/verified.json) [E17](../../evidence/stone/workflow/diagnostics.json) [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json)

<a id="step-13"></a>

### 13 Rollout and policy evaluation · Failed

Owner Rollout · Contributors Task/RL, Solver, Calibration · Recipients Task/RL, Solver, Modeling

**Acceptance criterion**　Qualify one delivery configuration. Report all four RL dimensions with explicit task scopes.

**Trainability**　Of 32 GPU-only trials, 23 completed with 575 updates and 294,400 environment steps. Counts cover completed trials only.

**Stability**　Nine stopped with contact-frame error 0x400000. All eight hybrid trials completed with three CPU replays. Each schedule supplied 51,200 steps.

**Scalability**　Tests cover replay in 64 worlds and training in 32. Single-world SAT and 64-world grouping have different baselines. L2 and L3 training scales remain untested.

**Learnability**　On matched 4.1 opening holdouts the frozen policy achieved 59/64, fixed actions 40/64 and random 6/64. Whole-task success uses reference commands only.

**Gap**　The grouped GPU candidate stopped in 5 of 16 launches. No steady-state memory trend, full data-integrity audit or whole-task learning result.

**Next action**　Freeze one build, retain failed seeds, add new seeds and account for all trials. Test a policy from reset on unseen layouts and materials.

Inputs [10](#step-10), [11](#step-11), [12](#step-12) · Revisit [03](#step-03), [04](#step-04), [08](#step-08), [09](#step-09), [10](#step-10), [11](#step-11), [12](#step-12) · Evidence [E22](../../evidence/stone/workflow/strict.json) [E23](../../evidence/stone/workflow/hybrid.json) [E24](../../evidence/stone/workflow/launches.json) [E09](../../runners/stone/stone/reports/gusset41/opening/metrics.json) [E20](../../evidence/stone/workflow/throughput.json)

<a id="step-14"></a>

### 14 Scene optimization and baking · Partial

Owner Solver · Contributors Modeling, Task/RL, Rollout · Recipients Rollout, Task/RL

**Acceptance criterion**　Freeze both builds and retest physics, failures, policy and speed together. Document a waiver if already within budget.

**Bottlenecks, changes and timing**　64-world scheduling gave 199.96 → 411.89 transitions/s. Single-world SAT gave 18.83 → 25.90 steps/s. Last insertion took 46.90 s against 27.44 s.

**Baking scope and invalidation**　The assembly study includes precomputation. Revisit caches and constraints after geometry, topology, material, contact or engine changes. Do not bake object motions or successful contacts.

**Matched regression and release scope**　Replay, learning and frozen-pose precision tests are independent comparisons. Their ratios cannot be multiplied. Local fixes have no unified release verdict.

**Gap**　No one baked build has passed physics, intervention, training and speed checks together. Single-world deadline hit rates are 50.04% and 51.14% at 25 Hz.

**Next action**　Resolve bridge and contact faults first. Regress the frozen assets in matched pairs. Retest last-carton deadlines if online control is required.

Inputs [03](#step-03), [09](#step-09), [13](#step-13) · Revisit [03](#step-03), [04](#step-04), [07](#step-07), [09](#step-09), [10](#step-10), [11](#step-11), [12](#step-12), [13](#step-13) · Evidence [E20](../../evidence/stone/workflow/throughput.json) [E21](../../evidence/stone/workflow/sat.json) [E19](../../evidence/stone/workflow/native.json) [E22](../../evidence/stone/workflow/strict.json) [E16](../../evidence/stone/workflow/pairs.json)

## Evidence index

The review data pins full hashes and both case editions. Extracts support only the stated findings. Availability of raw captures and weights depends on each protocol.

| ID | Source | Type | SHA-256 prefix |
| --- | --- | --- | --- |
| E01 | [Anonymized video statistics and occlusion](../../evidence/stone/image-priors.json) | `optical_summary` | `f66345ef1512` |
| E02 | [Candidate gripper mesh provenance](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) | `asset` | `f17f26ddf9b1` |
| E03 | [Archived geometry and creases](../../runners/stone/stone/scenes/gusset/full.xml) | `asset` | `c848a94d41e3` |
| E04 | [Earlier step-size, dwell and perturbation study](../../evidence/stone/validation.json) | `simulation_result` | `331a1ef56b0d` |
| E05 | [Repository 4.1 actions and scoring](../../evidence/stone/protocol-4.1.json) | `protocol` | `d33e054e7f05` |
| E06 | [Per-carton handoffs](../../evidence/stone/handoffs.json) | `simulation_result` | `42ea0e1bf962` |
| E07 | [Action replay and episode semantics](../../runners/stone/stone/paper_gym.py) | `code` | `baae84d467d0` |
| E08 | [4.1 start checks](../../runners/stone/stone/reports/gusset41/verified.json) | `simulation_result` | `0de8c12999d7` |
| E09 | [4.1 frozen opening-policy holdout](../../runners/stone/stone/reports/gusset41/opening/metrics.json) | `rl_result` | `3fb2f522ff82` |
| E10 | [Repository tensor interface](../../runners/stone/stone/gpu/tensor.py) | `code` | `d68444ef0d94` |
| E11 | [Blank observation template, zero samples](../../cases/C10/observations.csv) | `protocol` | `af9f216344ef` |
| E12 | [CPU drives at three step sizes](../../evidence/stone/workflow/cpu.json) | `simulation_result` | `395eec1a7e00` |
| E13 | [CPU paired interventions](../../evidence/stone/workflow/controls.json) | `simulation_result` | `4b1639b1e699` |
| E14 | [Crossed edges at 0.5 ms](../../evidence/stone/workflow/drives500.json) | `simulation_result` | `90347554a897` |
| E15 | [Crossed edges at 0.25 ms](../../evidence/stone/workflow/drives250.json) | `simulation_result` | `b271517a47d5` |
| E16 | [80 GPU action interventions](../../evidence/stone/workflow/pairs.json) | `simulation_result` | `36e8193c6a1c` |
| E17 | [Solves, heterogeneous resets and repeats](../../evidence/stone/workflow/diagnostics.json) | `simulation_result` | `f05145243b8f` |
| E18 | [Local precision checks](../../evidence/stone/workflow/precision.json) | `simulation_result` | `da02e2abe21e` |
| E19 | [Native-contact crossover](../../evidence/stone/workflow/native.json) | `benchmark` | `17044a3e79fa` |
| E20 | [Fixed-contact solver and scheduling comparisons](../../evidence/stone/workflow/throughput.json) | `benchmark` | `aa73c1cc6513` |
| E21 | [Single-world SAT and 25 Hz deadlines](../../evidence/stone/workflow/sat.json) | `benchmark` | `19b1d546517f` |
| E22 | [32 GPU-only training launches including stops](../../evidence/stone/workflow/strict.json) | `rl_result` | `4ec4d12c891b` |
| E23 | [8 hybrid training launches](../../evidence/stone/workflow/hybrid.json) | `rl_result` | `ed8fd6da2381` |
| E24 | [Launch dimensions and original summary hashes](../../evidence/stone/workflow/launches.json) | `rl_result` | `a4248bd6050b` |
| E25 | [Model fingerprint and actuation checks](../../runners/stone/stone/scenes/gusset/models.json) | `asset` | `e5d6d257fac7` |
| E26 | [Contact and support scoring](../../runners/stone/stone/audit.py) | `code` | `0621c1b6fc78` |
| E27 | [Task configuration and presets](../../runners/stone/stone/config.py) | `code` | `604d920404bb` |
| E28 | [Passive creases and corner joints](../../runners/stone/stone/gusset.py) | `code` | `c968a104a100` |
| E29 | [Wall discretization and bending energy](../../runners/stone/stone/paper.py) | `code` | `830560b89d6b` |

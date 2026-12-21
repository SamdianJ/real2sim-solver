# Real2Sim workflow from an egocentric demonstration to an RL environment

[中文](WORKFLOW.zh.md) · [Stone by team](../cases/C10/REVIEW.en.html) · [Workflow Schema](../schema/workflow.schema.json) · [Completed Stone record](../cases/C10/workflow.json) · [Stone assessment](../cases/C10/ACCEPTANCE.en.md) · [Six-section case specification](../CONTRIBUTING.md) · [Gallery rubric](../schema/rubric.json)

**Keep the 14 deliverables and use them to make three decisions.** Agree on the task in the workplace, determine what the simulation can explain, then qualify a specific training build. A working prototype, physical validity, training reliability and policy success each warrant their own conclusion. Downstream developers can use an unconfirmed prototype if its limitations travel with it.

| Decision | When | Evidence for the decision | If unresolved |
| --- | --- | --- | --- |
| Ego → testable definition | 01–03, with Task/RL from the outset | Goal, process constraints, alternative routes, prohibited behavior, real failures, candidate robot, budget and independent test data | Keep competing hypotheses and assign an owner and a discriminating test |
| Definition → executable simulation task | 02–11, iterating through identification | Critical loads and responses are representable, parameters trace back to sources or explicit unknowns, interventions separate causes | Distinguish missing mechanisms, geometry errors, confounded parameters and numerical errors before rework |
| Simulation task → releasable RL environment | 12–14, repeating 13 on the release build | Match the interfaces, sustained training, policy tests and physical regression on one build. Specify which uses the evidence supports | Isolate the fault, retain the original failure, change one factor and retest. Count new configurations separately |

## One scene and one chain of evidence

Keep the six-section [case Schema](../schema/case.en.schema.json) as the source of task physics. Add one `workflow.json` per case, bound to the ID, version and SHA-256 of both language editions. Each `x-handoff` in the shared Schema gives the inputs, proposed owner, contributors, recipients, output fields, acceptance criterion, case links and rework routes. The instance records actual assignments, findings, evidence, reviews, gaps and next actions. The bilingual `ACCEPTANCE.*.md` reports and `REVIEW.*.html` offline pages derive from this record. Enter numbers, samples, evidence paths and statuses once.

Trace one question through a review. For Stone, **how does the empty tray stand open?**

1. **Requirement.** The project requires the empty tray to stand after release. Long walls rise first in readable videos. Operations and quality reviewers still need to decide whether the first carton can assist.
2. **Causal hypothesis.** Wrist loads on the short ends reach the long walls through diagonal gussets. Creases and bonds influence the residual opening. A model with four synchronously driven walls would lose the observed phase difference.
3. **Measurements.** Compare long-wall angles at fixed short-wall angles, moments during loading and unloading, and residual opening. Mark occlusions. Two wrist views of one trial are dependent.
4. **Prototype and task.** Command only wrists and grippers. Leave the tray base free. Use original clocks for descriptive comparisons, then match initial state, loading and observation model for interventions. Repeat with any new die cut or seam.
5. **Verdict.** At the left wrist's 20% long-band crossing, the short band retains 75% in footage, 0% with the old panels and 78.3% with gussets. Corresponding lags are 0.90, 0 and 1.76 seconds. Action windows and occlusion differ. This supports the opening order. Mechanical calibration remains open. See [optical aggregates](../evidence/stone/image-priors.json) and [prototype checks](../cases/C10/ACCEPTANCE.en.md#step-07).

## Fourteen deliverables across six teams

The following assignments are proposed. Owners maintain records and recipients check suitability for the next step. Consult the Schema and scene report for all contributors and rework routes.

| Step | Owner → main recipients | Deliverable and review question |
| --- | --- | --- |
| 01 Task, semantics and practice | Ego → Solver, Task/RL, Calibration | Record footage, clocks, occlusions, phases, operator intent, process sources and disagreements. Would another method pass? |
| 02 Critical physics | Solver → Calibration, Modeling, Task/RL | Map entities, states, material laws, coupled fields, contacts and constraints to forces and observable responses |
| 03 Model and budget | Solver → Calibration, Modeling, Rollout | Compare alternatives and omissions. Freeze scales, tolerances, time and memory budgets, splits and rejection rules |
| 04 Solver selection and extension | Solver → Modeling, Task/RL, Rollout | Construct a minimal counterexample and native baseline. Separate model extensions, numerical fixes and acceleration. Define fallback |
| 05 Identifiability | Calibration → Solver, Modeling | Specify quantities, units, plausible ranges, identifiable combinations, confounders, excitation and resolution |
| 06 Priors and UQ | Calibration → Solver, Modeling, Task/RL | Source nominal values, bounds and correlations. Propagate uncertainty to find changes in success, failure or safety decisions |
| 07 Physical prototype | Solver → Calibration, Modeling, Task/RL | Deliver a runnable fixture with essential geometry, model, exposed parameters, readouts and controls. Physical values may remain uncertain |
| 08 Experimental update | Calibration → Solver, Modeling, Task/RL | Document samples, instruments, fit and test partitions, intervals, independent residuals and decision sensitivity |
| 09 Assets and scene | Modeling → Solver, Task/RL | Trace frames, dimensions and sources for visual, collision and inertial assets. Compare responses and controls before and after substitution |
| 10 Robot and task instance | Task/RL → Rollout, Calibration | Implement robot, drive limits, reach, latency, reset distribution, independent scoring and termination rules |
| 11 Reference commands | Task/RL → Rollout, Calibration | Replay from reset with clock alignment. Identify initiating failures and secondary support. Change one factor and retain invalid trials |
| 12 RL interface | Task/RL → Rollout | Test observations, actions, rewards, resets, privileged data boundaries, fault isolation and asynchronous endings. Define the tier campaign |
| 13 Rollout | Rollout → Task/RL, Solver, Modeling | Retain all launches. Report trainability, stability, scalability and learnability by configuration, seed and task scope |
| 14 Optimization and baking | Solver with Modeling and Task/RL → Rollout | Profile, trace cache dependencies and invalidation, then compare paired timings. Repeat 11–13 and revisit 07–09 after physical changes |

## Decisions to settle in review

### 01–03　Agree on scope before model selection

Ego brings together operators, process and quality reviewers, device documents and Lightwheel experience. For each claim record source, equipment scope, visible facts, interpretations, allowed alternatives, prohibitions, dissent and decision owner. Task/RL proposes embodiment constraints and success conditions early, then implements the concrete robot and predicates at 10. Allow “unobservable” as a finding. Assign whole sites, specimens, operators, operating conditions or trials to development, calibration and holdout. Track duplicate clips to avoid leakage between adjacent frames.

**Ethernet cable example.** Confirm the work order, port, permitted actions, cable routing and whether link recovery is in scope. Record alignment, full seating, latch engagement, release, correct port and link recovery separately. Mechanical simulation can report engagement and release. Link state needs device evidence.

- [Oracle 4900 cabling instructions](https://docs.oracle.com/en/industries/communications/acme-packet/acme-packet-4900/install/cabling-acme-packet-system.html) discuss engagement and cable tension on that device. [Separate removal instructions](https://docs.oracle.com/cd/E51475_01/pdf/E52874.pdf#page=34) illustrate latch release. Check the actual connector, boot, clearance and site procedure.
- [IEC 60512-13-2 test 13b](https://webstore.iec.ch/en/publication/2327) excludes latch and locking action from its insertion and withdrawal measurement. Design separate tests for baseline drag and retention. This reference supplies no site-specific latch threshold.
- Consider the competing hypothesis that friction alone keeps a plug in place briefly. Within specified loading limits compare displacement, recoil and retention on matched samples with an engaged and a released latch. Hold out another cable. A final pose or a sound leaves the locking force unknown.

### 03–08　Separate model choice, numerical error and parameter uncertainty

For each response specify action, load path, readout, competing explanation, discriminating test and tolerance. A prototype may omit textures while retaining load-bearing geometry, inertia, contact, boundaries and freedoms.

| Decision | Evidence | Stone example |
| --- | --- | --- |
| Verification, numerical implementation | Unit reference or independent calculation, time/mesh/tolerance refinement, backend comparison, restarts at faults | The regular GPU bridge exceeded a limit at 0.5 ms and passed at 0.25 ms. Retain both |
| Validation, agreement with real objects | Predefined holdouts, instrument and observation uncertainty, event and amplitude error | The final span ratio of 1.025 falls below 1.119–1.276 in 12 held-out clips. Revisit perspective, dimensions and compliance |
| UQ, applicable range | Parameter bounds and sources, structural, observation and numerical error, dependence and decision changes | Earlier ±1% and ±8% perturbations are hypothetical stress tests. Production frequencies remain unknown |
| Dynamics, load transfer | Contact direction, impulse, momentum balance, handoff, spurious energy | Cross-check pad forces, tray loading, table reaction and post-release drift |

Use the project's VVUG terminology. Uncertainty Qualification states the limits of use. The six-section field `uncertainty_quantification` carries quantitative evidence. [NASA-STD-7009](https://standards.nasa.gov/standard/NASA/NASA-STD-7009) offers methodological context on intended use and evidence. No compliance is asserted.

**Model versus solver.** Restore missing geometry and load-carrying degrees of freedom first. Test the simplest adequate native representation. For missing constitutive history, thin-wall contact or coupling, compare an external model and a kernel change on a minimal counterexample. Sensitivity to integration step or contact ordering warrants numerical checks. A stable solution with speed-dependent residuals warrants a review of constitutive laws and identification. Hold input, geometry, contact and precision fixed in the appropriate comparisons.

**Separate clocks.** At 25 Hz and 0.5 ms each command covers 80 integration steps. Also report full replay RTF, end-to-end training transitions per second and peak memory on named hardware. For online control give 40 ms deadline compliance, tail latency and the slowest phase. Derive throughput from training volume and wall time. Specify whether rendering, resets, learning and compilation are timed. Leave unagreed targets empty.

**When to measure.** Distinguish independently identifiable quantities, joint combinations, unidentifiable quantities and numerical settings. Prioritize measurements that can change decisions. Add an independent excitation or sensor for confounded values. If no plausible parameters explain held-out behavior, revisit 02–04 or 09. Waive 08 only for the stated use with evidence that remaining uncertainty is immaterial and documented receiver acceptance. Reassess on changes in use.

### 09–14　Freeze and assess one configuration

- Modeling records visual meshes, collision proxies, masses, inertias, frames and units separately. Retest contacts, loads and failure boundaries after substitution. Retest visual policies even after appearance-only changes.
- Task/RL scores the authorized goals and process constraints independently of reward. Prevent direct object edits, hidden forces, future commands and privileged scoring data in policy inputs. Allow alternative methods. Separate success, physical failure, timeout, numerical invalidity and training interruption. A causal intervention tests disappearance of one event. Report whole-task success separately.
- Rollout tests real observations, actions, updates, resets, final observations and isolation. Distinguish externally imposed truncation from task termination and bootstrap from the correct observation. See [Gymnasium on time limits](https://gymnasium.farama.org/v0.26.3/tutorials/handling_time_limits/). Exclude invalid transitions and retain the world and time of recovery or isolation.
- Solver and Modeling may cache static topology, geometry-derived constants and sparsity structures. Never cache desired contacts, future actions or successful poses, or drop difficult cases. Check invalidation after changes to engine, assets, numerics, contact or randomization. For a learned simulator document training domain, out-of-domain detection, long-horizon error, failure boundaries and fallback cost. [Research on learned simulation](https://proceedings.mlr.press/v119/sanchez-gonzalez20a.html) gives methodological context. Stone has no evidence qualifying this route.
- Before and after optimization use matched actions, starts, seeds, timing scope and frozen policy. Compare physical responses, success and failure distributions, invalid rates, throughput and latency. Retrain if needed to assess sample efficiency. A measured budget pass and receiver acceptance can justify skipping 14. Repeat 13 for the release build.

### Engineering tiers L1–L3

| Internal target | Concurrent worlds ≥ | Complete steps ≥ | Distinct completed seeds ≥ | Recovered share strictly below | Domain randomization |
| --- | ---: | ---: | ---: | ---: | --- |
| L1 | 32 | 100,000 | 3 | 10⁻³ | Optional |
| L2 | 128 | 10,000,000 | 5 | 10⁻⁵ | Basic |
| L3 | 1,024 | 100,000,000 | 10 | 10⁻⁶ | Full |

**Shared conditions.** No unexpected interruptions, no invalid transitions used for learning, stable memory after warmup and verified updates. These are project targets. Predeclare launch lists and observation windows, keeping environment, assets, solver, hardware, backend, reset distribution and training protocol fixed within each group. Record every seed and outcome. Credit complete runs only and retain all stops. Inspect the longest uninterrupted run and distribution separately. Specify any minimum duration per run explicitly.

One world taking one control action counts as one transition. For 32 worlds, 16 rollout steps and 25 updates, a full run contributes 12,800 steps. Recovery share counts affected world-transitions divided by complete steps. Count repeated attempts on one transition once. A stop or missing recovery history leaves the overall rate unknown. Separate CPU recovery, GPU-only, schedule variants and baked builds. Document dominant axes and ranges for basic randomization. For full randomization cover the approved joint distribution, boundaries and held-out combinations. Justify ranges.

**Report four dimensions.** Trainability covers real updates and data integrity. Stability covers interruptions, recovery, anomalies and memory trends. Scalability compares parallelism, throughput, memory and bottlenecks on matched configurations. Learnability covers policy scope, available observations, training budget, baselines, independent test starts, failure distribution and sample count. Separate references, phase resets, scripted approaches and full tasks from reset. Engineering qualification alone establishes neither physical validity nor policy success.

## Author, review and update

1. Create bilingual six-section case records using the [contribution guide](../CONTRIBUTING.md). Initialize directly for an existing case. The C11 example below assumes no prior workflow record. Initialization refuses to overwrite a file.
2. In `workflow.json` specify intended use, tier, actual owners and candidate. Inspect `properties.steps.properties.<step>` for handoff rules and output fields. Pair prose in `zh` and `en`. Supply relative paths, kinds and full hashes for evidence. Keep references, observations, simulation and expert records distinct.
3. After freezing cases and evidence, render and check. When updating a case revisit affected conclusions and reviews before changing both case hashes. Limit older results to their original builds. Refreshing a hash cannot substitute for regression.

```sh
python tools/workflow.py init C11 --as-of 2026-12-20
python tools/workflow.py render C11
python tools/workflow.py check
python tools/check.py
python -m unittest discover -s tests
```

Maintain shared rules in [workflow_model.py](../tools/workflow_model.py). After `python tools/workflow.py schema`, revalidate all records. The [checker](../tools/workflow.py) checks structure, links, evidence integrity, waivers and tier arithmetic. A clean check establishes consistency. Technical judgment remains with reviewers.

| Status | Use |
| --- | --- |
| `pending` | Unassessed. Outputs can be null at initialization |
| `met` | Evidence covers the stated step and scope. Scene release and formal acceptance are separate decisions |
| `partial` | Partial evidence with a gap and a next action |
| `missing` | Essential evidence absent. Identify the information required and why |
| `failed` | A measured result triggered rejection. Preserve original failure and retest action |
| `waived` | Steps 08 and 14 only. Give intended use, grounds, evidence and documented receiver acceptance |

### How the six teams link their records

| Fields | Rule | Stone example |
| --- | --- | --- |
| `01.outputs.criteria` → `02.outputs.responses` | Link observations, project rules, open decisions and documented expert conclusions by ID | `order`, `self_hold` and `assist` all inform `erect` |
| `02.responses` → case fields → `06.outputs.priors` | Reuse case IDs for entities, stages, calibration groups and signals. Groups can contain multiple parameters | `insert` uses `fit` and `bow`, among others. `fit` includes `width`, `mass`, `face_k` and `lower_k` |
| `06.priors` → `08.outputs.estimates` | Use `prior_id` to inherit units. Record fit and holdout group IDs, estimates, interval basis, error, error unit and predefined limit | `crease_k` has a nominal value only. The posterior array stays empty |
| `11.outputs.drives` → `02.responses` | Link each reference to tested responses, triggers, interventions and results. Record causes and numerical validity | `bridge` links to `carry` and `loss`, with vertical pickup as control |
| `13.outputs.campaigns` and `evaluations` | Record training launches separately from independent policy and baseline results, including invalid trials. Select the assessed configuration with `candidate` | `gpu-grouped` is a GPU training path. `opening` is a CPU subtask with a separate scope |
| `dimensions`, `priorities` and `reviews` | Record the six conclusions, responsible steps and closure tests, and documented reviewer decisions separately | Missing calibration and failed training have distinct owners and closure tests |

Numbers denote keys under `steps`. Omitted intermediate levels are `outputs`. Stone uses scene configuration keys as IDs for 18 model assumptions and a dwell-time rule. Store nominal values and units in `value` and `unit`. Leave both `lower` and `upper` null without support for an interval. One additional event is inferred from contact history. Read the [scope of the evidence](../evidence/stone/workflow/README.md) before carrying results between builds.

Only Gallery check 01.3 requires expert sign-off. The other 55 checks use engineering evidence. For an 08 or 14 waiver, the receiving team can record its acceptance in a protocol listed under that step. The individual checks still require alternative evidence.

**Expert review record.** Include scene and version, step and disputed claim, source time or protocol, hypothesis, alternative explanation, evidence for and against, scope, verdict, next owner and reopening conditions. In `reviews` record team, reviewer, date, `accept / revise / reject` and the ID of the archived `expert_review`. Ego identifies operating experts and their roles. A method reference or approval of a template cannot sign a scene review.

**Per-scene report.** Start with intended use, scope, six dimensions, priorities and closure tests. Follow with the 14 handoffs, per-configuration grades and unknowns, response and parameter mappings, individual assessments and evidence index. Identify uses supported for research, pending evidence or rejected. See the [Stone example](../cases/C10/ACCEPTANCE.en.md).

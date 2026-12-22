# Real2Sim Solver

**Evaluating Physical Fidelity in Real-to-Sim Tasks**

Can the simulation predict what happens when the interaction changes?

[Framework](https://samdianj.github.io/real2sim-solver/#workflow) · [Evaluation](https://samdianj.github.io/real2sim-solver/#schema) · [Gallery](https://samdianj.github.io/real2sim-solver/#gallery) · [Submit evidence](https://samdianj.github.io/real2sim-solver/evaluate.html) · [中文](README.zh.md)

A matching image establishes appearance in one view. A trajectory adds motion and timing. To test a physical mechanism, hold the setup fixed, intervene on one input and predict an observable change in force, deformation, recovery or task outcome. Record failed and invalid trials alongside successes.

## Framework

| Stage | Questions to resolve | Checks |
| --- | --- | ---: |
| 01–03 · Task Understanding | Which practices matter? What transfers the load? What can the proposed model predict within budget? | 12 |
| 04–11 · Physics & Simulation | Which solver, parameters, priors and experiments support the observed response? Do the asset, task and controls preserve it? | 32 |
| 12–14 · Training Readiness | Can training run reliably, scale and learn the task? Do performance changes preserve the physics and policy behavior? | 12 |

The [rubric](schema/rubric.json) specifies four checks per step. Read the [workflow guide](docs/WORKFLOW.en.md) for inputs, owners, handoffs and release conditions. Use the [submission guide](CONTRIBUTING.md) to add a case.

- Only **01.3 Independent expert sign-off** requires a dated expert review. The other 55 checks use engineering evidence, including protocols, design records, assets, code and measured results.
- Submit versioned measurement records. One log can supply multiple metrics. The evaluator calculates each finding from its source type, scope and test criteria.
- **Pass** earns one point. **Measured failure** earns zero. Both contribute to evidence coverage. **None** covers missing, unreadable, unsupported or inconclusive evidence, including a measurement without required limits. It earns zero and contributes no coverage.
- A step shows passes out of four. A stage shows passes over its fixed denominator. Evidence coverage is the number of passes and measured failures divided by 56. RL checks always count. There is no overall score or ranking.
- Task feasibility, physics and dynamics, anti-cheating, calibration, success and failure mechanisms, and RL readiness have separate conclusions. The project defines L1–L3 engineering targets independently of real-world confirmation and whole-task policy success.

## Two scoring rounds

**Self-assessment** is calculated when evidence is submitted. **AI review** is a separate weekly reading of the original evidence by Codex. Maintainers publish the proposed reviews through a pull request. Compare both columns for every stage, step and check, including evidence coverage. Neither column takes precedence. A missing or outdated review is pending. An AI review cannot supply an operator signature, physical validation or an RL level.

Each round uses the same 56 requirements. For example, a successful contact cut can show that contact is necessary without telling us whether a cup is lifted by friction or supported by its rim. The review checks whether the proposed signals can distinguish these mechanisms. See the [review procedure](CONTRIBUTING.md#weekly-ai-review) and [review schema](schema/review.schema.json).

## Gallery videos

Start with [Stone's 24-second comparison](evidence/video/packing.mp4). Real footage is on the left and simulation on the right. Jump to tray opening at 0 s, the first carton at 6 s or the last carton at 14 s. **Key mechanism** shows [two simulated corner models](evidence/stone/corner.mp4). Expand **Scores and evidence** to inspect the 14 steps.

Both entry paths require a `comparison_video`. A separate `mechanism_video` is optional. See the [video submission guide](CONTRIBUTING.md#gallery-videos). These videos provide visual context. The 56 checks still use the submitted engineering evidence and the independent process review.

## Two entry paths

1. For a **public assessment**, import a [case bundle](schema/evidence-template.json) and append JSON logs in the [browser](https://samdianj.github.io/real2sim-solver/evaluate.html). See the [synthetic example](schema/evidence-example.json). Export the bundle and propose it via pull request. Maintainers verify the cited material before publication.
2. For a **reproducible assessment**, bind the same evaluation ID to a versioned engineering archive. Publish the applicable inputs, hashes, trajectories, tests and limits on what others can reproduce. The URL stays stable at `case-<ID>.html`.

| Contract | Purpose |
| --- | --- |
| [Evaluation Schema](schema/evaluation.schema.json) | All Gallery assessments. Public submissions carry measurements and protocol references. Engineering submissions pin an archive. The build computes all scores. |
| [Case Schema](schema/case.en.schema.json) | Bilingual engineering facts across six chapters. See the [catalog](schema/catalog.json). |
| [Workflow Schema](schema/workflow.schema.json) | Versioned handoffs, reviews, configurations, measurements and conclusions. |

## First case · Stone

[Inspect the 56 checks](https://samdianj.github.io/real2sim-solver/case-C10.html) · [Case manifest](evaluations/C10.json) · [Technical report](cases/C10/REPORT.en.md) · [Acceptance](cases/C10/ACCEPTANCE.en.md) · [Run instructions](runners/stone/README.md)

In its v2.1 submission, Stone passes 9/12 checks for task understanding, 20/32 for physics and simulation, and 9/12 for training readiness. The archive supports 41/56 decisions (73.2%). Of these, 38 pass and three fail. The remaining 15 stay **None**. The task definition, observed practices and acceptance boundaries are documented. Independent process sign-off is still open.

The three failures concern six invalid GPU interventions out of 80, a held-out optical span ratio of 1.025 outside 1.119–1.276 and five unexpected training stops. The dual-wrist packing study tests tray opening, six transfers and withdrawal. CPU references passed 15/15 checks and 12/12 local interventions. The archived videos use a separate configuration. Zero auditable mechanical bench samples leave physical validation inconclusive. The grouped GPU candidate stopped on 5 of 16 launches and missed L1. The 59/64 policy result covers opening after a scripted approach. Autonomous six-carton packing remains untested. The [archive notes](evidence/stone/workflow/README.md) identify which runs can be recounted and which implementations and weights are unavailable.

## Build and verify

Python 3.11+ suffices for the static site and offline checks. Use the repository root.

```sh
python -m pip install -r requirements.txt
python tools/evaluation.py evaluations/C10.json
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
python -m http.server 8000
```

Open `http://localhost:8000/`. The generated [Gallery index](gallery.json), reports and form work under a GitHub Pages project prefix. To run the optional desktop and mobile checks with an installed Chrome, install Playwright with `python -m pip install playwright` and run `python tests/browser_checks.py`.

The six-chapter case structure comes from [real2sim](https://github.com/SamdianJ/real2sim). The Stone gripper assets retain their [provenance](runners/stone/stone/assets/robotiq_2f85/provenance.json) and [license](runners/stone/stone/assets/robotiq_2f85/LICENSE).

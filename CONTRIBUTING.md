# real2sim-solver case standard

[中文](CONTRIBUTING.zh.md) · [Repository guide](README.md) · [Complete C10 example](cases/C10/REPORT.en.md) · [Shared schema](schema/case.en.schema.json)

## Public assessment

Start with the [online form](https://samdianj.github.io/real2sim-solver/evaluate.html). One language is enough. The form keeps one local draft and can reopen an exported public record. Export the draft before replacing it or clearing browser data. No account is needed until GitHub submission.

1. Choose a stable case ID using uppercase letters, digits and hyphens. Start with a letter and end with a digit. Use one assessed release or revision. Record scope, project URL, task type, mechanisms, solvers, assessor and date. Choose `self` for a project author or `third_party` for an outside assessment. A maintainer checks the submission separately.
2. Add HTTPS sources with unique IDs. Classify the evidence inside a paper, video or repository. A methods section is `method`, an instrument trace is `measurement` and a training table is `rl_result`. Give a precise locator such as a timestamp, table or commit and file range. Use `Unknown` for an undisclosed solver.
3. Review all 14 steps against the [rubric](schema/rubric.json). Each of the 56 IDs has one answer. Use `pass` or `fail` only with a reason and traceable evidence of the appropriate type. Use `missing` for insufficient material and `pending` for unreviewed checks. Describe the gap and a concrete next test for each failure or missing result. Unpublished capability stays unknown. The [schema](schema/evaluation.schema.json) excludes scores and acceptance overrides.
4. Export `<ID>.json` and add it to `evaluations/` on a branch. Open a pull request with the project version and scope. A maintainer can regenerate the site for a browser-only contribution. Before merging, review the evidence and commit the regenerated Gallery index, home and case pages. The build discovers assessments automatically.

For a local review, install the dependencies below. Replace the example ID with yours.

```sh
python -m pip install -r requirements.txt
python tools/evaluation.py evaluations/T01.json
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
```

## Reproducible assessment

Keep `evaluations/<ID>.json` and `case-<ID>.html` stable on upgrade. Set `mode` to `reproducible` and replace `sources` with `workflow_sha256`, the lowercase SHA-256 of the final `cases/<ID>/workflow.json` bytes. Use the case version and an assessment date at least as recent as the workflow. Remap every evidence ID to the workflow register. The workflow pins both editions and their evidence. Report limits on reproducibility explicitly.

Checks 13.1–13.3 must agree with the selected training campaign. A result on a component cannot close 13.4. Only approved workflow waivers at 08 and 14 allow alternate evidence. For 08 document the study design, bounds over the prior, parameter-specific sensitivity and independent checks. For 14 document profiling, the unchanged configuration, budget verification and matched physics and policy regression. Each check still needs its own finding and supporting references. Keep every denominator fixed.

### Engineering archive deliverables

**Each engineering archive requires a technical report, JSON Schema and validated record in both English and Chinese.** Each edition must be independently readable. A translated title, a video alone or a list of engine names cannot satisfy this requirement.

| Per-case files | Purpose | Maintenance |
| --- | --- | --- |
| `cases/<ID>/case.en.json` and `case.zh.json` | Full structured records | Edit and review both editions |
| `cases/<ID>/case.en.schema.json` and `case.zh.schema.json` | Case-specific JSON Schema 2020-12 | Generate and commit |
| `cases/<ID>/REPORT.en.md` and `REPORT.zh.md` | Bilingual technical reports | Generate from the records and evidence, then commit |
| `signals.en.csv`, `signals.zh.csv` and `observations.csv` | Signal definitions and blank observation sheet | Generated alongside the reports. Blank sheets carry no measurement evidence |

[English](schema/case.en.schema.json) and [Chinese](schema/case.zh.schema.json) shared schemas use identical machine keys. Per-case schemas also constrain identity, version, entity types, ordered stages, windows, units, rates, engines, protocols and evidence references. Use UTF-8 and repository-root-relative paths in records. The [catalog](schema/catalog.json) links the files and their SHA-256 hashes.

## Six technical sections

| Section | Required content |
| --- | --- |
| 1 · Task | User intent, initial state, degrees of freedom, boundaries and actuation. Distinguish commands from measured responses. |
| 2 · Entities and state | Use three columns. Name each entity and its state. Choose rigid, articulated rigid, 1D deformable, 2D shell, 3D tet or fluid. Combine standardization, drawings or geometry sources, material hypotheses and unknowns in the third column. |
| 3 · Physics and response | Actions, loads, dominant behavior, constitutive and contact assumptions, proposed model and omissions. For configuration, adapters and possible kernel changes, specify regression checks. |
| 4 · Interactions | For each stage record the time window, action, affected bodies, force or torque direction, expected response and independent readout. Source windows may overlap or have gaps. Use `null` and describe the trigger for event-based stages. |
| 5 · Calibration | Parameters and units, prior sources, response to explain, video constraints and ambiguity, additional excitation, and rejection criteria. Give the instrument, proposed minimum sample rate, sign and calculation for each signal. |
| 6 · Acceptance | Task feasibility, physics, shortcut detection, calibration basis, success and failure mechanisms, and RL effectiveness. Separate verification, validation, uncertainty quantification and dynamics. |

Give concrete failure paths and counterfactual tests, identify what an expert could review and define fallback video metrics. Rendered footage only supports matched simulation comparisons. State RL observations, actions, reward constraints, baselines, holdouts and actual evaluation status. Use `not_tested` when there has been no policy evaluation.

## Engines and evidence

Give each independently assessed engine or solver path an `engines` entry with version, full revision when available, components, actuation scope, outcome, local changes and evidence IDs. Use `null` for `revision` if only a release version is known. Distinguish forks, upstream solvers, external fluid components and independent engines. Missing coverage means evidence is absent. It cannot establish incompatibility.

| `status` | Supported claim |
| --- | --- |
| `source_task` | The source demonstration under its own criteria |
| `tested_task` | An archived execution of the stated task, with simplifications, failures and controls disclosed |
| `tested_subtask` | A specific phase, coupon or test rig only |
| `diagnostic` | An experimental modification or diagnostic, with no claim of native support |
| `planned` | A proposal with no simulation results yet |

Link tested claims to evidence. Record the input identities, clocks, drives, units, versions, criteria, positive and negative cases, hashes and reproduction entry points. Disclose missing trajectories, access restrictions, absent sensors or logs. `protocols[].sha256` identifies the original protocol bytes. The linked extract can carry that value as `source_sha256`. When using video, include source, duration, frame rate, keyframes and a clock map. Otherwise set `video` to `null`.

Separate physical samples, archived simulation, synthetic fixtures and planning forms. Physical validation requires actual measurements and a positive sample count. RL claims require policy results. Separate methodological references from expert sign-off. Local pass counts, negative controls and similarity to rendered frames cannot establish hardware success rates.

## Add a case

Use Python 3.11 or later at repository root.

```sh
python -m pip install -r requirements.txt
python tools/new_case.py C11 --scenario example-process --source-id EX-11
```

1. Choose an unused stable ID. The scaffold never overwrites an existing directory. Fill in both records and replace placeholders, default classifications, zero sample rates and example evidence links. See C10 in [English](cases/C10/case.en.json) and [Chinese](cases/C10/case.zh.json).
2. Match entity, stage, calibration and signal order as well as versions, units, numerical values, signs and conclusions. Update the case version and evidence when numbers change. For executed trials, include run and score instructions, conditions and readings. Provide publishable inputs or scoped extracts and explain their limits.
3. Regenerate and check the files below. Commit all bilingual artifacts, required evidence, catalog and site updates. Manually review numerical claims, negation, conditions and failures in both languages. Structural checks cannot establish translation accuracy.

```sh
python tools/build.py
python tools/workflow.py init C11
# Edit cases/C11/workflow.json before rendering
python tools/workflow.py render C11
# Review the evidence, then bind evaluations/C11.json to the resulting workflow
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
```

Initialize once. On subsequent changes, review the impact of updated case records and evidence, reopen affected conclusions or approvals and render the same case again. The [workflow guide](docs/WORKFLOW.en.md) describes handoffs and reports. See [Stone](cases/C10/workflow.json) for a populated record. The catalog updates at build time. The Gallery uses the separately reviewed evaluation record.

## Before merging

- Retain failures and unknowns. Declare the configuration, intended use, sources and versions. Register changed thresholds in a new protocol and preserve the original failures.
- Check translations, units, links, media attribution and publication rights. Remove private paths, credentials, restricted materials and temporary outputs.
- Edit shared rules in `tools/schema_model.py` or `tools/workflow_model.py` and add negative tests. Generate the workflow schema with `python tools/workflow.py schema`. Consistency checks still require an independent review of the physics.

# real2sim-solver case standard

[中文](CONTRIBUTING.zh.md) · [Repository guide](README.md) · [Complete C10 example](cases/C10/REPORT.en.md) · [Shared schema](schema/case.en.schema.json)

## Submit public evidence

1. Download the [blank bundle](schema/evidence-template.json) or [synthetic example](schema/evidence-example.json). Fill the case metadata once. Use a stable ID starting with an uppercase letter and ending in a digit. Only uppercase letters, digits and hyphens are allowed. Specify one release, scope, assessor, assessment date and project URL. Choose `self` for an author and `third_party` for an external assessor.
2. [Import the bundle](https://samdianj.github.io/real2sim-solver/evaluate.html). Append as many JSON files as needed, each containing one record or a list. You can also prepare the entire `evidence` array offline. Keep it empty if there is no material. The browser keeps one local draft. Export it before replacing it.
3. Check the computed results and recognition warnings. Export `<ID>.json` to `evaluations/` and open a PR. Maintainers verify the cited sources, scope and protocol limits before publishing the generated pages. Scoring reads the submitted JSON offline. Only a requested preview or a published player loads external video links.

### Weekly AI review

Submitting evidence produces round one. The attribution field describes who submitted it. Even a third-party submission starts without a second round. Stone retains its original external attribution. Do not submit reviews or percentages inside an evaluation.

Codex prepares one weekly pull request covering **every** Gallery case, including unchanged ones. The commands below use the first review date as an example. The schedule runs in the maintainer’s local Codex app. A clone can run the same tools manually. Use a fresh output directory for drafts.

```sh
python tools/review.py --prepare work/review --date 2026-12-22
# Complete the drafts and copy the dated files into reviews/<ID>/
python tools/review.py --check --date 2026-12-22
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
python tests/browser_checks.py
```

1. Work from current main. Check [the rubric](schema/rubric.json), the actual protocol and source records, the previous review and the 56 findings from `python tools/evaluation.py evaluations/<ID>.json`. Recount claims where possible. Identify untested mechanisms and alternatives. For step 02, state which signal and controlled change could distinguish competing explanations. Separate test design, simulation results and real measurements.
2. Complete one [review](schema/review.schema.json) per case. Write a note for each of the 14 steps and examine each check. Use `"confirm"` for agreement, including missing evidence. A different finding needs the registered source ID, a precise locator and a reason. Without a measurement, the finding becomes **None**. To credit an overlooked measurement or record a measured failure, include `measurement` in the rubric format. The scorer uses the same evidence kinds and rules as round one. A missing test is never a measured failure. See [C16](reviews/C16/2026-12-22.json).
3. Add dated records under `reviews/<ID>/YYYY-MM-DD.json`. Keep previous weeks and original evidence intact. Refresh the entire batch if evidence changes mid-review. Check the generated pages, then use `gh pr create`. Maintainers verify the cited passages, units, thresholds and independence of each comparison before merging. AI cannot sign 01.3 or replace the pinned training campaign. Acceptance decisions remain separate.

In [gallery.json](gallery.json), `scores` retains submission results for compatibility. `ai_review.scores` is the parallel AI assessment. Neither is a primary grade. The latest review must match the case version, rubric and SHA-256 of the normalized submission, rubric and first-round findings. Otherwise `ai_review` is null. Follow `review_history` to inspect earlier reviews. A binding identifies the records under review, not the identity of a reviewer or the contents of mutable external links.

### Gallery videos

The v2.2 submission schema keeps rubric v2.1.0. Both public and reproducible submissions need a comparison video, including older drafts. [Stone's manifest](evaluations/C10.json) shows all video fields.

| JSON field | Use |
| --- | --- |
| `comparison_video` **required** | One video showing real and simulated views of the same action. Label each view, show the interaction clearly and disclose cuts, time shifts or speed changes. |
| `mechanism_video` optional | A separate explanation of the key physical mechanism. Show what changes under a controlled intervention. Label simulation-only comparisons and any confounding changes. |
| `comparison_caption`, `mechanism_caption` optional | Short cues describing what to watch. A mechanism caption requires its video. |
| `comparison_chapters` optional | A list of objects such as `{"start_s": 6, "label": "Place the first carton"}`. Use increasing, nonnegative whole seconds on the edited video clock. |

Use a direct public HTTPS URL ending in `.mp4` or `.webm` (a query string is allowed), or a repository path such as `evidence/video/packing.mp4`. For local files, include the video in the same PR. Use simple filenames without spaces. The editor saves the references in JSON. Preview requests the selected URL, so a new local file can be previewed from a local build before deployment. Replace any placeholder URL in the synthetic example.

The build checks the paths and basic container signatures of repository videos. Maintainers verify publication permission, playback, chapter times, labels and correspondence to the case before merging. Check that external links work without an account and remain available. The videos do not award points or establish physical validation.

For a homepage preview, optionally include a WebP frame from the comparison video at `assets/gallery/<ID>.webp`. The build uses it for the case selector and video poster. Cases without a preview remain selectable by ID and task.

### Evidence records

Give each record a `kind`, matching `version`, precise `configuration`, HTTPS source `url`, source `locator` and HTTPS `protocol` link to the acceptance criteria. `measurements` maps metric names to recorded quantities. The [rubric](schema/rubric.json) lists accepted source kinds and measurement rules by metric. The [submission schema](schema/evaluation.schema.json) specifies their fields.

Only **01.3 Independent expert sign-off** accepts `expert_review`. Cite the signed record. A signed opinion cannot fill in for engineering evidence elsewhere. For the other 55 metrics use one of the source kinds listed for that metric. For instance, the [example](schema/evidence-example.json) covers 01.1 with four protocol checks for the initial state, intent, end state and allowed alternatives. It leaves 01.3 empty. Keep the protocol population and test details traceable to the cited document.

| Rule | What to provide |
| --- | --- |
| Audit | Give the protocol population `planned`, count actually examined `tested` and observed `violations`. A violation is decisive. A partial clean audit stays None. For an `expert_review`, cite the signed report and include `reviewer` and `reviewed_on` (YYYY-MM-DD). |
| Range | Give `samples`, `value`, `unit` and inclusive protocol limits `min` and `max` in that unit. Never infer acceptance bounds from the candidate result. |
| Speed | Report matched `pairs`, `baseline_per_s` and `candidate_per_s` under the same workload. |
| Updates, stability, scale | Report completed counts for one configuration. Public checks use L1 limits. A recorded stop is decisive. Stability otherwise needs recovery and invalid-data counts and memory growth. |
| Policy | Use matched held-out `full_task` starts. Report the episode denominator, successes and invalid episodes for both arms and the protocol minimum success rate. Keep invalid episodes in the denominator. For release regression include a `physics_url` linking the matching physics run. |

Only verified passes earn points. Measured failures remain in coverage. Missing or unrecognized evidence, unsupported formats, missing limits and inconclusive observations yield **None**. The importer isolates bad records and metrics, reports warnings and continues scoring valid siblings. Repeats cannot add points. A measured failure takes precedence over a pass for the same metric. Keep configurations distinct in the source material.

Case identity, version, valid JSON and archive hashes remain mandatory. For a v2.0 draft, update `rubric_version` to `2.1.0` and check each record against the current source kinds. For a v1 submission, copy metadata into the new template, omit `answers` and convert sources to measurement records. Old judgments and custom scores are rejected.

For a local review, install the dependencies below. Replace the example ID with yours.

```sh
python -m pip install -r requirements.txt
python tools/evaluation.py evaluations/T01.json
python tools/build_site.py
python tools/check.py
python -m unittest discover -s tests
```

## Reproducible assessment

Keep the ID and page URL. Set `mode` to `reproducible`, omit `evidence` and set `workflow_sha256` to the lowercase SHA-256 of `cases/<ID>/workflow.json`. The case version must match and the assessment date must cover the workflow date. Each registered result JSON supplies `version`, `configuration`, `protocol_id` and `measurements`. The register provides kind, locator and hash. Link a matching simulation record via `physics_id` for release regression.

The evaluator also cross-checks the pinned case and workflow directly. It joins operating criteria, response IDs, stages, entities, instruments, calibration groups and priors. A missing link leaves the affected check open. An accepted review linked to each critical rule can support 01.3. An open operating decision blocks that sign-off. For 08 and 14, receiving teams may document waiver acceptance in a registered protocol attached to the step. Acceptance alone earns no points.

The build verifies the archive and reads the selected campaign for 13.1–13.3. Public summaries cannot override it. Policy counts must match a full-task trial with baseline. Physical identification requires actual samples and estimates where applicable. Approved waivers at 08 and 14 still need measured alternatives. Existing Stone evidence is read directly through its archive adapter.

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

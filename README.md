<div align="center">

# GitHub Issue Triage for Streamlit

**Routes Streamlit GitHub issues to component groups and measures TF-IDF against a Groq LLM on human-applied labels.**

**Python · FastAPI · scikit-learn · Groq LLM · n8n · PostgreSQL · Docker**

[Quick start](#quick-start) · [Architecture](#architecture) · [Results](#results) · [Shadow mode](#shadow-mode) · [Limitations](#limitations) · [Not measured](#measured-vs-not-measured) · [Reproduce](#reproduce)

</div>

## What it does

Open-source projects such as Streamlit receive many GitHub issues, and someone has to decide which part of the product each one is about.
This project reads each issue, predicts that part (one of seven component groups), and flags issues filed through the wrong form. It compares a cheap classical model (TF-IDF) with an LLM on issues the models never saw.
It also runs a read-only "shadow" workflow that records predictions on new issues without writing anything back to GitHub.

This project routes Streamlit issues to component groups and flags issues submitted through the wrong form. It benchmarks TF-IDF against a Groq LLM using labels applied by people and uses a read-only shadow workflow to record predictions for later review.

## Quick start

Offline refresh of the results tables and the README tests, using the committed reports:

```sh
uv run python src/make_readme_tables.py
uv run pytest tests/test_readme.py -q -p no:cacheprovider
```

Shadow stack (predictor API, n8n and PostgreSQL). Create `.env` from `.env.example` first and fill in the variables listed in the [local setup guide](scripts/run_local_shadow.md); n8n opens at `http://localhost:5678`:

```sh
docker compose config --quiet
docker compose up -d
```

Full evaluation commands are in [Reproduce](#reproduce).

## Problem and why Streamlit

Component predictions can help maintainers route incoming issues. A wrong-form flag can surface bug reports filed as feature requests and vice versa. Streamlit's public issues include form text, feature labels, and label events, so we can inspect how the ground truth was created.

## Architecture

```mermaid
flowchart LR
    GH[GitHub REST API] --> Fetch[Fetch issues and label events]
    Fetch --> Dataset[Build a chronological dataset]
    Dataset --> TFIDF[TF-IDF + logistic regression]
    Dataset --> LLM[Groq LLM]
    TFIDF --> Eval[Evaluate on held-out issues]
    LLM --> Eval
```

```mermaid
flowchart LR
    Schedule[n8n schedule] --> GET[GitHub GET requests]
    GET --> Predictor[Predictor API]
    Predictor --> Store[(Postgres or SQLite)]
```

GitHub access is read-only. The predictor stores its output in the shadow database.

## Data

The snapshot contains closed issues from `streamlit/streamlit`. The dataset sends older issues to dev and newer issues to test, based on creation time. This split happens before filtering issues for each task.

<!-- AUTO:data -->
| Dataset | Value |
| --- | --- |
| Closed issues fetched | 3000 |
| Pull requests skipped | 9374 |
| Earliest issue created | 2022-03-10T14:53:58Z |
| Latest issue created | 2026-11-14T16:06:51Z |
| Test cutoff (UTC) | 2025-07-08T11:45:39+00:00 |
| Dev issues | 2400 |
| Dev issues with a component label | 1333 |
| Test issues | 600 |
| Test issues with a component label | 287 |

[Label provenance report](reports/label_provenance.md)
<!-- /AUTO:data -->

## Finding 1 — Issue forms leak type labels

The project first tried to predict issue type (bug vs. feature). Streamlit's bug and feature request forms apply a type label automatically and insert different headings, so the "label" mostly records which form the reporter picked. Copying the form label already scores 0.859 macro-F1; a full-text TF-IDF model reaches 0.870 by learning the form headings, and neither catches a single wrong-form issue. Removing the headings (title and summary only) lowers the score but catches 3 of 8 wrong-form issues. We therefore switched the main task to component routing and kept wrong-form detection as a side task. [Historical benchmark](reports/results_baseline.json)

<!-- AUTO:type_finding -->
Historical test issues: 187.

| Historical model | Dev CV macro-F1 | Test macro-F1 | Test accuracy | Misfiled caught |
| --- | --- | --- | --- | --- |
| Always predict bug | n/a | 0.435 | 0.770 | 0/8 |
| Use the form label | n/a | 0.859 | 0.914 | 0/8 |
| TF-IDF + LR, full text | 0.945 | 0.870 | 0.914 | 0/8 |
| TF-IDF + LR, title and summary | 0.857 | 0.806 | 0.872 | 3/8 |
<!-- /AUTO:type_finding -->

## Finding 2 — Streamlit's AI triage applies labels

Streamlit's `ai-review` workflow proposes labels and applies them via `github-actions[bot]`. To build human ground truth, we trace the last recorded application of each surviving label and exclude bot-applied labels. The label provenance report in the Data section documents those sources.

## Component taxonomy

We mapped `feature:*` labels by name before fitting models. Issues mapped to multiple groups are tracked as `multi` and excluded from single-label scoring.

<!-- AUTO:taxonomy -->
| Component group | Includes |
| --- | --- |
| `data_display` | Tabular/data display: dataframes, data editor, column config, tables, metrics, JSON. |
| `charts_media` | Charts, maps and media elements: built-in and third-party charts, images, audio, video, PDF. |
| `input_widgets` | Input widgets and forms: buttons, selects, text/number/date inputs, sliders, uploaders, chat input. |
| `layout_navigation` | Layout containers and app navigation: columns, containers, tabs, sidebar, dialogs, multipage apps, page config, query params. |
| `text_status_theming` | Text, markdown, status messages and visual theming: markdown, write, code, alerts, toasts, spinners, chat messages, themes. |
| `runtime_state` | Execution model and state: caching, session state, reruns, fragments, callbacks, file watcher. |
| `platform_integration` | Deployment and integration: Community Cloud, auth/login, secrets, connections, config, CLI, embedding, custom components, app testing, static files. |
<!-- /AUTO:taxonomy -->

## Results

The figures show the dataset split, label provenance, and model evaluation results.

<!-- AUTO:figures -->
![Component split](reports/figures/component_split.png)

![Label provenance](reports/figures/label_provenance.png)

![TF-IDF confusion matrix](reports/figures/confusion_tfidf.png)

![LLM confusion matrix](reports/figures/confusion_llm.png)

![Dev prompt runs](reports/figures/dev_prompt_runs.png)
<!-- /AUTO:figures -->

### Component routing

<!-- AUTO:component_results -->
| Model | Test issues | Dev CV macro-F1 | Test macro-F1 | Test accuracy | Local mean (ms/issue) | API p50 (ms) | API p95 (ms) | Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Majority | 257 | 0.054 | 0.056 | 0.245 | 0.002 | n/a | n/a | n/a |
| TF-IDF + LR | 257 | 0.798 | 0.771 | 0.809 | 0.409 | n/a | n/a | n/a |
| Groq LLM | 257 | n/a | 0.867 | 0.891 | n/a | 1587.423 | 9244.290 | 0 |

| Component group | Baseline dev | Baseline test | TF-IDF F1 | LLM F1 |
| --- | --- | --- | --- | --- |
| `data_display` | 208 | 43 | 0.918 | 0.964 |
| `charts_media` | 145 | 25 | 0.698 | 0.846 |
| `input_widgets` | 284 | 63 | 0.855 | 0.946 |
| `layout_navigation` | 184 | 36 | 0.817 | 0.917 |
| `text_status_theming` | 119 | 35 | 0.795 | 0.845 |
| `runtime_state` | 113 | 16 | 0.538 | 0.710 |
| `platform_integration` | 172 | 39 | 0.775 | 0.842 |
<!-- /AUTO:component_results -->

The LLM ran once on the held-out test set with the prompt, model, and ensemble threshold frozen beforehand ([frozen config](reports/frozen_test_config.json)). Groq's free tier cost $0; at Groq's list price the 257 test issues (395,451 prompt and 21,196 completion tokens, retries included) would cost about $0.036.

| Comparison on 257 test issues | Macro-F1 diff | 95% CI (paired bootstrap) | McNemar p |
| --- | --- | --- | --- |
| LLM − TF-IDF | +0.096 | [+0.033, +0.163] | 0.003 |
| Hybrid − TF-IDF | +0.094 | [+0.050, +0.144] | <0.001 |
| LLM − Hybrid | +0.002 | [-0.041, +0.047] | 1.000 |

**Hybrid routing** uses TF-IDF first and calls the LLM only when the TF-IDF probability is below 0.5, a threshold chosen on dev and frozen. It sent 82 of 257 issues (31.9%) to the LLM and scored 0.865 macro-F1, statistically indistinguishable from calling the LLM on every issue. The shadow workflow uses this policy. An **agree-or-human** policy, which auto-routes only when both models agree, automated 80.2% of issues at 0.947 accuracy and left 19.8% for a person. Sources: [significance check](reports/significance.md), [ensemble results](reports/results_ensemble.json), [full comparison](reports/comparison.md).

On the 242 test issues whose labels were all confirmed as applied by a person, the scores barely change (LLM 0.859, TF-IDF 0.782 macro-F1).

### Wrong-form detection

The baseline uses eligible issues with both a form label and a human type label. The LLM evaluation uses eligible issues from the component test set, so check the sample counts before comparing scores.

<!-- AUTO:misfiled_results -->
| Model | Test issues | Actual positives | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- |
| Never flag | 520 | 17 | 0.000 | 0.000 | 0.000 |
| TF-IDF + LR | 520 | 17 | 0.057 | 0.412 | 0.101 |
| Groq LLM | 237 | 10 | 0.111 | 0.300 | 0.162 |
<!-- /AUTO:misfiled_results -->

## Error analysis

The [error analysis](reports/error_analysis.md) lists all 28 LLM errors, with confusion matrices and reviewer notes. The main patterns:

- **Self-reported LLM confidence is not usable for routing.** Every test prediction had confidence ≥ 0.6, and the median wrong prediction still reported 0.9, so the LLM never asked for review. Routing therefore relies on TF-IDF probability or agreement between the two models.
- **Most shared errors sit between two groups.** In 15 of the 28 LLM errors, TF-IDF was also wrong. Typical cases are crashes or connection problems that straddle `runtime_state` and `platform_integration`, and elements inside containers: `st.pdf` inside `st.expander` is labeled media, while a checkbox margin inside a container is labeled layout.
- **About six errors contradict the prompt's own command list**, for example `st.metric` → text and `st.logo` → layout. This is an instruction-following limit of `gpt-oss-20b` at low reasoning effort. A larger model might fix it but was not tested, because the test configuration was frozen.
- A few ground-truth labels look questionable, for example a `st.segmented_control` bug labeled as platform. Labels were not edited after seeing test results.

## Shadow mode

The scheduled workflow fetches new issues, records component and wrong-form predictions, and checks for human labels later. The [local setup guide](scripts/run_local_shadow.md) covers the SQLite workflow.

So far the Docker Compose stack has recorded 10 predictions on new issues: 7 handled by TF-IDF and 3 sent to the LLM by the hybrid policy, across 16 scheduled runs on 2026-11-18. The stack then stopped for about a day when the host restarted. None of the 10 issues has a human component label yet, so shadow agreement is **not measured**; it needs more days of running.

<!-- AUTO:shadow -->
[Shadow mode report](reports/shadow_mode.md)

10 issue
<!-- /AUTO:shadow -->

## Limitations

- A closed-issue snapshot has survivorship bias and may differ from incoming issues.
- The small wrong-form sample makes scores sensitive to individual cases.
- The component taxonomy is project-defined and may differ from maintainers' routing decisions.
- Groq's free-tier quota limits evaluation throughput.
- Human-applied labels can still be missing or wrong.
- Test class counts informed the choice of prediction task. Shadow mode is the prospective evaluation.
- Labels reflect the fetch date. The dataset does not reconstruct labels at the split cutoff.
- Re-fetching issues reuses cached label events, which can be stale.
- TF-IDF tuning selects `C` on all dev issues, which can inflate out-of-fold scores. Ensemble thresholds were selected on dev issues that helped shape prompt v2.
- Prompt instructions and routing high-confidence cases to TF-IDF first only mitigate prompt injection.
- n8n reads the newest page and can miss issues during prolonged downtime.
- n8n treats PostgreSQL 16 as a compatibility option.

## Measured vs. not measured

| Question | Evidence |
| --- | --- |
| How much do issue forms influence type prediction? | Measured on the historical snapshot. See Finding 1. |
| Who applies the ground-truth labels? | Measured from label events. See Finding 2 and the [provenance report](reports/label_provenance.md). |
| How well does component routing work on held-out issues? | Measured once on 257 test issues (TF-IDF 0.771, LLM 0.867, hybrid 0.865 macro-F1), with bootstrap CIs. |
| Does a cheaper hybrid match the LLM? | Measured on the test set: 31.9% of issues sent to the LLM, no significant loss. |
| Latency and cost | Measured: API p50 1.6 s, p95 9.2 s including rate-limit retries; $0 on the free tier, about $0.036 at list price. |
| Wrong-form detection | Measured, but with only 10–17 positives per test set, so the scores are unstable. |
| How often do shadow predictions agree with human labels on new issues? | Not yet measured: 10 shadow predictions so far, none with a human label yet. |
| Would a larger model or higher reasoning effort fix the prompt-rule errors? | Not measured (test configuration frozen). |
| Does this reduce maintainer workload? | Not measured. |

## Reproduce

From the repo root, use the existing raw snapshot. With a GitHub token that has read access, `uv run python src/fetch_issues.py --n <issue-count>` can fetch a new snapshot. A new snapshot can change the split and scores.

Once the baseline scripts are available, build the dataset and generate reports in this order.

```sh
uv run python src/build_dataset.py
uv run python src/label_provenance.py
uv run python src/baseline_component.py
uv run python src/baseline_misfiled.py
uv run python src/make_readme_tables.py
```

Tune the prompt on dev only. The test run locks its prompt and model in `reports/llm_test_lock.json` and resumes after quota errors without changing them. The commands below reproduce the reported run.

```sh
uv run python src/eval_llm.py --split dev --limit <sample-size> --prompt prompts/component_v2.md --model openai/gpt-oss-20b
uv run python src/eval_llm.py --split test --prompt prompts/component_v2.md --model openai/gpt-oss-20b
uv run python src/ensemble.py --llm-dev reports/llm_dev_runs/component_v2__dev_combined.csv
uv run python src/compare.py
uv run python src/significance.py
uv run python src/error_analysis.py
uv run python src/make_figures.py
uv run python src/make_readme_tables.py
```

After collecting shadow predictions, generate the shadow report from the database used by the predictor. For local SQLite, run `uv run python src/shadow_report.py`. For Docker Compose, run the following command from the host.

```sh
docker compose exec -T predictor python src/shadow_report.py --stdout > reports/shadow_mode.md
```

Then refresh the README.

For an offline refresh of the available results and the README tests, run these commands.

```sh
uv run python src/make_readme_tables.py
uv run pytest tests/test_readme.py -q -p no:cacheprovider
```

## Repo layout

| Path | Contents |
| --- | --- |
| `src/` | Fetch, dataset, models, evaluation, and README generation |
| `data/` | Raw snapshot and processed dataset |
| `prompts/` | Versioned LLM prompts |
| `reports/` | Measurement artifacts and analysis |
| `n8n/` | Scheduled shadow workflow |
| `scripts/` | Local setup and [demo script](scripts/demo.md) |
| `tests/` | Offline tests |

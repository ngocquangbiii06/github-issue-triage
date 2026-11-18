# GitHub Issue Triage for Streamlit

This project routes Streamlit issues to component groups and flags issues submitted through the wrong form. It benchmarks TF-IDF against a Groq LLM using labels applied by people and uses a read-only shadow workflow to record predictions for later review.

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

Streamlit's bug and feature request forms apply different type labels and insert different headings. The full-text model scored higher on historical type prediction, while the title-and-summary model caught more wrong-form issues. [Historical benchmark](reports/results_baseline.json)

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

![Dev prompt runs](reports/figures/dev_prompt_runs.png)
<!-- /AUTO:figures -->

### Component routing

<!-- AUTO:component_results -->
_Chưa đo (kết quả test LLM chưa hoàn tất)._

| Model | Test issues | Dev CV macro-F1 | Test macro-F1 | Test accuracy | Local mean (ms/issue) | API p50 (ms) | API p95 (ms) | Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Majority | 257 | 0.054 | 0.056 | 0.245 | 0.002 | n/a | n/a | n/a |
| TF-IDF + LR | 257 | 0.798 | 0.771 | 0.809 | 0.409 | n/a | n/a | n/a |

| Component group | Baseline dev | Baseline test | TF-IDF F1 | LLM F1 |
| --- | --- | --- | --- | --- |
| `data_display` | 208 | 43 | 0.918 | n/a |
| `charts_media` | 145 | 25 | 0.698 | n/a |
| `input_widgets` | 284 | 63 | 0.855 | n/a |
| `layout_navigation` | 184 | 36 | 0.817 | n/a |
| `text_status_theming` | 119 | 35 | 0.795 | n/a |
| `runtime_state` | 113 | 16 | 0.538 | n/a |
| `platform_integration` | 172 | 39 | 0.775 | n/a |
<!-- /AUTO:component_results -->

### Wrong-form detection

The baseline uses eligible issues with both a form label and a human type label. The LLM evaluation uses eligible issues from the component test set, so check the sample counts before comparing scores.

<!-- AUTO:misfiled_results -->
_Chưa đo (kết quả test LLM chưa hoàn tất)._

| Model | Test issues | Actual positives | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- |
| Never flag | 520 | 17 | 0.000 | 0.000 | 0.000 |
| TF-IDF + LR | 520 | 17 | 0.057 | 0.412 | 0.101 |
<!-- /AUTO:misfiled_results -->

## Error analysis

The generated [error analysis](reports/error_analysis.md) will show confusion matrices, misclassifications, and cases both models missed once evaluation is complete.

## Shadow mode

The scheduled workflow fetches new issues, records component and wrong-form predictions, and checks for human labels later. The [local setup guide](scripts/run_local_shadow.md) covers the SQLite workflow.

<!-- AUTO:shadow -->
_Chưa đo (thiếu reports/shadow_mode.md)._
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
| Who applies the ground-truth labels? | Measured from label events. See Finding 2 and the generated provenance report when available. |
| How well do component routing and wrong-form detection work? | See Results for report-backed scores and sources awaiting measurement. |
| How often do shadow predictions agree with human labels? | See the shadow report when it has predictions with ground truth. |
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

Once the LLM evaluation scripts are available, tune on dev with your sample size, prompt path, and model. Use the chosen prompt and model for the held-out run and keep both fixed when resuming.

```sh
uv run python src/eval_llm.py --split dev --limit <sample-size> --prompt <prompt-path> --model <model>
uv run python src/eval_llm.py --split test --prompt <prompt-path> --model <model>
uv run python src/compare.py
uv run python src/error_analysis.py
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

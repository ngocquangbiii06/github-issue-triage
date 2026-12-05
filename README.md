<div align="center">

# GitHub Issue Triage for Streamlit

**Routes Streamlit GitHub issues to component groups and measures TF-IDF against a Groq LLM on human-applied labels.**

A cheap classical model and an LLM each guess which part of Streamlit a new issue is about; a hybrid router sends only the uncertain ones to the LLM, and everything is scored on issues the models never saw.

**Python · FastAPI · scikit-learn · Groq LLM · n8n · PostgreSQL · Docker**

[See it](#see-it-in-action) · [Design](#system-design) · [Quick start](#quick-start) · [Results](#results) · [Shadow mode](#shadow-mode) · [Limitations](#limitations) · [Not measured](#measured-vs-not-measured) · [Reproduce](#reproduce)

</div>

## From a pile of unlabeled issues to a measured routing policy

Open-source projects such as Streamlit receive many GitHub issues, and someone has to decide which part of the product each one is about. Labelling by hand does not scale, but an LLM on every issue costs latency and quota, and nobody knows whether it is actually better than a simple model.

This project reads each issue, predicts one of seven component groups, and compares TF-IDF + logistic regression with a Groq LLM on human-applied labels from a chronological held-out set. A hybrid router keeps the confident TF-IDF answers and sends only the rest to the LLM; a read-only "shadow" workflow then records predictions on new issues without writing anything back to GitHub. Built as a portfolio project on Streamlit's public issues; the shadow-mode evidence so far is exploratory (10 predictions), and maintainer-workload impact is not measured.

## What it does

On the LLM route, besides the component group, the project flags issues filed through the wrong form when a bug/feature issue-form heading is present (`is_misfiled`, returned as `null` in zero-key TF-IDF mode). The evaluation uses human-applied labels from issues the models never saw.

**Key results** (see [Results](#results)):

- Held-out test (`n = 257`, chronological split, frozen config): **Groq LLM (`openai/gpt-oss-20b`) 0.867 macro-F1** vs. **TF-IDF + LR 0.771 macro-F1** (`+0.096`, `p = 0.003`).
- **Hybrid router (`TF-IDF proba >= 0.5`, else LLM): 0.865 macro-F1** while sending only **31.9%** (82/257) of issues to the LLM (statistically indistinguishable from the full LLM at ~⅓ of LLM calls, `p = 1.000`).
- **Clone-and-run stateless API (`POST /predict`):** auto-builds `models/tfidf_serving.joblib` from committed `data/processed/issues.parquet` and falls back cleanly to TF-IDF when `GROQ_API_KEY` is absent.

## See it in action

<table>
  <tr><th>Swagger UI of the predictor API</th><th>A real <code>POST /predict</code> (zero-key fallback)</th><th>LLM confusion matrix (257 test issues)</th><th>Dev prompt runs</th></tr>
  <tr>
    <td><img src="docs/assets/app/swagger_docs.png" width="260" alt="FastAPI Swagger UI listing POST /predict, GET /health and the shadow endpoints" /></td>
    <td><img src="docs/assets/app/predict_response.png" width="260" alt="Request and JSON response of POST /predict showing route tfidf_fallback and final_component data_display" /></td>
    <td><img src="reports/figures/confusion_llm.png" width="260" alt="Confusion matrix of the Groq LLM over the seven component groups on the held-out test set" /></td>
    <td><img src="reports/figures/dev_prompt_runs.png" width="260" alt="Dev-set macro-F1 across prompt iterations" /></td>
  </tr>
</table>

<p align="center"><sub>Captured 2026-12-05 from a local <code>uvicorn</code> run with no API key (TF-IDF fallback), public Streamlit issue text; the two right-hand figures are existing outputs in <code>reports/figures</code>.
<a href="docs/assets/app/README.md">How these were captured</a>.</sub></p>

## Quick start

### Live Predictor API Demo (No API Key Required)

`src/ensure_tfidf_model.py` deterministically builds `models/tfidf_serving.joblib` from the committed `data/processed/issues.parquet` automatically during `docker build` or on API startup (leaving the frozen benchmark `models/tfidf_component.joblib` untouched for report reproduction) — no manual training step, no host `./models` mount, and no `GROQ_API_KEY` are required to run the demo.

**Option A — Local single-command API (`uv`, zero `.env` required):**

```sh
uv run uvicorn predictor_api:app --app-dir src --host 127.0.0.1 --port 8020
```

**Option B — Full Docker Compose stack (Predictor API, n8n and PostgreSQL):**

Copy `.env.example` to `.env`, set an alphanumeric-only `POSTGRES_PASSWORD` (for default `DATABASE_URL` interpolation) and `N8N_ENCRYPTION_KEY` (leave `GROQ_API_KEY` blank if you do not have a Groq key), and start the stack (see the [local setup guide (Vietnamese)](scripts/run_local_shadow.md) for n8n setup). Generate local secrets with `openssl rand -hex 32` (Bash) or `[guid]::NewGuid().ToString('N')` (PowerShell):

```sh
cp .env.example .env
docker compose config --quiet
docker compose up --build -d
```

The predictor host API listens on `http://127.0.0.1:8020` (`PREDICTOR_PORT`, default `8020`, mapped to container port `8000`), and n8n opens at `http://localhost:5678`.

- **Interactive Swagger UI:** open **`http://127.0.0.1:8020/docs`** (`http://127.0.0.1:8020/` redirects to `/docs`) and pick from the named `POST /predict` request examples (`bug_tfidf`, `ambiguous_hybrid`, `llm_all_or_fallback`).
- **Health check:** `GET http://127.0.0.1:8020/health` reports `tfidf_loaded`, active model/prompt version, TF-IDF threshold, DB backend, and `config_hash`.

**Try the live API — Bash (macOS / Linux / Git Bash)** *(on Windows PowerShell 5.1+, use the `Invoke-RestMethod` block below)*:

```sh
curl -s http://127.0.0.1:8020/health

curl -s -X POST http://127.0.0.1:8020/predict \
  -H "Content-Type: application/json" \
  -d '{"title":"st.dataframe column_config.NumberColumn ignores format string","body":"### Summary\nUsing st.column_config.NumberColumn in st.dataframe renders unformatted floats.","policy":"hybrid"}'
```

**Windows PowerShell 5.1+:**

```powershell
Invoke-RestMethod http://127.0.0.1:8020/health

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8020/predict `
  -ContentType "application/json" `
  -Body '{"title":"st.dataframe column_config.NumberColumn ignores format string","body":"### Summary\nUsing st.column_config.NumberColumn in st.dataframe renders unformatted floats.","policy":"hybrid"}'
```

*(If `PREDICTOR_TOKEN` is configured in `.env`, include `-H "X-Predictor-Token: <token>"` or `-Headers @{"X-Predictor-Token"="<token>"}`.)*

**Annotated sample response (`POST /predict`):**

```jsonc
{
  "final_component": "data_display", // Final routed component group (null if needs_human is true)
  "route": "tfidf",                  // "tfidf", "llm", or "tfidf_fallback"
  "tfidf_component": "data_display", // Local TF-IDF + LR prediction
  "tfidf_proba": 0.993,              // Top TF-IDF class probability (routed to LLM when < 0.5 in hybrid)
  "llm_component": null,             // Raw Groq LLM component prediction (only populated on route == "llm")
  "confidence": 0.993,               // TF-IDF probability on TF-IDF/fallback routes, or LLM confidence
  "is_misfiled": null,               // Wrong-form flag (populated on route == "llm" when a form heading is detected)
  "needs_human": false,              // True when LLM flags an issue for human review
  "quota_or_key_fallback": false,    // True when hybrid/llm_all fell back to TF-IDF (missing key, quota, or LLM error)
  "latency_ms": 2.4                  // End-to-end request latency in milliseconds
}
```

**Key API properties:**

- **100% stateless:** `POST /predict` never writes to or mutates `shadow_store`, so probing it never pollutes shadow-mode metrics.
- **Graceful zero-key fallback:** if `GROQ_API_KEY` is absent, rate-limited, or errors during a `hybrid` or `llm_all` call, the API falls back cleanly to TF-IDF (`route: "tfidf_fallback"`, `quota_or_key_fallback: true`) rather than failing.
- **Strict validation & optional auth:** Pydantic enforces input bounds (`title` 1–500 non-blank chars, `body` ≤ 20,000 chars, `policy` in `hybrid | tfidf_only | llm_all`, `extra="forbid"`) and optional constant-time `X-Predictor-Token` header auth when `PREDICTOR_TOKEN` is set.
- **Naming note (`/predict` vs. shadow mode):** stateless `/predict` uses `policy="tfidf_only"` and `route="tfidf_fallback"`, corresponding to shadow mode's `SHADOW_LLM_POLICY=off` and `route="tfidf_quota_fallback"`.

### Offline README refresh and tests

Refresh the auto-generated tables from committed reports and run the README verification tests:

```sh
uv run python src/make_readme_tables.py
uv run pytest tests/test_readme.py -q -p no:cacheprovider
```

Full evaluation commands are in [Reproduce](#reproduce).

## Problem and why Streamlit

Component predictions can help maintainers route incoming issues. A wrong-form flag can surface bug reports filed as feature requests and vice versa. Streamlit's public issues include form text, feature labels, and label events, so we can inspect how the ground truth was created.

## System design

```mermaid
flowchart LR
    GH[GitHub REST API] --> Fetch[src/fetch_issues.py]
    Fetch --> Dataset[src/build_dataset.py<br/>chronological dev/test split]
    Dataset --> TFIDF[TF-IDF + logistic regression]
    Dataset --> LLM[Groq LLM, frozen prompt]
    TFIDF --> Eval[Evaluate on held-out issues]
    LLM --> Eval
    Eval --> Reports[reports/ + README tables]
```

```mermaid
flowchart LR
    Schedule[n8n schedule] --> GET[GitHub GET requests]
    GET --> Predictor[Predictor API: POST /shadow/run]
    Predictor --> Hybrid{TF-IDF proba >= 0.5?}
    Hybrid -- yes --> TF[TF-IDF answer]
    Hybrid -- no --> Groq[Groq LLM]
    Groq -. no key / quota .-> TF
    TF --> Store[(Postgres or SQLite)]
    Groq --> Store
    Client[POST /predict] --> Hybrid
```

Offline evaluation and the serving path are separate: the first scores both models on a chronological held-out set with frozen configuration, the second routes single issues. `POST /predict` is stateless and never writes to the shadow store, while the n8n workflow only issues read-only GitHub requests and records predictions in the database.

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

The scheduled workflow fetches new issues, records component and wrong-form predictions, and checks for human labels later. The [local setup guide (Vietnamese)](scripts/run_local_shadow.md) covers both local SQLite and Docker Compose setup (predictor API on `127.0.0.1:8020`, n8n on `http://localhost:5678`).

So far the Docker Compose stack has recorded **10 predictions** on new issues — 7 handled by `tfidf` and 3 routed to `llm` by the hybrid policy (`0` `skipped_quota`) — across **31 scheduled runs** (predictions recorded on 2026-11-18 UTC; scheduled runs were hourly/intermittent based on local host uptime through 2026-11-20 UTC; full details in the [shadow mode report (Vietnamese)](reports/shadow_mode.md)). All **10 predicted issues** have been checked for human ground truth via read-only GitHub label/event queries (`scripts/refresh_shadow_gt.py`):

- **Component routing (4 scorable issues):** `final_component` agreement is **75.0%** (3/4, `n=4`); raw LLM `component` agreement is **100.0%** (`n=1`).
- **Wrong-form detection (3 scorable issues):** misfiled agreement is **100.0%** (`n=3`).

These sample sizes (`n=1..4`) are exploratory and **too small for statistical conclusions**; longer shadow collection is needed before drawing conclusions about prospective agreement.

<!-- AUTO:shadow -->
[Shadow mode report](reports/shadow_mode.md)

Predictions recorded for 10 issues.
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
| How often do shadow predictions agree with human labels on new issues? | Exploratory only (tiny sample): 10 predictions across 31 runs, all 10 checked for ground truth — 4 component-scorable (`final_component` agreement 75.0%, `n=4`; raw LLM `component` 100.0%, `n=1`) and 3 misfiled-scorable (100.0%, `n=3`). Too small for statistical conclusions. |
| Would a larger model or higher reasoning effort fix the prompt-rule errors? | Not measured (test configuration frozen). |
| Does this reduce maintainer workload? | Not measured. |

## Reproduce

From the repo root, use the existing raw snapshot. With a GitHub token that has read access, `uv run python src/fetch_issues.py --n <issue-count>` can fetch a new snapshot. A new snapshot can change the split and scores.

Build the dataset and generate reports in this order.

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

After collecting shadow predictions (with the predictor host API on `http://127.0.0.1:8020` and n8n on `http://localhost:5678`), refresh human ground-truth labels via read-only GitHub `GET` requests (`scripts/refresh_shadow_gt.py`), regenerate `reports/shadow_mode.md`, and refresh the README.

For Docker Compose (PostgreSQL):

```sh
docker compose exec -T predictor python scripts/refresh_shadow_gt.py
docker compose exec -T predictor python src/shadow_report.py --stdout > reports/shadow_mode.md
uv run python src/make_readme_tables.py
```

For local SQLite:

```sh
uv run python scripts/refresh_shadow_gt.py
uv run python src/shadow_report.py
uv run python src/make_readme_tables.py
```

For an offline refresh of the available results and the README tests, run these commands.

```sh
uv run python src/make_readme_tables.py
uv run pytest tests/test_readme.py -q -p no:cacheprovider
```

## Repo layout

| Path | Contents |
| --- | --- |
| `src/` | Fetch, dataset, models, evaluation, predictor API, and README generation |
| `data/` | Raw snapshot and processed dataset |
| `prompts/` | Versioned LLM prompts |
| `reports/` | Measurement artifacts and analysis |
| `n8n/` | Scheduled read-only shadow workflow |
| `scripts/` | Local setup, read-only ground-truth refresher, and [demo script (Vietnamese)](scripts/demo.md) |
| `tests/` | Offline tests |

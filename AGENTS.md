# AGENTS.md — GitHub Issue Triage

Follow Global Multi-Agent Playbook & `docs/plans/2026-12-02-innotech-triage-ready.md`.

## Commands (Windows PowerShell 5.1 — never use `&&`)
- Check: `uv run ruff check src tests; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; uv run pytest -q -p no:cacheprovider`
- Refresh README tables: `uv run python src/make_readme_tables.py`
- Dev API: `uv run uvicorn predictor_api:app --app-dir src --host 127.0.0.1 --port 8020`
- Docker shadow stack: `docker compose up --build -d` (host port `127.0.0.1:8020:8000`)

## Directory Ownership
- `src/` — dataset builder, TF-IDF, LLM classifier, `predictor_api.py`, shadow store/report
- `data/processed/` — committed `issues.parquet` + `split_meta.json` (used for model build)
- `prompts/` — frozen LLM classification prompts (`component_v1.md`, `component_v2.md`)
- `reports/` — locked benchmark results, figures, and `shadow_mode.md`
- `n8n/workflows/` — read-only scheduled shadow workflows
- `tests/` — offline unit, API, compose, README sync, and read-only workflow tests

## Domain Guardrails (Non-Negotiable)
- **SECRETS:** NEVER read, print, or commit `.env` or API tokens.
- **FROZEN BENCHMARK:** NEVER modify or re-run `reports/frozen_test_config.json`, `reports/llm_test_lock.json`, `reports/llm_test_predictions.csv`, or `reports/results_llm_test.json`.
- **READ-ONLY GITHUB:** All GitHub API requests and n8n workflows must stay strictly `GET`-only (`tests/test_workflow_readonly.py` must stay green).
- **DOCKER MODEL:** Never mask `/app/models` with an empty host `./models` mount; model builds deterministically from `data/processed/issues.parquet`.
- **PORT ISOLATION:** Always bind predictor host port `8020` (`127.0.0.1:${PREDICTOR_PORT:-8020}:8000`), never `8000`.
- **POWERSHELL ENV OVERRIDE:** In PowerShell 5.1, `$env:VAR = ''` deletes `VAR` so `docker compose` falls back to `.env`; use a synthetic non-empty value (or single space `' '` for optional keys) when overriding `.env` in shell.

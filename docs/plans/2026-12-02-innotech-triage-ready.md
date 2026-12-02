# Wave Plan: GitHub Issue Triage — Innotech Shareable Repo & API Demo

## Goal & Exit Criteria
Make `github-issue-triage` 100% clone-and-run shareable for Innotech reviewers on `feat/innotech-triage-ready`:
1. Eliminate the missing `models/tfidf_component.joblib` bug on fresh `git clone` / `docker compose up` by building the TF-IDF artifact deterministically from committed `data/processed/issues.parquet` and removing the masking `./models` host bind mount in `docker-compose.yml`.
2. Add stateless `POST /predict` endpoint with Swagger `/docs` examples returning full hybrid routing breakdown (`final_component`, `route`, `tfidf_component`, `tfidf_proba`, `llm_component`, `confidence`, `is_misfiled`, `needs_human`, `quota_or_key_fallback`, `latency_ms`) without mutating `shadow_store`, gracefully falling back to TF-IDF if `GROQ_API_KEY` is absent.
3. Add GitHub Actions CI (`ruff` + `pytest` + README table sync) & MIT `LICENSE`, add read-only `scripts/refresh_shadow_gt.py` (`GET`-only) to refresh shadow ground truth if shadow DB rows exist, clean internal AI quota notes from repo root, and verify Docker build + smoke test on `127.0.0.1:8020`.

## Verification / Eval Criteria
- `uv run ruff check src tests; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; uv run pytest -q -p no:cacheprovider` passes 100%.
- `tests/test_shadow_api.py` covers `POST /predict` (`hybrid`, `tfidf_only`, `llm_all` fallback without key, bounded sizes, non-mutation of `shadow_store`) and auto-training `ensure_tfidf_model`.
- `tests/test_workflow_readonly.py` and `tests/test_readme.py` pass.
- Real Docker smoke test starts container on `127.0.0.1:8020` with zero `./models` host dir, `GET /health` returns `"tfidf_loaded": true`, and `POST /predict` returns valid routing JSON.
- SHA-256 of frozen test files (`reports/frozen_test_config.json`, `reports/llm_test_lock.json`, `reports/llm_test_predictions.csv`, `reports/results_llm_test.json`) remain unchanged.

## Wave Schedule Table

| ID | Depends on | Write Scope | Instance + Model + Options | Done |
|---|---|---|---|---|
| T1 | — | `src/ensure_tfidf_model.py`, `src/predictor_api.py`, `tests/test_shadow_api.py` | Worker (`antigravity_antiquabi` / `gemini-4-neon` `thought_level: "xhigh"`) | - [x] |
| T2 | — | `Dockerfile`, `docker-compose.yml`, `.env.example`, `.github/workflows/ci.yml`, `LICENSE`, `pyproject.toml`, `scripts/refresh_shadow_gt.py` | Worker (`claudeAgent` / `claude-sonnet-5-5` `effort: "high"`) | - [x] |
| T3 | T1, T2 | `README.md`, `reports/shadow_mode.md`, `scripts/demo.md`, archive/clean internal `PLAN.md` & `LEARN.md` | Orchestrator / Worker (`antigravity_antigravityprooci` / `gemini-4-neon` `thought_level: "xhigh"`) | - [x] |
| T4 | T3 | Read-only review -> fixes -> `docs/overnight-report.md` | Parallel Reviewers: `codex` / `gpt-6.2-astra` (`reasoningEffort: "xhigh"`) \|\| `claudeAgent` / `claude-opus-5-5` (`effort: "high"`) | - [ ] |

### Task Details
- **T1 (TDD):** Create `src/ensure_tfidf_model.py` to deterministically train & save `models/tfidf_component.joblib` from committed `data/processed/issues.parquet` (dev split) when missing, and call it in `predictor_api.py` lifespan if file missing & parquet present; add stateless `POST /predict` accepting `{title, body, policy?: "hybrid"|"tfidf_only"|"llm_all"}` with OpenAPI examples, returning `{final_component, route, tfidf_component, tfidf_proba, llm_component, confidence, is_misfiled, needs_human, quota_or_key_fallback, latency_ms}` without writing to `shadow_store` (gracefully falling back to TF-IDF if `GROQ_API_KEY` is unset).
- **T2:** Add `ruff` to `[dependency-groups] dev` in `pyproject.toml` if missing; bake `data/processed/`, `prompts/`, `reports/results_ensemble.json` in `Dockerfile` and run `python src/ensure_tfidf_model.py` during `docker build`; **remove `./models:/app/models:ro` from `docker-compose.yml`** so empty `./models` on fresh clones never masks `/app/models`; bind predictor to `127.0.0.1:${PREDICTOR_PORT:-8020}:8000`; add `.github/workflows/ci.yml` + MIT `LICENSE`; add read-only `scripts/refresh_shadow_gt.py` (`GET`-only) to fetch public GitHub labels/events for existing shadow issues.
- **T3:** Run `scripts/refresh_shadow_gt.py` (if local Postgres/SQLite shadow DB has issues, update ground truth & regenerate `reports/shadow_mode.md` + `make_readme_tables.py`); document `POST /predict` curl + `/docs` interactive demo in `README.md`; clean internal quota notes from repo root (`PLAN.md`, `LEARN.md`, `tasks/`); run real Docker build & container smoke test on `127.0.0.1:8020/health` (`tfidf_loaded: true`) and `POST /predict`, then `docker compose down`.
- **T4:** Independent cross-family review (`codex` `gpt-6.2-astra` `xhigh`), max 2 rounds, then write `docs/overnight-report.md`.

## Review Focus
1. Fresh container starts with `tfidf_loaded: true` without any host `./models` directory.
2. `POST /predict` never mutates `shadow_store`, enforces size bounds, and works cleanly without `GROQ_API_KEY`.
3. Frozen test files (`frozen_test_config.json`, `llm_test_lock.json`, `llm_test_predictions.csv`, `results_llm_test.json`) SHA-256 unchanged.
4. `tests/test_readme.py` and `tests/test_workflow_readonly.py` pass.

## Handoff
- Branch / worktree / code HEAD: feat/innotech-triage-ready / root checkout / 5cf9d21
- Xong / đang dở (file:hàm): T1, T2, T3, and T4 Round-1 fixes (`ensure_tfidf_model.py`, `predictor_api.py`, `make_readme_tables.py`, `shadow_store.py`, `refresh_shadow_gt.py`, Compose/ignore hardening, tracked frozen `tfidf_component.joblib`, `README.md`/UX docs, tests) committed; Re-Audit Round 2 next
- Lệnh check gần nhất + kết quả: `make_readme_tables.py` (idempotent, `Predictions recorded for 10 issues.`), `compare._verify_frozen_sources` (3 SHA-256 verified incl. `tfidf_component.joblib` `15c39c10...`), `uv run ruff check src scripts tests` (`All checks passed!`), `uv run pytest -q -p no:cacheprovider` (`208 passed in 25.10s`), Compose (`tfidf_loaded=True`, `unauth=401`, `p1=tfidf`, `p2=tfidf_fallback`, `stats_unchanged=True`) & zero-env Docker smoke (`z1=tfidf`, `z2=tfidf_fallback`, `n_pred=0`) green
- Quyết định đã chốt / hướng đã fail: Separate `models/tfidf_serving.joblib` (Docker/runtime) from tracked frozen `models/tfidf_component.joblib` (`15c39c10...`); snapshot `load_dotenv()` `PREDICTOR_TOKEN` at lifespan start; isolate `/predict` LLM cache (`data/cache/llm/predict`); PowerShell 5.1 `$env:VAR = ''` deletes env var so use synthetic non-empty/`' '` override in Compose smoke
- Số vòng review và debug đã dùng: 1 review round, 0 debug rounds
- Họ model đã viết code: Gemini 4 Neon (T1, T3, T4-Fix-A, T4-Fix-B), Claude Sonnet 5.5 (T2)
- Bước kế tiếp (chỉ 1): Launch parallel Read-Only Re-Audit Round 2 reviewers (`codex` / `gpt-6.2-astra` `xhigh` and `claudeAgent` / `claude-opus-5-5` `high`)

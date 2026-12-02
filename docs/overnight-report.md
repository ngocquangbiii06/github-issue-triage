# Overnight Report — `github-issue-triage` (`feat/innotech-triage-ready`)

- **Branch:** `feat/innotech-triage-ready` (unpushed; `main` untouched at `2899e5c`)
- **Code HEAD:** `5cf9d21` · **Review Rounds Used:** 2 / 2 · **Debug Rounds Used:** 0

## Commit Log (`main..HEAD` before this report commit)
- `11b7449` — `chore: initialize t3 multi-agent kickoff and wave plan`
- `23ce37b` — `feat(api): add deterministic tfidf builder and stateless /predict endpoint` (**T1**)
- `53ec2de` — `chore(infra): bake docker model, isolate port 8020, add ci and gt refresh` (**T2**)
- `1c0b0a6` — `docs(plan): mark T1 and T2 complete and record dual-reviewer T4`
- `990ca68` — `docs: add /predict demo, sync refreshed shadow report, and archive internal notes` (**T3**)
- `bbaaeee` — `docs(plan): mark T3 complete and update handoff before T4 review`
- `5cf9d21` — `fix(triage): resolve T4 round-1 review findings across API, GT refresh, Docker, and docs` (**T4 Fixes**)
- `7356e98` — `docs(plan): record T4 round-1 fixes and handoff before round-2 re-audit`

## Summary of Changes (Waves T1–T4)
- **Deterministic Serving TF-IDF & Frozen Benchmark Isolation (`T1`, `T4`):** Added `src/ensure_tfidf_model.py` (`models/tfidf_serving.joblib`) executed during `docker build` and API `lifespan`, keeping the tracked frozen benchmark model `models/tfidf_component.joblib` (`15c39c10997ee4be726c7f5e0b8170e4ccf2c5800e68878ed31c4c60413f3771`) untouched via `.gitignore` (`models/*`, `!models/tfidf_component.joblib`).
- **Stateless `POST /predict` & Interactive `/docs` UX (`T1`, `T4`):** Implemented `POST /predict` with strict Pydantic bounds (`extra="forbid"`), zero-key/quota TF-IDF fallback (`route="tfidf_fallback"`, `quota_or_key_fallback=true`), disjoint LLM cache (`data/cache/llm/predict`), lifespan-frozen `PREDICTOR_TOKEN` auth (`load_dotenv()` before DB/routes), `GET /` → `/docs` redirect, OpenAPI tags (`predict`, `ops`, `shadow (n8n internal)`), `401`/`503` response examples, field descriptions on all 10 `PredictResponse` keys, and 3 named Swagger dropdown examples (`bug_tfidf`, `ambiguous_hybrid`, `llm_all_or_fallback`).
- **Docker, CI & Read-Only Ground-Truth Sync (`T2`, `T4`):** Removed `./models` host bind mount in `docker-compose.yml`, isolated host port (`127.0.0.1:${PREDICTOR_PORT:-8020}:8000`), added `GITHUB_TOKEN` passthrough, hardened `.dockerignore`/`.gitignore` against nested `.env.*`, added `.github/workflows/ci.yml` + MIT `LICENSE`, and implemented strictly `GET`-only `scripts/refresh_shadow_gt.py` with canonical repository & `https://api.github.com` pagination origin checks (`10/10` shadow issues synced).
- **Documentation & Reviewer Polish (`T3`, `T4`):** Added Key Results TL;DR and API quick start in `README.md`, fixed `render_shadow` in `src/make_readme_tables.py` (`Predictions recorded for 10 issues.`), updated `scripts/demo.md`, `scripts/run_local_shadow.md`, `.env.example`, and recorded PowerShell 5.1 env override guidance in `AGENTS.md`.

## Verification Results
- **Lint (`ruff`):** `uv run ruff check src scripts tests` → `All checks passed!`
- **Test Suite (`pytest`):** `uv run pytest -q -p no:cacheprovider` → `208 passed, 1 warning in 25.10s` (covers API, deterministic model build, Compose/ignore rules, `GET`-only workflows/refresh guard, and README sync)
- **README Table Sync:** `uv run python src/make_readme_tables.py` → idempotent (`readme_idempotent=True`)
- **Frozen Benchmark Integrity (`git diff main..feat/innotech-triage-ready` empty + SHA-256 verified):**
  - `data/processed/issues.parquet`: `11f4532cd6f7867fe853d08fd9f8cddfc86042f09581515bbdba2ef06687e6ad`
  - `models/tfidf_component.joblib`: `15c39c10997ee4be726c7f5e0b8170e4ccf2c5800e68878ed31c4c60413f3771`
  - `prompts/component_v2.md`: `56e1ad3cad9338a01624a1b673ad0dd2f9d502605058601750171358b87af0db`
  - `reports/frozen_test_config.json`, `reports/llm_test_lock.json`, `reports/llm_test_predictions.csv`, `reports/results_llm_test.json`: untouched
- **Real Docker Smoke Test (`127.0.0.1:8020`, torn down via `docker compose down` / `docker stop`):**
  - Compose PostgreSQL (`PREDICTOR_TOKEN` set, whitespace `GROQ_API_KEY` override): `/health` `tfidf_loaded=True`, unauthenticated `/predict` `401`, authenticated `/predict` `tfidf` & `tfidf_fallback` (`fallback=True`), `/shadow/stats` unchanged.
  - Standalone container (`github-issue-triage-predictor:latest`, zero `.env`/token/key): `/health` `tfidf_loaded=True` (`db=sqlite`), `/predict` `tfidf` & `tfidf_fallback` (`fallback=True`), `n_pred=0`, `n_runs=0`.
- **Independent Cross-Family Reviews (`T4`):**
  - Round 1: `codex` (`gpt-6.2-astra` `xhigh`) found `0 P0, 3 P1, 5 P2`; `claudeAgent` (`claude-opus-5-5` `high`) found `0 P0, 7 P1, 9 P2` — all P1s and addressed P2s fixed in `5cf9d21`.
  - Round 2 Re-Audit:
    - [T4-Reaudit-Code](t3-thread://v2/60838558-6508-4a46-b74a-6410a6b70cdf/thread:delegated-task:command%3Amcp%3A5dde0cdb-74d7-4eab-b39e-d70ed679deac%3Adelegate-task%3At4-reaudit-code-r2) (`codex` / `gpt-6.2-astra` `xhigh`): **0 P0, 0 P1** (all 8 Round-1 findings resolved, 0 P0 regressions).
    - [T4-Reaudit-UX](t3-thread://v2/60838558-6508-4a46-b74a-6410a6b70cdf/thread:delegated-task:command%3Amcp%3A5dde0cdb-74d7-4eab-b39e-d70ed679deac%3Adelegate-task%3At4-reaudit-ux-r2) (`claudeAgent` / `claude-opus-5-5` `high`): **0 P0, 0 P1** (all 7 P1s & addressed P2s resolved, 0 P0 regressions).

## Items Waiting for Human Approval
1. Review `git log main..feat/innotech-triage-ready` and `git diff main..feat/innotech-triage-ready`.
2. Approve pushing `feat/innotech-triage-ready` / opening a PR or merging into `main` (not performed automatically).

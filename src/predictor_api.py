"""Accept GitHub issue snapshots and store shadow predictions without writing to GitHub."""

import hashlib
import hmac
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import joblib
from dotenv import load_dotenv
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.security import APIKeyHeader
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt, field_validator

import config
import shadow_config
import shadow_store
from build_dataset import (
    INIT_WINDOW_S,
    TYPE_MAP,
    actor_is_bot,
    component_text,
    detect_form,
    last_label_actors,
    type_of,
)
from ensure_tfidf_model import ensure_tfidf_model
from llm_classifier import LLMClassifier, MissingAPIKey, QuotaExhausted
from taxonomy import group_of

ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "data" / "processed" / "issues.parquet"
TFIDF_MODEL_PATH = ROOT / "models" / "tfidf_serving.joblib"
FORM_TO_TYPE = {"bug_form": "bug", "feature_form": "enhancement"}
_TOKEN_HEADER = APIKeyHeader(
    name="X-Predictor-Token",
    scheme_name="PredictorToken",
    description=(
        "Optional shared secret. Required only when PREDICTOR_TOKEN is set on the server; "
        "leave blank for the default local demo."
    ),
    auto_error=False,
)
OPENAPI_TAGS = [
    {
        "name": "predict",
        "description": "Stateless single-issue component routing demo (never writes to shadow_store).",
    },
    {
        "name": "ops",
        "description": "Service health, loaded model readiness, and active routing configuration.",
    },
    {
        "name": "shadow (n8n internal)",
        "description": (
            "Internal endpoints driven by the scheduled n8n shadow workflow "
            "(POST routes write to shadow_store)."
        ),
    },
]

_DATAFRAME_BUG_EXAMPLE = {
    "title": "st.dataframe column_config.NumberColumn ignores format string",
    "body": (
        "### Summary\n"
        "Using `st.column_config.NumberColumn(format='$%.2f')` in `st.dataframe` "
        "renders unformatted floats.\n\n"
        "### Steps To Reproduce\n"
        "Pass a `NumberColumn` format string to `st.dataframe(df, column_config=...)`."
    ),
    "policy": "hybrid",
}

_PLOTLY_FEATURE_EXAMPLE = {
    "title": "Add synchronized zoom across multiple st.plotly_chart instances",
    "body": (
        "### Summary\n"
        "Allow linked zoom and pan ranges across `st.plotly_chart` components.\n\n"
        "### Why?\n"
        "Analysts comparing aligned time series need shared x-axis zoom."
    ),
    "policy": "hybrid",
}

_PREDICT_OPENAPI_EXAMPLES = {
    "bug_tfidf": {
        "summary": "High-confidence bug -> local TF-IDF route",
        "value": _DATAFRAME_BUG_EXAMPLE,
    },
    "ambiguous_hybrid": {
        "summary": "Cross-cutting issue (TF-IDF < 0.5) -> LLM or zero-key fallback",
        "value": {
            "title": "App freezes when toggling sidebar widget inside fragment",
            "body": (
                "### Summary\n"
                "Clicking a toggle inside `@st.fragment` in `st.sidebar` causes a blank rerun loop.\n\n"
                "### Steps To Reproduce\n"
                "Toggle a sidebar widget inside a fragment."
            ),
            "policy": "hybrid",
        },
    },
    "llm_all_or_fallback": {
        "summary": "Force LLM route (shows tfidf_fallback when GROQ_API_KEY is unset)",
        "value": {**_PLOTLY_FEATURE_EXAMPLE, "policy": "llm_all"},
    },
}

_PREDICT_RESPONSES = {
    401: {
        "description": "Missing or invalid X-Predictor-Token when PREDICTOR_TOKEN is configured",
        "content": {
            "application/json": {
                "example": {"detail": "Invalid or missing predictor token"}
            }
        },
    },
    503: {
        "description": "Requested model unavailable and no fallback loaded",
        "content": {
            "application/json": {
                "examples": {
                    "tfidf_unavailable": {
                        "value": {"detail": "TF-IDF model is unavailable"}
                    },
                    "both_unavailable": {
                        "value": {
                            "detail": "LLM classifier unavailable and TF-IDF fallback model is not loaded"
                        }
                    },
                }
            }
        },
    },
}


class GitHubLabel(BaseModel):
    name: str


class GitHubActor(BaseModel):
    login: str


class GitHubIssue(BaseModel):
    number: PositiveInt
    title: str = ""
    body: str | None = None
    created_at: AwareDatetime | None = None
    html_url: str | None = None
    state: str | None = None
    labels: list[GitHubLabel | str] = Field(default_factory=list)
    pull_request: dict | None = None

    @property
    def is_pr(self) -> bool:
        return "pull_request" in self.model_fields_set

    @property
    def label_names(self) -> list[str]:
        return [label if isinstance(label, str) else label.name for label in self.labels]


class GitHubEvent(BaseModel):
    event: str
    created_at: AwareDatetime | None = None
    label: GitHubLabel | str | None = None
    actor: GitHubActor | str | None = None


class RunPayload(BaseModel):
    issues: list[GitHubIssue]
    max_predict: NonNegativeInt = shadow_config.SHADOW_MAX_PREDICT


class GroundTruthPayload(BaseModel):
    issues: list[GitHubIssue]
    events: dict[PositiveInt, list[GitHubEvent]]


class PredictRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                _DATAFRAME_BUG_EXAMPLE,
                _PLOTLY_FEATURE_EXAMPLE,
            ]
        },
    )

    title: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="GitHub issue title (1-500 characters; must not be whitespace-only).",
    )
    body: str | None = Field(
        default=None,
        max_length=20_000,
        description=(
            "Optional GitHub issue Markdown body (up to 20,000 characters). "
            "Streamlit bug/feature form headings (such as `### Steps To Reproduce` or `### Why?`) "
            "enable misfiled-form detection on the LLM route."
        ),
    )
    policy: Literal["hybrid", "tfidf_only", "llm_all"] = Field(
        default="hybrid",
        description=(
            "Routing policy: `hybrid` uses local TF-IDF when max probability >= threshold (default 0.5) "
            "and Groq LLM otherwise; `tfidf_only` stays strictly local (corresponds to "
            "`SHADOW_LLM_POLICY=off` in shadow mode); `llm_all` always tries Groq LLM first with "
            "automatic TF-IDF fallback if unavailable."
        ),
    )

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("title must not be empty or whitespace-only")
        return value


class PredictResponse(BaseModel):
    final_component: str | None = Field(
        description=(
            "Final predicted Streamlit component group for triage routing, "
            "or `null` when `needs_human` is true."
        )
    )
    route: Literal["tfidf", "llm", "tfidf_fallback"] = Field(
        description=(
            'Model route that produced the final prediction: `"tfidf"`, `"llm"`, or '
            '`"tfidf_fallback"` (corresponds to `"tfidf_quota_fallback"` in shadow mode).'
        )
    )
    tfidf_component: str | None = Field(
        description=(
            "Top component group predicted by the local TF-IDF classifier, "
            "or `null` if the TF-IDF model is not loaded."
        )
    )
    tfidf_proba: float | None = Field(
        description=(
            "Calibrated maximum class probability from the local TF-IDF classifier, "
            "or `null` if the TF-IDF model is not loaded."
        )
    )
    llm_component: str | None = Field(
        description=(
            'Raw component group proposed by the Groq LLM when `route == "llm"` '
            "(preserved even when `needs_human` is true); `null` on TF-IDF routes."
        )
    )
    confidence: float | None = Field(
        description=(
            "Calibrated TF-IDF max class probability on `tfidf` and `tfidf_fallback` routes; "
            "uncalibrated LLM self-reported confidence on `llm` "
            "(do not threshold on LLM confidence — see error analysis)."
        )
    )
    is_misfiled: bool | None = Field(
        description=(
            '`true`/`false` only when `route == "llm"` AND a bug/feature issue-form heading '
            "is detected in `body`; always `null` on `tfidf` and `tfidf_fallback` "
            "(including zero-key demo mode)."
        )
    )
    needs_human: bool = Field(
        description=(
            "Whether the issue should be escalated for human review "
            "(true only when the LLM requests human triage; false on TF-IDF routes)."
        )
    )
    quota_or_key_fallback: bool = Field(
        description=(
            "True when an LLM route fell back to local TF-IDF due to a missing `GROQ_API_KEY`, "
            "exhausted Groq quota, or upstream LLM error."
        )
    )
    latency_ms: float = Field(
        description="End-to-end server-side prediction latency in milliseconds."
    )


def _require_token(request: Request, provided: str | None = Depends(_TOKEN_HEADER)) -> None:
    expected = getattr(request.app.state, "predictor_token", None)
    if expected is None:
        expected = os.getenv("PREDICTOR_TOKEN") or ""
    if not expected:
        return
    if not hmac.compare_digest((provided or "").encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid or missing predictor token")


def _compute_config_hash(
    prompt_path: Path, model: str, policy: str, tfidf_threshold: float, tfidf_path: Path
) -> str:
    prompt_sha = hashlib.sha256(prompt_path.read_bytes()).hexdigest() if prompt_path.is_file() else ""
    tfidf_sha = hashlib.sha256(tfidf_path.read_bytes()).hexdigest() if tfidf_path.is_file() else ""
    payload = json.dumps({
        "prompt_sha256": prompt_sha,
        "model": model,
        "policy": policy,
        "tfidf_threshold": tfidf_threshold,
        "tfidf_sha256": tfidf_sha,
    }, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    app.state.predictor_token = os.getenv("PREDICTOR_TOKEN") or ""
    app.state.db = shadow_store.init_db().url.get_backend_name()
    app.state.model = config.DEFAULT_MODEL
    app.state.prompt_path = shadow_config.SHADOW_PROMPT_PATH
    app.state.prompt_version = app.state.prompt_path.stem
    app.state.policy = shadow_config.SHADOW_LLM_POLICY
    app.state.tfidf_threshold = shadow_config.SHADOW_TFIDF_THRESHOLD
    if not TFIDF_MODEL_PATH.is_file() and DATASET_PATH.is_file():
        ensure_tfidf_model(model_path=TFIDF_MODEL_PATH, dataset_path=DATASET_PATH)
    app.state.config_hash = _compute_config_hash(
        app.state.prompt_path,
        app.state.model,
        app.state.policy,
        app.state.tfidf_threshold,
        TFIDF_MODEL_PATH,
    )
    app.state.classifier = None
    app.state.predict_classifier = None
    app.state.classifier_lock = Lock()
    app.state.run_lock = Lock()
    app.state.tfidf = joblib.load(TFIDF_MODEL_PATH) if TFIDF_MODEL_PATH.is_file() else None
    yield


app = FastAPI(
    title="GitHub Issue Triage Predictor API",
    version="0.1.0",
    description=(
        "Predict Streamlit GitHub issue component groups and misfiled issue forms "
        "using a hybrid TF-IDF + Groq LLM router, plus read-only shadow-mode tracking."
    ),
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get(
    "/health",
    tags=["ops"],
    summary="Check model readiness and active configuration",
)
def health(request: Request) -> dict:
    state = request.app.state
    return {"status": "ok", "model": state.model, "prompt_version": state.prompt_version,
            "tfidf_loaded": state.tfidf is not None, "db": state.db,
            "policy": state.policy, "tfidf_threshold": state.tfidf_threshold,
            "config_hash": state.config_hash}


def _tfidf_prediction(model, text: str) -> tuple[str | None, float | None]:
    if model is None:
        return None, None
    probabilities = model.predict_proba([text])[0]
    best = max(range(len(probabilities)), key=probabilities.__getitem__)
    return str(model.classes_[best]), float(probabilities[best])


def _synthetic_issue_number(text: str) -> int:
    digest = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
    return 1_000_000_000 + (digest % 1_000_000_000)


def _template_label_for_prediction(issue: GitHubIssue) -> str | None:
    form = detect_form(issue.body or "")
    return FORM_TO_TYPE.get(form) or type_of(issue.label_names)


def _get_classifier(state) -> LLMClassifier:
    if state.classifier is None:
        with state.classifier_lock:
            if state.classifier is None:
                state.classifier = LLMClassifier(prompt_path=state.prompt_path, model=state.model)
    return state.classifier


def _get_predict_classifier(state) -> LLMClassifier:
    if state.predict_classifier is None:
        with state.classifier_lock:
            if state.predict_classifier is None:
                state.predict_classifier = LLMClassifier(
                    prompt_path=state.prompt_path,
                    model=state.model,
                    cache_dir=config.CACHE_DIR / "predict",
                )
    return state.predict_classifier


def _classify(state, issue: GitHubIssue, template_label: str | None, text: str) -> dict:
    try:
        return _get_classifier(state).classify({
            "number": issue.number, "title": issue.title, "body": issue.body,
            "template_label": template_label, "text_component": text,
        })
    except MissingAPIKey as exc:
        return {"status": "error", "error": str(exc), "needs_human": True}


@app.post(
    "/predict",
    response_model=PredictResponse,
    dependencies=[Depends(_require_token)],
    tags=["predict"],
    summary="Route one GitHub issue to a Streamlit component group (stateless)",
    description=(
        "Classify a single GitHub issue into a Streamlit component group without writing to `shadow_store`. "
        "Under `hybrid` (default), issues with calibrated TF-IDF max probability >= `0.5` stay local on TF-IDF "
        "and lower-confidence issues escalate to Groq LLM; `tfidf_only` stays strictly local; `llm_all` always "
        "attempts Groq LLM first. When `GROQ_API_KEY` is unset, quota is exhausted, or the LLM errors, requests "
        "automatically fall back to local TF-IDF (`route=\"tfidf_fallback\"`, `quota_or_key_fallback=true`)."
    ),
    responses=_PREDICT_RESPONSES,
)
def predict(
    payload: Annotated[PredictRequest, Body(openapi_examples=_PREDICT_OPENAPI_EXAMPLES)],
    request: Request,
) -> PredictResponse:
    started = time.perf_counter()
    state = request.app.state
    text = component_text(payload.title, payload.body)
    template_label = FORM_TO_TYPE.get(detect_form(payload.body or ""))
    tfidf_component, tfidf_proba = _tfidf_prediction(state.tfidf, text)

    if payload.policy == "tfidf_only" and tfidf_component is None:
        raise HTTPException(status_code=503, detail="TF-IDF model is unavailable")

    use_llm = payload.policy == "llm_all" or (
        payload.policy == "hybrid" and (tfidf_proba is None or tfidf_proba < state.tfidf_threshold)
    )
    if not use_llm:
        return PredictResponse(
            final_component=tfidf_component,
            route="tfidf",
            tfidf_component=tfidf_component,
            tfidf_proba=tfidf_proba,
            llm_component=None,
            confidence=tfidf_proba,
            is_misfiled=None,
            needs_human=False,
            quota_or_key_fallback=False,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    result = None
    try:
        result = _get_predict_classifier(state).classify({
            "number": _synthetic_issue_number(text),
            "title": payload.title,
            "body": payload.body,
            "template_label": template_label,
            "text_component": text,
        })
    except (MissingAPIKey, QuotaExhausted):
        result = None

    if result is None or result.get("status") != "ok":
        if tfidf_component is not None:
            return PredictResponse(
                final_component=tfidf_component,
                route="tfidf_fallback",
                tfidf_component=tfidf_component,
                tfidf_proba=tfidf_proba,
                llm_component=None,
                confidence=tfidf_proba,
                is_misfiled=None,
                needs_human=False,
                quota_or_key_fallback=True,
                latency_ms=(time.perf_counter() - started) * 1000,
            )
        raise HTTPException(
            status_code=503,
            detail="LLM classifier unavailable and TF-IDF fallback model is not loaded",
        )

    llm_component = result.get("component")
    needs_human = bool(result.get("needs_human", False))
    return PredictResponse(
        final_component=None if needs_human else llm_component,
        route="llm",
        tfidf_component=tfidf_component,
        tfidf_proba=tfidf_proba,
        llm_component=llm_component,
        confidence=result.get("confidence"),
        is_misfiled=result.get("is_misfiled") if template_label is not None else None,
        needs_human=needs_human,
        quota_or_key_fallback=False,
        latency_ms=(time.perf_counter() - started) * 1000,
    )


def _save_prediction(
    state, issue: GitHubIssue, fetched_at: datetime, template_label: str | None, result: dict,
    route: str, tfidf_component: str | None, tfidf_proba: float | None,
) -> None:
    component = result.get("component")
    final_component = None if (route == "llm" and result.get("needs_human")) else component
    misfiled_pred = result.get("is_misfiled") if (route == "llm" and template_label is not None) else None
    shadow_store.upsert_prediction(
        issue.number, state.model, state.prompt_version,
        status=result["status"], created_at=issue.created_at, fetched_at=fetched_at,
        title=issue.title, url=issue.html_url, form_label=template_label,
        route=route, final_component=final_component, tfidf_threshold=state.tfidf_threshold,
        policy=state.policy, config_hash=state.config_hash,
        component_pred=component if route == "llm" else None, form_type_guess=result.get("form_type_guess"),
        misfiled_pred=misfiled_pred, confidence=result.get("confidence"),
        needs_human=result.get("needs_human"), tfidf_component=tfidf_component, tfidf_proba=tfidf_proba,
        latency_ms=result.get("latency_ms"), prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"), raw_json=result,
    )


@app.post(
    "/shadow/run",
    dependencies=[Depends(_require_token)],
    tags=["shadow (n8n internal)"],
    summary="Run batch shadow predictions (writes to shadow_store)",
    description=(
        "Internal endpoint for the scheduled n8n shadow workflow. Persists deduplicated "
        "predictions and run metadata to `shadow_store`; never writes to GitHub."
    ),
)
def shadow_run(payload: RunPayload, request: Request) -> dict:
    state = request.app.state
    fetched_at = datetime.now(UTC)
    # Serialize runs within the predictor process so overlapping requests share dedupe and quota state.
    with state.run_lock:
        return _run_predictions(state, payload, fetched_at)


def _run_predictions(state, payload: RunPayload, fetched_at: datetime) -> dict:
    run_id = shadow_store.start_run()
    counts = {"n_seen": len(payload.issues), "n_new": 0, "n_predicted": 0,
              "n_skipped_quota": 0, "n_quota_fallback": 0}
    n_errors = 0
    error = None
    quota_exhausted = False
    try:
        unique_issues = {}
        for issue in payload.issues:
            if not issue.is_pr:
                unique_issues.setdefault(issue.number, issue)
        candidates = [
            issue for issue in unique_issues.values()
            if not shadow_store.has_ok_prediction(
                issue.number, state.model, state.prompt_version, config_hash=state.config_hash,
            )
        ]
        counts["n_new"] = len(candidates)
        limit = min(payload.max_predict, shadow_config.SHADOW_MAX_PREDICT_CAP)
        for issue in candidates[:limit]:
            # Prefer form headings in the body; fall back to current type labels when no form heading matches.
            template_label = _template_label_for_prediction(issue)
            text = component_text(issue.title, issue.body)
            tfidf_component, tfidf_proba = _tfidf_prediction(state.tfidf, text)
            use_llm = state.policy == "llm_all" or (
                state.policy == "hybrid" and (tfidf_proba is None or tfidf_proba < state.tfidf_threshold)
            )
            route = "llm" if use_llm else "tfidf"
            result = None
            if use_llm and not quota_exhausted:
                try:
                    result = _classify(state, issue, template_label, text)
                except QuotaExhausted:
                    quota_exhausted = True
                    error = "quota_exhausted"

            if result is None:
                if tfidf_component is None:
                    result = {"status": "error",
                              "error": "quota_exhausted" if use_llm else "tfidf_model_unavailable"}
                else:
                    result = {"status": "ok", "component": tfidf_component}
                    if use_llm:
                        route = "tfidf_quota_fallback"
                        counts["n_quota_fallback"] += 1

            _save_prediction(state, issue, fetched_at, template_label, result, route, tfidf_component, tfidf_proba)
            if result["status"] == "ok":
                counts["n_predicted"] += 1
            else:
                n_errors += 1
                if not quota_exhausted:
                    error = result.get("error") or "classification_failed"
    except Exception as exc:
        error = type(exc).__name__
        raise
    finally:
        shadow_store.finish_run(run_id, **counts, error=error)

    return {"run_id": run_id, **counts, "n_errors": n_errors, "error": error}


@app.get(
    "/shadow/pending_ground_truth",
    tags=["shadow (n8n internal)"],
    summary="List predicted issues awaiting ground-truth sync",
    description="Internal read-only endpoint returning issue numbers in `shadow_store` without ground truth yet.",
)
def pending_ground_truth(limit: Annotated[int, Query(ge=0)] = 50) -> dict:
    return {"issue_numbers": shadow_store.pending_ground_truth(limit)}


def _labeled_events(events: list[GitHubEvent]) -> list[dict]:
    labeled = []
    for event in events:
        if event.event != "labeled" or event.label is None or event.created_at is None:
            continue
        label = event.label.name if isinstance(event.label, GitHubLabel) else event.label
        actor = event.actor.login if isinstance(event.actor, GitHubActor) else event.actor
        labeled.append({"event": event.event, "label": label, "actor": actor,
                        "created_at": event.created_at.isoformat()})
    return labeled


def _initial_nonbot_type(created_at: datetime | None, events: list[dict]) -> str | None:
    if created_at is None:
        return None
    t0 = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
    init = set()
    for event in events:
        if event["event"] != "labeled" or event["label"] not in TYPE_MAP:
            continue
        actor = event.get("actor")
        if not actor or actor_is_bot(actor):
            continue
        event_at = datetime.fromisoformat(event["created_at"])
        if event_at.tzinfo is None:
            event_at = event_at.replace(tzinfo=UTC)
        if (event_at - t0).total_seconds() < INIT_WINDOW_S:
            init.add(event["label"])
    return type_of(init)


@app.post(
    "/shadow/ground_truth",
    dependencies=[Depends(_require_token)],
    tags=["shadow (n8n internal)"],
    summary="Record human ground-truth labels (writes to shadow_store)",
    description=(
        "Internal endpoint for the scheduled n8n shadow workflow. Persists non-bot human "
        "component and misfiled ground truth rows into `shadow_store`."
    ),
)
def update_ground_truth(payload: GroundTruthPayload) -> dict:
    updated = set()
    for issue in payload.issues:
        if issue.is_pr or issue.number in updated or issue.number not in payload.events:
            continue
        events = _labeled_events(payload.events[issue.number])
        actors = last_label_actors(events)
        nonbot_labels = [label for label in issue.label_names if not actor_is_bot(actors.get(label))]
        features = [label for label in nonbot_labels if label.startswith("feature:")]
        type_label = type_of(nonbot_labels)
        template_label = _initial_nonbot_type(issue.created_at, events)
        shadow_store.upsert_ground_truth(
            issue.number, human_feature_labels=features, component=group_of(features),
            type_label=type_label, template_label=template_label, state=issue.state,
            misfiled=template_label != type_label if template_label and type_label else None,
        )
        updated.add(issue.number)
    return {"n_updated": len(updated)}


@app.get(
    "/shadow/stats",
    tags=["shadow (n8n internal)"],
    summary="Summarize shadow-mode predictions and agreement",
    description="Internal read-only endpoint returning aggregate shadow-mode counts and agreement metrics from `shadow_store`.",
)
def stats() -> dict:
    return shadow_store.stats()

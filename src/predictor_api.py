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
from fastapi import Depends, FastAPI, HTTPException, Query, Request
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
TFIDF_MODEL_PATH = ROOT / "models" / "tfidf_component.joblib"
FORM_TO_TYPE = {"bug_form": "bug", "feature_form": "enhancement"}
_TOKEN_HEADER = APIKeyHeader(name="X-Predictor-Token", auto_error=False)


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
                {
                    "title": "st.dataframe column_config.NumberColumn ignores format string",
                    "body": (
                        "### Summary\n"
                        "Using `st.column_config.NumberColumn(format='$%.2f')` in `st.dataframe` "
                        "renders unformatted floats.\n\n"
                        "### Steps To Reproduce\n"
                        "Pass a `NumberColumn` format string to `st.dataframe(df, column_config=...)`."
                    ),
                    "policy": "hybrid",
                },
                {
                    "title": "Add synchronized zoom across multiple st.plotly_chart instances",
                    "body": (
                        "### Summary\n"
                        "Allow linked zoom and pan ranges across `st.plotly_chart` components.\n\n"
                        "### Why?\n"
                        "Analysts comparing aligned time series need shared x-axis zoom."
                    ),
                    "policy": "hybrid",
                },
            ]
        },
    )

    title: str = Field(..., min_length=1, max_length=500)
    body: str | None = Field(default=None, max_length=20_000)
    policy: Literal["hybrid", "tfidf_only", "llm_all"] = Field(default="hybrid")

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("title must not be empty or whitespace-only")
        return value


class PredictResponse(BaseModel):
    final_component: str | None
    route: Literal["tfidf", "llm", "tfidf_fallback"]
    tfidf_component: str | None
    tfidf_proba: float | None
    llm_component: str | None
    confidence: float | None
    is_misfiled: bool | None
    needs_human: bool
    quota_or_key_fallback: bool
    latency_ms: float


def _require_token(provided: str | None = Depends(_TOKEN_HEADER)) -> None:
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
    lifespan=lifespan,
)


@app.get("/health")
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


def _classify(state, issue: GitHubIssue, template_label: str | None, text: str) -> dict:
    try:
        return _get_classifier(state).classify({
            "number": issue.number, "title": issue.title, "body": issue.body,
            "template_label": template_label, "text_component": text,
        })
    except MissingAPIKey as exc:
        return {"status": "error", "error": str(exc), "needs_human": True}


@app.post("/predict", response_model=PredictResponse, dependencies=[Depends(_require_token)])
def predict(payload: PredictRequest, request: Request) -> PredictResponse:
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
        result = _get_classifier(state).classify({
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


@app.post("/shadow/run", dependencies=[Depends(_require_token)])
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


@app.get("/shadow/pending_ground_truth")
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


@app.post("/shadow/ground_truth", dependencies=[Depends(_require_token)])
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


@app.get("/shadow/stats")
def stats() -> dict:
    return shadow_store.stats()

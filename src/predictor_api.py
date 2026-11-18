"""Accept GitHub issue snapshots and store shadow predictions without writing to GitHub."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated

import joblib
from fastapi import FastAPI, Query, Request
from pydantic import AwareDatetime, BaseModel, Field, NonNegativeInt, PositiveInt

import config
import shadow_config
import shadow_store
from build_dataset import actor_is_bot, component_text, initial_type, last_label_actors, type_of
from llm_classifier import LLMClassifier, MissingAPIKey, QuotaExhausted
from taxonomy import group_of

TFIDF_MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "tfidf_component.joblib"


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


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = shadow_store.init_db().url.get_backend_name()
    app.state.model = config.DEFAULT_MODEL
    app.state.prompt_path = shadow_config.SHADOW_PROMPT_PATH
    app.state.prompt_version = app.state.prompt_path.stem
    app.state.policy = shadow_config.SHADOW_LLM_POLICY
    app.state.tfidf_threshold = shadow_config.SHADOW_TFIDF_THRESHOLD
    app.state.classifier = None
    app.state.run_lock = Lock()
    app.state.tfidf = joblib.load(TFIDF_MODEL_PATH) if TFIDF_MODEL_PATH.is_file() else None
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health(request: Request) -> dict:
    state = request.app.state
    return {"status": "ok", "model": state.model, "prompt_version": state.prompt_version,
            "tfidf_loaded": state.tfidf is not None, "db": state.db,
            "policy": state.policy, "tfidf_threshold": state.tfidf_threshold}


def _tfidf_prediction(model, text: str) -> tuple[str | None, float | None]:
    if model is None:
        return None, None
    probabilities = model.predict_proba([text])[0]
    best = max(range(len(probabilities)), key=probabilities.__getitem__)
    return str(model.classes_[best]), float(probabilities[best])


def _classify(state, issue: GitHubIssue, template_label: str | None, text: str) -> dict:
    try:
        if state.classifier is None:
            state.classifier = LLMClassifier(prompt_path=state.prompt_path)
        return state.classifier.classify({
            "number": issue.number, "title": issue.title, "body": issue.body,
            "template_label": template_label, "text_component": text,
        })
    except MissingAPIKey as exc:
        return {"status": "error", "error": str(exc), "needs_human": True}


def _save_prediction(
    state, issue: GitHubIssue, fetched_at: datetime, template_label: str | None, result: dict,
    route: str, tfidf_component: str | None, tfidf_proba: float | None,
) -> None:
    component = result.get("component")
    shadow_store.upsert_prediction(
        issue.number, state.model, state.prompt_version,
        status=result["status"], created_at=issue.created_at, fetched_at=fetched_at,
        title=issue.title, url=issue.html_url, form_label=template_label,
        route=route, final_component=component, tfidf_threshold=state.tfidf_threshold, policy=state.policy,
        component_pred=component if route == "llm" else None, form_type_guess=result.get("form_type_guess"),
        misfiled_pred=result.get("is_misfiled"), confidence=result.get("confidence"),
        needs_human=result.get("needs_human"), tfidf_component=tfidf_component, tfidf_proba=tfidf_proba,
        latency_ms=result.get("latency_ms"), prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"), raw_json=result,
    )


@app.post("/shadow/run")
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
        candidates = [issue for issue in unique_issues.values()
                      if not shadow_store.has_ok_prediction(issue.number, state.model, state.prompt_version)]
        counts["n_new"] = len(candidates)
        for issue in candidates[:payload.max_predict]:
            # A newly opened issue carries its form label. On older issues it may have been edited.
            template_label = type_of(issue.label_names)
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


@app.post("/shadow/ground_truth")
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
        template_label = initial_type({"created_at": issue.created_at}, events) if issue.created_at else None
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

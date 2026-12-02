"""Persistence for shadow predictions and human ground truth."""

import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    and_,
    case,
    create_engine,
    func,
    inspect,
    or_,
    select,
)
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateColumn


DEFAULT_DATABASE_URL = "sqlite:///data/shadow.db"
GROUND_TRUTH_MAX_AGE = timedelta(days=7)
metadata = MetaData()

predictions = Table(
    "predictions",
    metadata,
    Column("issue_number", Integer, primary_key=True),
    Column("model", String, primary_key=True),
    Column("prompt_version", String, primary_key=True),
    Column("created_at", DateTime(timezone=True)),
    Column("fetched_at", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)),
    Column("title", Text),
    Column("url", Text),
    Column("form_label", String),
    Column("component_pred", String),
    Column("form_type_guess", String),
    Column("misfiled_pred", Boolean),
    Column("confidence", Float),
    Column("needs_human", Boolean),
    Column("tfidf_component", String),
    Column("tfidf_proba", Float),
    Column("route", String),
    Column("final_component", String),
    Column("tfidf_threshold", Float),
    Column("policy", String),
    Column("config_hash", String),
    Column("latency_ms", Float),
    Column("prompt_tokens", Integer),
    Column("completion_tokens", Integer),
    Column("status", String, nullable=False),
    Column("raw_json", JSON),
    CheckConstraint("status IN ('ok', 'error', 'skipped_quota')", name="prediction_status"),
)

ground_truth = Table(
    "ground_truth",
    metadata,
    Column("issue_number", Integer, primary_key=True, autoincrement=False),
    Column("human_feature_labels", JSON),
    Column("component", String),
    Column("type_label", String),
    Column("template_label", String),
    Column("misfiled", Boolean),
    Column("state", String),
    Column("checked_at", DateTime(timezone=True), nullable=False),
)

runs = Table(
    "runs",
    metadata,
    Column("run_id", Integer, primary_key=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True)),
    Column("n_seen", Integer, nullable=False, server_default="0"),
    Column("n_new", Integer, nullable=False, server_default="0"),
    Column("n_predicted", Integer, nullable=False, server_default="0"),
    Column("n_skipped_quota", Integer, nullable=False, server_default="0"),
    Column("n_quota_fallback", Integer, nullable=False, server_default="0"),
    Column("error", Text),
)


@lru_cache
def _create_engine(url: URL) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def _engine() -> Engine:
    url = make_url(os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.get_backend_name() == "sqlite" and url.database not in {None, "", ":memory:"}:
        if not url.query.get("uri"):
            url = url.set(database=str(Path(url.database).resolve()))
    return _create_engine(url)


def init_db() -> Engine:
    """Create or upgrade shadow tables and return the configured engine."""
    engine = _engine()
    url = engine.url
    if url.get_backend_name() == "sqlite" and url.database not in {None, "", ":memory:"}:
        if not url.query.get("uri"):
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)
    with engine.begin() as connection:
        if engine.dialect.name == "sqlite":
            # Serialize inspection and DDL across SQLite processes.
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        metadata.create_all(connection)
        inspector = inspect(connection)
        for table, names in (
            (predictions, ("route", "final_component", "tfidf_threshold", "policy", "config_hash")),
            (runs, ("n_quota_fallback",)),
        ):
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for name in names:
                if name in existing:
                    continue
                definition = CreateColumn(table.c[name]).compile(dialect=engine.dialect)
                if_missing = " IF NOT EXISTS" if engine.dialect.name == "postgresql" else ""
                connection.exec_driver_sql(f"ALTER TABLE {table.name} ADD COLUMN{if_missing} {definition}")
    return engine


def _as_utc(value: str | datetime) -> datetime:
    timestamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _upsert(table, key: dict, values: dict, update_if=None) -> None:
    engine = _engine()
    matches_key = and_(*(table.c[name] == value for name, value in key.items()))
    existing = select(1).select_from(table).where(matches_key)
    update = table.update().where(matches_key).values(**values)
    if update_if is not None:
        update = update.where(update_if)

    with engine.begin() as connection:
        if connection.scalar(existing):
            connection.execute(update)
            return
        try:
            # A concurrent insert can win after our SELECT. The savepoint keeps
            # the transaction usable on PostgreSQL after the failed INSERT.
            with connection.begin_nested():
                connection.execute(table.insert().values(**key, **values))
        except IntegrityError:
            if not connection.scalar(existing):
                raise
            connection.execute(update)


def upsert_prediction(
    issue_number: int, model: str, prompt_version: str, *, status: str, **fields
) -> None:
    """Patch a prediction by key. Failed retries preserve an existing success."""
    key = {"issue_number": issue_number, "model": model, "prompt_version": prompt_version}
    for name in ("created_at", "fetched_at"):
        if fields.get(name) is not None:
            fields[name] = _as_utc(fields[name])
    update_if = predictions.c.status != "ok" if status != "ok" else None
    _upsert(predictions, key, {"status": status, **fields}, update_if)


def has_ok_prediction(
    number: int, model: str, prompt_version: str, config_hash: str | None = None
) -> bool:
    conditions = [
        predictions.c.issue_number == number,
        predictions.c.model == model,
        predictions.c.prompt_version == prompt_version,
        predictions.c.status == "ok",
    ]
    if config_hash is not None:
        conditions.append(predictions.c.config_hash == config_hash)
    query = select(1).select_from(predictions).where(*conditions)
    with _engine().connect() as connection:
        return connection.scalar(query) is not None


def start_run() -> int:
    with _engine().begin() as connection:
        result = connection.execute(runs.insert().values(started_at=datetime.now(UTC)))
        return result.inserted_primary_key[0]


def finish_run(
    run_id: int,
    *,
    n_seen: int = 0,
    n_new: int = 0,
    n_predicted: int = 0,
    n_skipped_quota: int = 0,
    n_quota_fallback: int = 0,
    error: str | None = None,
) -> None:
    with _engine().begin() as connection:
        connection.execute(
            runs.update().where(runs.c.run_id == run_id).values(
                finished_at=datetime.now(UTC),
                n_seen=n_seen,
                n_new=n_new,
                n_predicted=n_predicted,
                n_skipped_quota=n_skipped_quota,
                n_quota_fallback=n_quota_fallback,
                error=error,
            )
        )


def recent_runs(limit: int = 10) -> list[dict]:
    """Return the latest runs, including any still in progress."""
    query = select(runs).order_by(runs.c.run_id.desc()).limit(limit)
    with _engine().connect() as connection:
        rows = [dict(row) for row in connection.execute(query).mappings()]
    for row in rows:
        for field in ("started_at", "finished_at"):
            if row[field] is not None:
                row[field] = _as_utc(row[field]).isoformat()
    return rows


def upsert_ground_truth(issue_number: int, **fields) -> None:
    """Patch human labels and refresh checked_at unless supplied explicitly."""
    checked_at = fields.pop("checked_at", None)
    fields["checked_at"] = _as_utc(checked_at) if checked_at is not None else datetime.now(UTC)
    _upsert(ground_truth, {"issue_number": issue_number}, fields)


def pending_ground_truth(limit: int = 50) -> list[int]:
    """Return distinct successful issues, prioritizing unchecked then oldest checks."""
    if limit < 0:
        raise ValueError("limit must be nonnegative")
    number = predictions.c.issue_number
    checked_at = ground_truth.c.checked_at
    stale_before = datetime.now(UTC) - GROUND_TRUTH_MAX_AGE
    query = (
        select(number)
        .select_from(predictions.outerjoin(ground_truth, number == ground_truth.c.issue_number))
        .where(predictions.c.status == "ok", or_(checked_at.is_(None), checked_at < stale_before))
        .group_by(number, checked_at)
        .order_by(case((checked_at.is_(None), 0), else_=1), checked_at, number)
        .limit(limit)
    )
    with _engine().connect() as connection:
        return list(connection.scalars(query))


def prediction_urls(issue_numbers: list[int]) -> dict[int, list[str]]:
    """Return distinct non-empty URLs recorded for successful predictions of the given issues."""
    if not issue_numbers:
        return {}
    query = (
        select(predictions.c.issue_number, predictions.c.url)
        .where(
            predictions.c.status == "ok",
            predictions.c.issue_number.in_(issue_numbers),
            predictions.c.url.is_not(None),
        )
        .order_by(predictions.c.issue_number, predictions.c.url)
    )
    urls: dict[int, list[str]] = {}
    with _engine().connect() as connection:
        for number, url in connection.execute(query):
            if not url or not url.strip():
                continue
            bucket = urls.setdefault(number, [])
            if url not in bucket:
                bucket.append(url)
    return urls


def stats() -> dict:
    """Summarize persisted rows and compare successful predictions with human labels."""
    pred, truth = predictions.c, ground_truth.c
    truth_component_eligible = and_(truth.component.is_not(None), truth.component != "multi")
    component_eligible = and_(
        pred.component_pred.is_not(None), pred.component_pred != "multi", truth_component_eligible,
    )
    final_component_eligible = and_(
        pred.final_component.is_not(None), pred.final_component != "multi", truth_component_eligible,
    )
    misfiled_eligible = and_(pred.misfiled_pred.is_not(None), truth.misfiled.is_not(None))
    agreement = (
        select(
            func.count(truth.issue_number.distinct()),
            func.count(func.distinct(case((or_(component_eligible, final_component_eligible), truth.issue_number)))),
            func.count(func.distinct(case((misfiled_eligible, truth.issue_number)))),
            func.count(case((component_eligible, 1))),
            func.count(case((and_(component_eligible, pred.component_pred == truth.component), 1))),
            func.count(case((final_component_eligible, 1))),
            func.count(case((and_(final_component_eligible, pred.final_component == truth.component), 1))),
            func.count(case((misfiled_eligible, 1))),
            func.count(case((and_(misfiled_eligible, pred.misfiled_pred == truth.misfiled), 1))),
        )
        .select_from(predictions.join(ground_truth, pred.issue_number == truth.issue_number))
        .where(pred.status == "ok")
    )
    with _engine().connect() as connection:
        n_predictions, n_skipped_quota = connection.execute(
            select(func.count(), func.count(case((pred.status == "skipped_quota", 1))))
            .select_from(predictions)
        ).one()
        n_issues, first, last = connection.execute(
            select(func.count(pred.issue_number.distinct()), func.min(pred.fetched_at), func.max(pred.fetched_at))
            .where(pred.status == "ok")
        ).one()
        (
            n_ground_truth,
            n_scorable_component,
            n_scorable_misfiled,
            component_n,
            component_match,
            final_n,
            final_match,
            misfiled_n,
            misfiled_match,
        ) = connection.execute(agreement).one()
        n_runs = connection.scalar(select(func.count()).select_from(runs))
        route_counts = connection.execute(
            select(pred.route, func.count()).where(pred.route.is_not(None)).group_by(pred.route)
        )
        route_distribution = {route: count for route, count in route_counts}

    return {
        "n_predictions": n_predictions,
        "n_predicted_issues": n_issues,
        "n_with_ground_truth": n_ground_truth,
        "n_ground_truth_checked": n_ground_truth,
        "n_scorable_component": n_scorable_component,
        "n_scorable_misfiled": n_scorable_misfiled,
        "n_runs": n_runs,
        "n_skipped_quota": n_skipped_quota,
        "first_fetched_at": _as_utc(first).isoformat() if first is not None else None,
        "last_fetched_at": _as_utc(last).isoformat() if last is not None else None,
        "route_distribution": route_distribution,
        "component_agreement": {"n": component_n, "rate": component_match / component_n if component_n else None},
        "final_component_agreement": {"n": final_n, "rate": final_match / final_n if final_n else None},
        "misfiled_agreement": {"n": misfiled_n, "rate": misfiled_match / misfiled_n if misfiled_n else None},
    }

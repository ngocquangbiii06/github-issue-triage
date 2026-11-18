from datetime import UTC, datetime, timedelta
from importlib import import_module

import pytest
from sqlalchemy import inspect, select


@pytest.fixture
def store(tmp_path, monkeypatch):
    shadow_store = import_module("shadow_store")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'shadow.db'}")
    engine = shadow_store.init_db()
    try:
        yield shadow_store, engine
    finally:
        engine.dispose()


def test_init_db_is_idempotent(store):
    db, engine = store
    db.init_db()
    assert set(inspect(engine).get_table_names()) == {
        "predictions", "ground_truth", "runs"
    }
    assert inspect(engine).get_pk_constraint("predictions")["constrained_columns"] == [
        "issue_number", "model", "prompt_version"
    ]


def test_default_database_path(tmp_path, monkeypatch):
    db = import_module("shadow_store")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "")
    engine = db.init_db()
    try:
        assert (tmp_path / "data" / "shadow.db").is_file()
    finally:
        engine.dispose()


def test_prediction_retries_update_the_same_key(store):
    db, engine = store
    db.upsert_prediction(12, "model-a", "v1", status="skipped_quota", title="Retry me")
    assert not db.has_ok_prediction(12, "model-a", "v1")
    db.upsert_prediction(12, "model-a", "v1", status="ok", raw_json={"component": "charts_media"})
    db.upsert_prediction(12, "model-a", "v1", status="ok", confidence=0.8)
    db.upsert_prediction(12, "model-a", "v1", status="error")
    db.upsert_prediction(12, "model-a", "v2", status="error")

    assert db.has_ok_prediction(12, "model-a", "v1")
    assert not db.has_ok_prediction(12, "model-a", "v2")
    assert not db.has_ok_prediction(12, "model-b", "v1")
    with engine.connect() as connection:
        rows = connection.execute(select(db.predictions).order_by(db.predictions.c.prompt_version))
        first, second = rows.mappings().all()
    assert first["title"] == "Retry me"
    assert first["confidence"] == 0.8
    assert first["raw_json"] == {"component": "charts_media"}
    assert second["status"] == "error"


def test_ground_truth_queue_prioritizes_missing_then_stale(store):
    db, engine = store
    for number in (1, 2, 3, 4):
        db.upsert_prediction(number, "model-a", "v1", status="ok")
    db.upsert_prediction(3, "model-a", "v2", status="ok")
    db.upsert_prediction(5, "model-a", "v1", status="error")
    db.upsert_ground_truth(1, checked_at=datetime.now(UTC) - timedelta(days=8))
    db.upsert_ground_truth(2, checked_at=datetime.now(UTC) - timedelta(days=10))
    db.upsert_ground_truth(4, human_feature_labels=["feature:charts"])
    db.upsert_ground_truth(4, state="closed")

    assert db.pending_ground_truth(50) == [3, 2, 1]
    assert db.pending_ground_truth(2) == [3, 2]
    assert db.pending_ground_truth(0) == []
    with engine.connect() as connection:
        row = connection.execute(
            select(db.ground_truth).where(db.ground_truth.c.issue_number == 4)
        ).mappings().one()
    assert row["human_feature_labels"] == ["feature:charts"]
    assert row["state"] == "closed"


def test_stats_counts_issues_and_eligible_comparisons(store):
    db, _ = store
    assert db.stats()["component_agreement"] == {"n": 0, "rate": None}
    for number, version, component, misfiled in (
        (1, "v1", "charts_media", False),
        (1, "v2", "data_display", True),
        (2, "v1", "data_display", None),
        (3, "v1", "data_display", False),
    ):
        db.upsert_prediction(
            number, "model-a", version, status="ok", component_pred=component,
            misfiled_pred=misfiled, fetched_at=f"2026-11-{number:02d}T12:00:00+07:00",
        )
    db.upsert_prediction(4, "model-a", "v1", status="skipped_quota")
    db.upsert_ground_truth(1, component="charts_media", misfiled=False)
    db.upsert_ground_truth(2, component="multi", misfiled=True)
    db.upsert_ground_truth(4, component="data_display")

    result = db.stats()
    assert result["n_predictions"] == 5
    assert result["n_predicted_issues"] == 3
    assert result["n_with_ground_truth"] == 2
    assert result["n_skipped_quota"] == 1
    assert result["first_fetched_at"] == "2026-11-01T05:00:00+00:00"
    assert result["last_fetched_at"] == "2026-11-03T05:00:00+00:00"
    assert result["component_agreement"] == {"n": 2, "rate": 0.5}
    assert result["misfiled_agreement"] == {"n": 2, "rate": 0.5}


def test_runs_record_progress_and_errors(store):
    db, engine = store
    first = db.start_run()
    second = db.start_run()
    assert first != second
    db.finish_run(first, n_seen=6, n_new=4, n_predicted=2, n_skipped_quota=2, error="quota")

    with engine.connect() as connection:
        runs = connection.execute(select(db.runs).order_by(db.runs.c.run_id)).mappings().all()
    assert runs[0]["finished_at"] >= runs[0]["started_at"]
    assert [runs[0][key] for key in ("n_seen", "n_new", "n_predicted", "n_skipped_quota")] == [
        6, 4, 2, 2
    ]
    assert runs[0]["error"] == "quota"
    assert runs[1]["finished_at"] is None
    assert db.stats()["n_runs"] == 2

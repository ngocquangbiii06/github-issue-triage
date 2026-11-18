import json
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.model_selection import StratifiedKFold

import build_dataset
from taxonomy import GROUP_NAMES


CREATED = "2025-01-01T00:00:00Z"
BOT = "github-actions[bot]"


def issue(number, labels=(), body=None):
    return {
        "number": number, "created_at": CREATED, "closed_at": None,
        "labels": list(labels), "html_url": f"https://example.test/{number}",
        "title": f"Issue {number}", "body": body, "comments": 0,
        "state_reason": "completed", "author_association": "NONE",
    }


def event(label, second, actor="alice", action="labeled"):
    return {
        "label": label, "actor": actor, "event": action,
        "created_at": f"2025-01-01T00:00:{second:02d}Z",
    }


def test_build_dataset_from_local_snapshot(monkeypatch, tmp_path):
    chart = "feature:st.map"
    table = "feature:st.table"
    bug = "type:bug"
    enhancement = "type:enhancement"
    body = (
        "Preamble\n### Summary\nCompare values\n_-_\n"
        "### Checklist\n- [x] I have searched the issues\n"
        "### Debug info\nStreamlit version: 1\n"
        "### Is this a regression?\nYes, version 1\n"
        "### Expected Behavior\nRender a map\n- [ ] hidden checklist entry\n_No response_\n"
        "### Expected Behavior\nRender a chart"
    )
    snapshot = [
        (issue(5, [chart]), [event(chart, 5, BOT)]),
        (issue(2, [chart, table, bug]), [event(chart, 10), event(table, 11), event(bug, 15)]),
        (issue(1, [chart, enhancement], body), [
            event(chart, 40), event(bug, 1), event(chart, 10, BOT),
            event(bug, 20, action="unlabeled"),
            {**event(enhancement, 30, BOT), "created_at": "2025-01-01T00:02:30Z"},
            {**event(enhancement, 50), "created_at": "2025-01-01T00:03:00Z"},
        ]),
        (issue(4, [table]), []),
        (issue(3, [bug]), [event(bug, 5), event(bug, 30, BOT)]),
    ]
    raw = tmp_path / "raw"
    out = tmp_path / "processed"
    (raw / "events").mkdir(parents=True)
    (raw / "issues.jsonl").write_text(
        "\n".join(json.dumps(it) for it, _ in snapshot), encoding="utf-8"
    )
    for it, events in snapshot:
        (raw / "events" / f"{it['number']}.json").write_text(json.dumps(events), encoding="utf-8")
    monkeypatch.setattr(build_dataset, "RAW", raw)
    monkeypatch.setattr(build_dataset, "OUT", out)

    build_dataset.main()

    df = pd.read_parquet(out / "issues.parquet")
    assert df.number.tolist() == [1, 2, 3, 4, 5]
    assert df.split.tolist() == ["dev", "dev", "dev", "dev", "test"]
    assert df.component.fillna("missing").tolist() == [
        "charts_media", "multi", "missing", "data_display", "missing"
    ]
    assert list(df.loc[0, "human_feature_labels"]) == [chart]
    assert list(df.loc[4, "bot_labels"]) == [chart]
    assert list(df.loc[2, "bot_labels"]) == [bug]
    assert df.loc[0, "template_label"] == "bug"
    assert df.loc[0, "target"] == "enhancement"
    assert bool(df.loc[0, "misfiled"])
    assert not bool(df.loc[1, "misfiled"])
    assert pd.isna(df.loc[2, "target"])
    assert pd.isna(df.loc[2, "misfiled"])
    assert pd.isna(df.loc[3, "misfiled"])
    assert df.loc[0, "text_clean"].startswith("Issue 1\n\nCompare values")

    component_text = df.loc[0, "text_component"]
    for fragment in ("Issue 1", "Preamble", "Compare values", "Render a map", "Render a chart"):
        assert fragment in component_text
    for fragment in ("### ", "I have searched the", "_No response_", "Streamlit version:",
                     "Yes, version 1", "hidden checklist entry"):
        assert fragment not in component_text
    meta = json.loads((out / "split_meta.json").read_text(encoding="utf-8"))
    assert meta["cutoff"] == {"created_at": "2025-01-01T00:00:00+00:00", "number": 5}
    assert meta["splits"] == {
        "dev": {"n_issues": 4, "n_with_component": 3},
        "test": {"n_issues": 1, "n_with_component": 0},
    }


def test_component_text_without_sections_and_length_limit():
    assert build_dataset.component_text("Title", "Body\n- [X] remove") == "Title\n\nBody"
    assert len(build_dataset.component_text("Title", "x" * 3100)) == 3000


def test_provenance_counts_actual_removals_and_component_splits():
    from label_provenance import summarize

    table = "feature:st.table"
    chart = "feature:st.map"
    issues = [issue(1, [table, "feature:st.dataframe"]), issue(2, [chart, "type:bug"])]
    events = {
        1: [
            event(table, 5, BOT), event(table, 10, action="unlabeled"),
            event(table, 12, action="unlabeled"), event(table, 15),
            event("ai-review", 2), event("ai-review", 4, action="unlabeled"),
        ],
        2: [
            event(chart, 5, BOT), event("type:bug", 3),
            event("area:frontend", 20, BOT), event("area:frontend", 30, BOT, "unlabeled"),
            event("area:frontend", 40, action="unlabeled"),
        ],
    }
    result = summarize(issues, events)
    assert result["issues_with_ai_review"] == 1
    assert result["families"]["feature"] == {
        "final_human": 1, "final_bot": 1, "final_unknown": 1,
        "bot_labeled": 2, "human_removed_bot": 1,
    }
    assert result["families"]["area"]["human_removed_bot"] == 0
    assert result["families"]["area"]["bot_labeled"] == 1
    assert result["families"]["type"]["final_human"] == 1
    assert result["components"]["data_display"] == {"dev": 1, "test": 0}


def test_misfiled_threshold_uses_out_of_fold_dev_predictions(monkeypatch):
    import baseline_misfiled as baseline

    df = pd.DataFrame({
        "split": ["dev", "dev", "dev", "test"],
        "text_clean": ["dev bug", "dev enhancement", "dev no template", "held-out issue"],
        "target": ["bug", "enhancement", "bug", "enhancement"],
        "template_label": ["bug", "bug", None, "bug"],
        "misfiled": [False, True, None, True],
    })
    cv_predict = Mock(return_value=np.array([[0.8, 0.2], [0.3, 0.7], [0.6, 0.4]]))
    choose_threshold = Mock(return_value=0.6)
    model = Mock(classes_=np.array(["bug", "enhancement"]))
    model.predict_proba.return_value = np.array([[0.1, 0.9]])
    monkeypatch.setattr(baseline, "cross_val_predict", cv_predict)
    monkeypatch.setattr(baseline, "choose_threshold", choose_threshold)
    monkeypatch.setattr(baseline, "make_pipe", lambda: model)

    results = baseline.evaluate(df)

    assert cv_predict.call_args.args[1].tolist() == df.text_clean.iloc[:3].tolist()
    assert cv_predict.call_args.kwargs["method"] == "predict_proba"
    scores, truth = choose_threshold.call_args.args
    assert scores.tolist() == [0.2, 0.7]
    assert truth.tolist() == [False, True]
    assert model.fit.call_args.args[0].tolist() == df.text_clean.iloc[:3].tolist()
    assert model.predict_proba.call_args.args[0].tolist() == ["held-out issue"]
    assert results["n_test_positive"] == 1
    assert results["results"]["tfidf"]["f1"] == 1.0
    assert results["results"]["never_misfiled"]["f1"] == 0.0


def test_component_baseline_artifacts(monkeypatch, tmp_path):
    import joblib
    import baseline_component as baseline

    rows = []
    for group in GROUP_NAMES:
        for index in range(7):
            number = len(rows) + 1
            rows.append({
                "number": number, "url": f"https://example.test/{number}", "title": group,
                "component": group, "text_component": f"example {group} issue",
                "split": "dev" if index < 6 else "test",
            })
    rows.append({**rows[-1], "number": 100, "component": "multi"})
    dataset = tmp_path / "dataset.parquet"
    pd.DataFrame(rows).to_parquet(dataset, index=False)
    monkeypatch.setattr(baseline, "DATASET", dataset)
    monkeypatch.setattr(baseline, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(baseline, "MODEL_PATH", tmp_path / "models" / "model.joblib")
    timings = iter([0.0, 0.01, 0.01, 0.03, 0.0, 0.02, 0.02, 0.06])
    monkeypatch.setattr(baseline, "time", SimpleNamespace(perf_counter=timings.__next__))

    baseline.main()

    report = baseline.REPORTS / "results_component_baseline.json"
    original_report = report.read_bytes()
    results = json.loads(original_report)
    assert results["labels"] == GROUP_NAMES
    assert results["n_test"] == len(GROUP_NAMES)
    assert results["class_counts"]["test"] == dict.fromkeys(GROUP_NAMES, 1)
    assert results["results"]["tfidf"]["confusion_matrix"] == np.eye(len(GROUP_NAMES), dtype=int).tolist()
    assert set(results["results"]["tfidf"]["top_terms"]) == set(GROUP_NAMES)
    predictions = pd.read_csv(baseline.REPORTS / "component_baseline_test_predictions.csv")
    assert predictions.component.tolist() == GROUP_NAMES
    assert predictions.pred.tolist() == GROUP_NAMES
    assert predictions.pred_probability.between(0, 1).all()
    columns = [f"proba_{group}" for group in GROUP_NAMES]
    assert np.allclose(predictions[columns].max(axis=1), predictions.pred_probability)
    oof = pd.read_csv(baseline.REPORTS / "component_baseline_dev_oof.csv")
    assert oof.number.tolist() == [row["number"] for row in rows if row["split"] == "dev"]
    assert np.allclose(oof[columns].sum(axis=1), 1)
    model = joblib.load(baseline.MODEL_PATH)
    assert model.predict(["example data_display issue"]).tolist() == ["data_display"]

    baseline.main()

    assert report.read_bytes() == original_report


def test_component_oof_never_predicts_issues_seen_during_fit():
    import baseline_component as baseline

    class FoldClassifier(ClassifierMixin, BaseEstimator):
        def fit(self, text, labels):
            self.seen_ = set(text)
            self.classes_ = np.unique(labels)
            return self

        def predict_proba(self, text):
            assert self.seen_.isdisjoint(text)
            return np.tile([0.8, 0.2], (len(text), 1))

        def predict(self, text):
            return self.classes_[self.predict_proba(text).argmax(axis=1)]

    a, b = sorted(GROUP_NAMES[:2])
    dev = pd.DataFrame({
        "number": range(10), "text_component": [f"issue {i}" for i in range(10)],
        "component": [a, b] * 5,
    }, index=range(10, 20))
    cv = StratifiedKFold(5, shuffle=True, random_state=42)

    oof = baseline.out_of_fold_predictions(FoldClassifier(), dev, cv)

    assert oof.number.tolist() == list(range(10))
    assert oof.pred.tolist() == [a] * 10
    assert oof[f"proba_{a}"].tolist() == [0.8] * 10
    assert oof[f"proba_{b}"].tolist() == [0.2] * 10

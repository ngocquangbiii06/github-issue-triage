"""Baseline lịch sử phân loại type:bug vs type:enhancement trên snapshot 1.000 issue.

Chạy lại dùng dataset hiện tại và ghi các file hậu tố _rerun.

So sánh:
  majority        : luôn đoán lớp đông nhất của dev
  template_label  : tin nhãn form tự gắn lúc tạo issue (thiếu thì đoán majority)
  tfidf_full      : TF-IDF + LogReg trên title+body gốc  (CÓ leakage từ heading template)
  tfidf_clean     : TF-IDF + LogReg trên title+Summary  (không có heading template)

Hyperparameter chọn bằng 5-fold CV trên DEV. Fit lại trên toàn bộ dev, chấm TEST (cấu hình cố định, không chỉnh theo test).
Chạy: uv run python src/baseline.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline

REP = Path("reports")
LABELS = ["bug", "enhancement"]


def make_pipe():
    return Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=2, max_df=0.9, sublinear_tf=True)),
        ("clf", LogisticRegression(class_weight="balanced", max_iter=2000)),
    ])


def fit_tfidf(dev: pd.DataFrame, col: str):
    grid = GridSearchCV(make_pipe(), {"clf__C": [0.3, 1, 3, 10]}, scoring="f1_macro",
                        cv=StratifiedKFold(5, shuffle=True, random_state=42))
    grid.fit(dev[col], dev.target)
    return grid.best_estimator_, grid.best_params_, grid.best_score_


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    df = pd.read_parquet("data/processed/issues.parquet")
    df = df[df.target.isin(LABELS)].copy()
    dev, test = df[df.split == "dev"], df[df.split == "test"].copy()
    majority = dev.target.mode()[0]
    print(f"dev={len(dev)} test={len(test)} majority={majority}")

    results, preds = {}, {}
    preds["majority"] = np.array([majority] * len(test))
    preds["template_label"] = test.template_label.fillna(majority).to_numpy()
    for name in ("majority", "template_label"):
        results[name] = {"dev_cv_macro_f1": None, "params": None, "latency_ms_per_issue": 0.0}

    for name, col in (("tfidf_full", "text_full"), ("tfidf_clean", "text_clean")):
        model, params, cv = fit_tfidf(dev, col)
        t = time.perf_counter()
        preds[name] = model.predict(test[col])
        lat = (time.perf_counter() - t) / len(test) * 1000
        results[name] = {"dev_cv_macro_f1": round(cv, 4), "params": params, "latency_ms_per_issue": round(lat, 3)}
        if name == "tfidf_clean":  # lưu top feature để giải thích
            vocab = model.named_steps["tfidf"].get_feature_names_out()
            coef = model.named_steps["clf"].coef_[0]  # >0 -> 'enhancement'
            order = np.argsort(coef)
            results[name]["top_bug_terms"] = vocab[order[:20]].tolist()
            results[name]["top_enhancement_terms"] = vocab[order[-20:]][::-1].tolist()

    misfiled = (test.template_label.notna() & (test.template_label != test.target)).to_numpy()
    for name, p in preds.items():
        results[name]["test_macro_f1"] = round(f1_score(test.target, p, average="macro"), 4)
        results[name]["test_accuracy"] = round(float((p == test.target).mean()), 4)
        results[name]["test_confusion[bug,enh]"] = confusion_matrix(test.target, p, labels=LABELS).tolist()
        results[name]["misfiled_caught"] = f"{int((p[misfiled] == test.target.to_numpy()[misfiled]).sum())}/{int(misfiled.sum())}"
        test[f"pred_{name}"] = p
        print(f"\n== {name}\n{classification_report(test.target, p, digits=3, zero_division=0)}")

    meta = {"n_dev": len(dev), "n_test": len(test), "test_class_counts": test.target.value_counts().to_dict(),
            "cost_usd": 0.0, "note": "latency = thời gian predict trên CPU local, chia đều cho số issue"}
    (REP / "results_baseline_rerun.json").write_text(
        json.dumps({"meta": meta, "results": results}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    test[["number", "url", "title", "template_label", "target"] + [f"pred_{n}" for n in preds]].to_csv(
        REP / "baseline_test_predictions_rerun.csv", index=False, encoding="utf-8")

    print("\n| model | dev CV macro-F1 | test macro-F1 | test acc | misfiled caught |")
    print("|---|---|---|---|---|")
    for n, r in results.items():
        print(f"| {n} | {r['dev_cv_macro_f1']} | {r['test_macro_f1']} | {r['test_accuracy']} | {r['misfiled_caught']} |")


if __name__ == "__main__":
    main()

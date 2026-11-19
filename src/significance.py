"""Paired significance check on the test set: LLM vs TF-IDF (and the hybrid policy).

Reads the frozen test prediction CSVs and writes reports/significance.md:
- paired bootstrap 95% CI for macro-F1 differences (same resampled issues for both models),
- exact McNemar test on per-issue correctness,
- how many issues the hybrid policy (TF-IDF first, LLM below the frozen threshold) sends to the LLM.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
N_BOOT = 10_000
SEED = 0


def load(reports_dir: Path = REPORTS) -> pd.DataFrame:
    llm = pd.read_csv(reports_dir / "llm_test_predictions.csv")[["number", "component", "llm_component"]]
    tfidf = pd.read_csv(reports_dir / "component_baseline_test_predictions.csv")[
        ["number", "component", "pred", "pred_probability"]
    ]
    df = llm.merge(tfidf, on="number", suffixes=("", "_tfidf"), validate="one_to_one")
    if len(df) != len(llm) or len(df) != len(tfidf):
        raise ValueError("LLM and TF-IDF test predictions cover different issues")
    if not (df["component"] == df["component_tfidf"]).all():
        raise ValueError("Ground-truth labels differ between prediction files")
    frozen = json.loads((reports_dir / "frozen_test_config.json").read_text(encoding="utf-8"))
    threshold = float(frozen["ensemble"]["threshold"])
    df["llm"] = df["llm_component"].fillna("no_prediction")
    df["tfidf"] = df["pred"]
    df["routed_to_llm"] = df["pred_probability"] < threshold
    df["hybrid"] = np.where(df["routed_to_llm"], df["llm"], df["tfidf"])
    df.attrs["threshold"] = threshold
    return df


def macro_f1(y_true: np.ndarray, y_pred: np.ndarray, labels: list[str]) -> float:
    return float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0))


def paired_bootstrap(df: pd.DataFrame, a: str, b: str, labels: list[str]) -> tuple[float, float, float]:
    y = df["component"].to_numpy()
    pa, pb = df[a].to_numpy(), df[b].to_numpy()
    rng = np.random.default_rng(SEED)
    n = len(df)
    diffs = np.empty(N_BOOT)
    for i in range(N_BOOT):
        idx = rng.integers(0, n, n)
        diffs[i] = macro_f1(y[idx], pa[idx], labels) - macro_f1(y[idx], pb[idx], labels)
    point = macro_f1(y, pa, labels) - macro_f1(y, pb, labels)
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return point, float(lo), float(hi)


def mcnemar_exact(df: pd.DataFrame, a: str, b: str) -> tuple[int, int, float]:
    ca = df[a] == df["component"]
    cb = df[b] == df["component"]
    only_a = int((ca & ~cb).sum())
    only_b = int((~ca & cb).sum())
    k, m = min(only_a, only_b), only_a + only_b
    if m == 0:
        return only_a, only_b, 1.0
    p = sum(math.comb(m, i) for i in range(k + 1)) / 2**m
    return only_a, only_b, min(1.0, 2 * p)


def build_report(df: pd.DataFrame) -> str:
    labels = sorted(df["component"].unique())
    lines = [
        "# Significance check (test set)",
        "",
        f"{len(df)} test issues. Paired bootstrap: {N_BOOT} resamples, seed {SEED}. "
        "McNemar: exact two-sided binomial test on issues where exactly one model is correct.",
        "",
        "| Comparison | Macro-F1 diff | 95% CI | Only A correct | Only B correct | McNemar p |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for a, b, name in (("llm", "tfidf", "LLM − TF-IDF"), ("hybrid", "tfidf", "Hybrid − TF-IDF"),
                       ("llm", "hybrid", "LLM − Hybrid")):
        point, lo, hi = paired_bootstrap(df, a, b, labels)
        only_a, only_b, p = mcnemar_exact(df, a, b)
        lines.append(f"| {name} | {point:+.3f} | [{lo:+.3f}, {hi:+.3f}] | {only_a} | {only_b} | {p:.4f} |")
    routed = int(df["routed_to_llm"].sum())
    lines += [
        "",
        f"Hybrid policy (frozen threshold {df.attrs['threshold']:.2f} on TF-IDF max probability): "
        f"{routed}/{len(df)} issues ({routed / len(df):.1%}) go to the LLM; the rest use TF-IDF only.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    report = build_report(load())
    (REPORTS / "significance.md").write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

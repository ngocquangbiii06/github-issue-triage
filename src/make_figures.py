"""Generate README figures from the local dataset and evaluation reports."""

import argparse
import json
import sys
from pathlib import Path
from textwrap import fill

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from build_dataset import read_snapshot
from label_provenance import FAMILIES, summarize
from taxonomy import GROUP_NAMES


BLUE = "#24618e"
ORANGE = "#b55a24"


def _chart(title, *, width=8, height=4.5):
    figure = Figure(figsize=(width, height), dpi=150, facecolor="white", layout="constrained")
    figure.suptitle(title, x=0.02, ha="left", fontsize=17, fontweight="bold")
    ax = figure.subplots()
    ax.tick_params(labelsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    return figure, ax


def _save(figure, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output)


def _legend(ax, ncols):
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=ncols, frameon=False, fontsize=11)


def plot_component_split(issues, output):
    """Plot issue counts for the taxonomy groups and the multi-component group."""
    groups = [*GROUP_NAMES, "multi"]
    counts = pd.crosstab(issues["component"], issues["split"]).reindex(
        index=groups, columns=["dev", "test"], fill_value=0,
    )
    figure, ax = _chart("Issues by component and split", height=4.9)
    positions = np.arange(len(groups))
    ax.barh(positions - 0.19, counts["dev"], height=0.35, color=BLUE, label="Dev")
    ax.barh(positions + 0.19, counts["test"], height=0.35, color=ORANGE, label="Test")
    ax.set_yticks(positions, [group.replace("_", " ") for group in groups])
    ax.invert_yaxis()
    ax.set_xlabel("Issue count", fontsize=12)
    ax.set_axisbelow(True)
    ax.grid(axis="x", alpha=0.25)
    _legend(ax, 2)
    _save(figure, output)


def plot_label_provenance(summary, output):
    """Plot the final label counts from label_provenance.summarize."""
    figure, ax = _chart("Who applied the current labels?")
    families = [f"{family}:" for family in FAMILIES]
    bottom = np.zeros(len(families))
    for key, label, color in (
        ("final_human", "Human", BLUE),
        ("final_bot", "Bot", ORANGE),
        ("final_unknown", "Unknown", "#aebbc8"),
    ):
        counts = [summary["families"][family][key] for family in FAMILIES]
        ax.bar(families, counts, bottom=bottom, width=0.6, label=label, color=color)
        bottom += counts
    ax.set_ylabel("Label count", fontsize=12)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.25)
    _legend(ax, 3)
    _save(figure, output)


def plot_confusion(report, model, output):
    """Color by share of the actual class and annotate with raw counts."""
    counts = np.asarray(report["confusion_matrix"])
    totals = counts.sum(axis=1, keepdims=True)
    fractions = np.divide(counts, totals, out=np.zeros(counts.shape), where=totals != 0)
    labels = report["labels"]
    columns = report.get("confusion_columns", labels)
    figure, ax = _chart(f"{model} confusion matrix", height=5.6)
    image = ax.imshow(fractions, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    column_labels = [fill(label.replace("_", " "), width=9, break_long_words=False) for label in columns]
    row_labels = [fill(label.replace("_", " "), width=16, break_long_words=False) for label in labels]
    ax.set_xticks(range(len(columns)), column_labels)
    ax.set_yticks(range(len(labels)), row_labels)
    ax.tick_params(axis="both", labelsize=10, length=0)
    ax.tick_params(axis="x", labelsize=9)
    ax.set_xlabel("Predicted component", fontsize=12)
    ax.set_ylabel("Actual component", fontsize=12)
    for (row, col), count in np.ndenumerate(counts):
        color = "white" if fractions[row, col] >= 0.55 else "#17263b"
        ax.text(col, row, str(count), ha="center", va="center", color=color, fontsize=11)
    bar = figure.colorbar(image, ax=ax, pad=0.025, format="{x:.0%}")
    bar.set_label("Share of actual class", fontsize=11)
    _save(figure, output)


def plot_dev_prompt_runs(runs, baseline_f1, output):
    """Plot completed dev-run scores against the TF-IDF dev CV score."""
    labels = []
    multiple_models = len({run.get("model") for run in runs}) > 1
    for run in runs:
        seed = f"seed {run['seed']}" if "seed" in run else "default seed"
        sample = run.get("n_selected", run.get("limit"))
        details = f"{seed}, n={sample}" if sample is not None else seed
        label = f"{run['prompt_version']}\n{details}"
        if multiple_models:
            label += f"\n{run.get('model', '')}"
        labels.append(label)

    figure, ax = _chart("LLM prompt runs on dev", width=max(8, 1.45 * len(runs)))
    positions = np.arange(len(runs))
    bars = ax.bar(positions, [run["macro_f1"] for run in runs], color=BLUE, width=0.62)
    ax.bar_label(bars, fmt="%.3f", padding=4, fontsize=11)
    ax.axhline(baseline_f1, color=ORANGE, linestyle="--", linewidth=2,
               label=f"TF-IDF dev CV ({baseline_f1:.3f})")
    ax.set_xticks(positions, labels)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Macro-F1", fontsize=12)
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.25)
    _legend(ax, 1)
    _save(figure, output)


def _read_report(path):
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    try:
        report = json.loads(text)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(report, dict):
        raise ValueError(f"Expected JSON object in {path.name}.")
    return report


def main(root=None, *, dev_runs_dir=None):
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    reports = root / "reports"
    output = reports / "figures"
    dataset = root / "data/processed/issues.parquet"
    if dataset.is_file():
        issues = pd.read_parquet(dataset, columns=["component", "split"])
        plot_component_split(issues, output / "component_split.png")

    raw = root / "data/raw"
    try:
        snapshot = list(read_snapshot(raw))
    except FileNotFoundError:
        print("Warning: skipping label provenance because the data/raw snapshot is missing files.", file=sys.stderr)
    else:
        issues = [issue for issue, _ in snapshot]
        events = {issue["number"]: history for issue, history in snapshot}
        plot_label_provenance(summarize(issues, events), output / "label_provenance.png")

    baseline = _read_report(reports / "results_component_baseline.json")
    tfidf = baseline.get("results", {}).get("tfidf", {})
    if baseline.get("labels") and tfidf.get("confusion_matrix"):
        plot_confusion({**tfidf, "labels": baseline["labels"]}, "TF-IDF", output / "confusion_tfidf.png")

    llm_figure = output / "confusion_llm.png"
    llm = _read_report(reports / "results_llm_test.json")
    if llm.get("complete") is True and llm.get("labels") and llm.get("confusion_matrix"):
        plot_confusion(llm, "Groq LLM", llm_figure)
    elif llm_figure.is_file():
        llm_figure.unlink()

    baseline_f1 = tfidf.get("dev_cv_macro_f1")
    if baseline_f1 is not None:
        runs_dir = Path(dev_runs_dir) if dev_runs_dir is not None else reports / "llm_dev_runs"
        runs = []
        for path in sorted(runs_dir.glob("*.json")):
            run = _read_report(path)
            if run.get("complete") is True and run.get("prompt_version") and run.get("macro_f1") is not None:
                runs.append(run)
        if runs:
            plot_dev_prompt_runs(runs, baseline_f1, output / "dev_prompt_runs.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev-runs-dir", type=Path, help="Read dev reports from a separate snapshot directory.")
    main(dev_runs_dir=parser.parse_args().dev_runs_dir)

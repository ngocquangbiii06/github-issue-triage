"""Ensure the serving TF-IDF component model artifact exists, building it deterministically from dev data.

Writes to models/tfidf_serving.joblib by default so the frozen benchmark artifact
(models/tfidf_component.joblib) is never overwritten.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import f1_score, make_scorer
from sklearn.model_selection import GridSearchCV, StratifiedKFold

_SRC_DIR = str(Path(__file__).resolve().parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from baseline import make_pipe  # noqa: E402
from taxonomy import GROUP_NAMES  # noqa: E402

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET_PATH = ROOT / "data" / "processed" / "issues.parquet"
DEFAULT_MODEL_PATH = ROOT / "models" / "tfidf_serving.joblib"


def ensure_tfidf_model(
    model_path: Path = DEFAULT_MODEL_PATH,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    *,
    force: bool = False,
) -> Path | None:
    """Build and atomically save the deterministic serving TF-IDF model if missing."""
    model_path = Path(model_path)
    dataset_path = Path(dataset_path)
    if model_path.is_file() and not force:
        return model_path
    if not dataset_path.is_file():
        logger.warning("Dataset parquet not found at %s; skipping TF-IDF model build.", dataset_path)
        return None

    dataset = pd.read_parquet(dataset_path)
    dataset = dataset[dataset.component.isin(GROUP_NAMES)]
    dev = dataset[dataset.split == "dev"]
    if dev.empty:
        raise ValueError("The dev split has no single-component issues")

    cv = StratifiedKFold(5, shuffle=True, random_state=42)
    macro_f1 = make_scorer(f1_score, labels=GROUP_NAMES, average="macro", zero_division=0)
    grid = GridSearchCV(
        make_pipe().set_params(tfidf__max_df=1.0),
        {"clf__C": [0.3, 1, 3, 10]},
        scoring=macro_f1,
        cv=cv,
        error_score="raise",
    )
    grid.fit(dev.text_component, dev.component)

    model_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=model_path.parent, suffix=".joblib.tmp", delete=False
        ) as handle:
            tmp_path = Path(handle.name)
        joblib.dump(grid.best_estimator_, tmp_path)
        os.replace(tmp_path, model_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            with suppress(OSError):
                tmp_path.unlink(missing_ok=True)
    return model_path


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--dataset-path", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    built = ensure_tfidf_model(
        model_path=args.model_path,
        dataset_path=args.dataset_path,
        force=args.force,
    )
    if built is None:
        raise SystemExit(f"TF-IDF model could not be built: dataset not found at {args.dataset_path}")
    print(f"TF-IDF model ready at {built}")
    return built


if __name__ == "__main__":
    main()

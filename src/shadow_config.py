"""Settings for shadow predictions, independent of the evaluation defaults."""

import json
import logging
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENSEMBLE_PATH = ROOT / "reports" / "results_ensemble.json"
logger = logging.getLogger(__name__)


def load_tfidf_threshold(path: Path = ENSEMBLE_PATH) -> float:
    """Read the threshold selected for the hybrid policy on dev."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        threshold = report["dev"]["tfidf_threshold"]["threshold"]
        if type(threshold) not in (int, float) or not 0 <= threshold <= 1:
            raise ValueError("threshold must be a number between 0 and 1")
        return float(threshold)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Cannot read the dev TF-IDF threshold from %s (%s); using 0.5", path, exc)
        return 0.5


SHADOW_LLM_POLICY = os.getenv("SHADOW_LLM_POLICY") or "hybrid"
if SHADOW_LLM_POLICY not in {"hybrid", "llm_all", "off"}:
    raise ValueError("SHADOW_LLM_POLICY must be hybrid, llm_all, or off")

SHADOW_TFIDF_THRESHOLD = load_tfidf_threshold()
SHADOW_PROMPT_PATH = ROOT / (os.getenv("SHADOW_PROMPT_PATH") or "prompts/component_v2.md")
SHADOW_MAX_PREDICT = int(os.getenv("SHADOW_MAX_PREDICT") or "20")
if SHADOW_MAX_PREDICT < 0:
    raise ValueError("SHADOW_MAX_PREDICT must be nonnegative")
SHADOW_MAX_PREDICT_CAP = int(os.getenv("SHADOW_MAX_PREDICT_CAP") or "50")
if SHADOW_MAX_PREDICT_CAP < 0:
    raise ValueError("SHADOW_MAX_PREDICT_CAP must be nonnegative")

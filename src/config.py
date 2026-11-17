"""Shared classifier configuration; area taxonomy is provisional."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# TODO: chốt sau task 01
AREAS = ['area:frontend', 'area:server', 'area:layout', 'area:widgets', 'area:styling']
AREA_DESCRIPTIONS = {
    "area:frontend": "Browser UI, rendering and client interaction outside the areas below.",
    "area:server": "Python backend, sessions, execution, connections and server lifecycle.",
    "area:layout": "Page structure, columns, containers, sizing and element placement.",
    "area:widgets": "Input controls, widget values, state and callbacks.",
    "area:styling": "Themes, colors, fonts, CSS and visual appearance.",
}

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-20b"
PROMPT_PATH = ROOT / "prompts" / "area_v1.md"
CACHE_DIR = ROOT / "data" / "cache" / "llm"
CONFIDENCE_THRESHOLD = 0.6
MAX_INPUT_CHARS = 1500
MAX_COMPLETION_TOKENS = 300
MAX_RETRIES = 2
REQUEST_TIMEOUT = 30
QUOTA_RETRY_AFTER_SECONDS = 120
# Choose json_object explicitly for models without strict schema support.
RESPONSE_FORMAT = "json_schema"
# Set to None for models that reject reasoning_effort.
REASONING_EFFORT = "low"

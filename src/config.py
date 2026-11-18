"""Shared classifier and component taxonomy configuration."""
from pathlib import Path

from taxonomy import GROUP_DESCRIPTIONS, GROUP_NAMES

ROOT = Path(__file__).resolve().parents[1]

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-20b"
PROMPT_PATH = ROOT / "prompts" / "component_v1.md"
CACHE_DIR = ROOT / "data" / "cache" / "llm"
CONFIDENCE_THRESHOLD = 0.6
MAX_INPUT_CHARS = 1500
MAX_COMPLETION_TOKENS = 300
MAX_RETRIES = 2
MAX_RATE_LIMIT_RETRIES = 3
REQUEST_TIMEOUT = 30
QUOTA_RETRY_AFTER_SECONDS = 120
# Choose json_object explicitly for models without strict schema support.
RESPONSE_FORMAT = "json_schema"
# Set to None for models that reject reasoning_effort.
REASONING_EFFORT = "low"

# USD per million tokens. Source: Groq models page, read 2026-11-17.
PRICE_PER_1M = {"openai/gpt-oss-20b": {"input": 0.075, "output": 0.30}}

"""Groq issue triage with local JSON Schema validation and bounded retries.

Usage from Python with src on the import path::

    result = LLMClassifier().classify({
        "number": 123, "title": "...", "body": "...", "template_label": "bug",
    })

Text is selected from text_component, text_clean, then title and body.
is_misfiled is None when the original form is unknown. Cache hits report zero
new usage; calls describes only HTTP attempts made by this invocation.
Only successful predictions are cached.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import random
import tempfile
import time
from contextlib import suppress
from email.utils import parsedate_to_datetime
from pathlib import Path

import fastjsonschema
import requests
from dotenv import load_dotenv

import config

logger = logging.getLogger(__name__)


class MissingAPIKey(ValueError):
    """GROQ_API_KEY must be configured before making predictions."""


class QuotaExhausted(RuntimeError):
    """Stop the caller's run instead of waiting for a daily quota reset."""


def _schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "component": {"type": "string", "enum": list(config.GROUP_NAMES)},
            "form_type_guess": {"type": "string", "enum": ["bug", "enhancement"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "reason": {"type": "string", "maxLength": 200},
        },
        "required": ["component", "form_type_guess", "confidence", "reason"],
        "additionalProperties": False,
    }


def _retry_after(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (ValueError, TypeError, OverflowError):
            return None
    return max(0.0, seconds) if math.isfinite(seconds) else None


class LLMClassifier:
    def __init__(
        self, model: str | None = None, prompt_path: str | Path | None = None,
        cache_dir: str | Path | None = None,
    ):
        load_dotenv()
        self._api_key = os.getenv("GROQ_API_KEY")
        if not self._api_key or not self._api_key.strip():
            raise MissingAPIKey("Missing GROQ_API_KEY; configure it before using Groq.")
        self.model = model or config.DEFAULT_MODEL
        self.cache_dir = Path(cache_dir) if cache_dir is not None else config.CACHE_DIR
        path = Path(prompt_path) if prompt_path is not None else config.PROMPT_PATH
        self.prompt_version = path.stem
        self.schema = _schema()
        self._validate_schema = fastjsonschema.compile(self.schema)
        self._schema_text = json.dumps(self.schema, ensure_ascii=False)
        self.prompt = path.read_text(encoding="utf-8").format(
            components=", ".join(config.GROUP_NAMES),
            component_descriptions="\n".join(
                f"{group}: {config.GROUP_DESCRIPTIONS[group]}" for group in config.GROUP_NAMES),
            schema=self._schema_text,
        )
        self.prompt_hash = hashlib.sha256(self.prompt.encode()).hexdigest()

    def _validate(self, value: object) -> dict:
        self._validate_schema(value)
        # JSON Schema validators can accept NaN because ordered comparisons fail.
        if not math.isfinite(value["confidence"]):
            raise ValueError("Nonfinite confidence")
        return value

    def _cache_path(self, number: int) -> Path:
        key = json.dumps([number, self.prompt_hash, self.model])
        return self.cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def _read_cache(self, path: Path, input_hash: str) -> dict | None:
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            if cached["input_hash"] != input_hash:
                return None
            return self._validate(cached["prediction"])
        except (OSError, ValueError, KeyError, TypeError, fastjsonschema.JsonSchemaException):
            return None

    def _write_cache(self, path: Path, input_hash: str, prediction: dict) -> None:
        temporary = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False,
            ) as handle:
                temporary = Path(handle.name)
                json.dump({"input_hash": input_hash, "prediction": prediction},
                          handle, ensure_ascii=False, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except OSError:
            # A cache failure should not discard a valid paid-for prediction.
            logger.warning("LLM cache write failed")
        finally:
            if temporary is not None:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)

    def _result(
        self, issue: dict, prediction: dict | None, calls: list[dict], *,
        cache_hit: bool = False, error: str | None = None,
    ) -> dict:
        original_type = issue.get("template_label")
        if original_type not in ("bug", "enhancement"):
            original_type = {"bug_form": "bug", "feature_form": "enhancement"}.get(issue.get("form"))
        result = {
            "number": issue["number"], "status": "ok" if prediction else "error",
            "component": None, "form_type_guess": None, "confidence": 0.0,
            "reason": "Classification failed; human review required.",
            **(prediction or {}),
            "is_misfiled": (prediction["form_type_guess"] != original_type
                           if prediction and original_type else None),
            "needs_human": prediction is None or prediction["confidence"] < config.CONFIDENCE_THRESHOLD,
            "prompt_version": self.prompt_version, "prompt_hash": self.prompt_hash,
            "model": self.model, "cache_hit": cache_hit,
            "latency_ms": sum(call["latency_ms"] for call in calls),
            "prompt_tokens": sum(call["prompt_tokens"] or 0 for call in calls),
            "completion_tokens": sum(call["completion_tokens"] or 0 for call in calls),
            "retries": max(0, len(calls) - 1), "calls": calls,
        }
        if error:
            result["error"] = error
        return result

    def classify(self, issue: dict) -> dict:
        """Classify one issue; raises MissingAPIKey or QuotaExhausted to stop a run."""
        number = issue.get("number")
        if type(number) is not int or number <= 0:
            raise ValueError("Issue number must be a positive integer.")
        text = issue.get("text_component")
        if text is None:
            text = issue.get("text_clean")
        if text is None:
            text = f"{issue.get('title') or ''}\n\n{issue.get('body') or ''}"
        text = text[:config.MAX_INPUT_CHARS]
        input_hash = hashlib.sha256(text.encode()).hexdigest()
        path = self._cache_path(number)
        cached = self._read_cache(path, input_hash)
        if cached is not None:
            return self._result(issue, cached, [], cache_hit=True)
        messages = [{"role": "system", "content": self.prompt},
                    {"role": "user", "content": text}]
        response_format = {"type": config.RESPONSE_FORMAT}
        if config.RESPONSE_FORMAT == "json_schema":
            response_format["json_schema"] = {
                "name": "triage", "strict": True, "schema": self.schema,
            }
        elif config.RESPONSE_FORMAT != "json_object":
            raise ValueError("RESPONSE_FORMAT must be json_schema or json_object.")
        calls = []
        error = "invalid_response"
        for attempt in range(config.MAX_RETRIES + 1):
            payload = {
                "model": self.model, "messages": list(messages),
                "response_format": response_format,
                "max_completion_tokens": config.MAX_COMPLETION_TOKENS,
            }
            if config.REASONING_EFFORT is not None:
                payload["reasoning_effort"] = config.REASONING_EFFORT
            started = time.perf_counter()
            response = None
            envelope = None
            record = {"retry": attempt, "http_status": None,
                      "prompt_tokens": None, "completion_tokens": None}
            try:
                response = requests.post(
                    config.GROQ_ENDPOINT, json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    timeout=config.REQUEST_TIMEOUT,
                )
                record["http_status"] = response.status_code
                try:
                    envelope = response.json()
                    usage = envelope.get("usage", {}) if isinstance(envelope, dict) else {}
                    for field in ("prompt_tokens", "completion_tokens"):
                        count = usage.get(field) if isinstance(usage, dict) else None
                        if type(count) is int and count >= 0:
                            record[field] = count
                except ValueError:
                    pass
            except requests.RequestException:
                error = "transport_error"
            finally:
                record["latency_ms"] = (time.perf_counter() - started) * 1000
                calls.append(record)
                logger.info("LLM call number=%s model=%s metrics=%s", number, self.model, record)

            delay = None
            if response is None:
                pass  # Transport failure: retry with backoff.
            elif response.status_code == 429:
                error = "rate_limited"
                delay = _retry_after(response.headers.get("Retry-After"))
                if delay is not None and delay > config.QUOTA_RETRY_AFTER_SECONDS:
                    raise QuotaExhausted("Groq quota exhausted; stop this run.")
            elif 500 <= response.status_code <= 599:
                error = "server_error"
            elif not 200 <= response.status_code <= 299:
                error = f"http_{response.status_code}"
                break
            else:
                try:
                    content = envelope["choices"][0]["message"]["content"]
                    prediction = self._validate(json.loads(content))
                except (ValueError, KeyError, IndexError, TypeError, fastjsonschema.JsonSchemaException):
                    error = "invalid_response"
                    # Never echo the invalid content: it may contain instructions or secrets.
                    messages = [*messages[:2], {"role": "user", "content":
                        "Return valid JSON only. Required schema: " + self._schema_text}]
                    if attempt < config.MAX_RETRIES:
                        continue
                    break
                self._write_cache(path, input_hash, prediction)
                return self._result(issue, prediction, calls)
            if attempt < config.MAX_RETRIES:
                if delay is None:
                    delay = 2 ** attempt + random.uniform(0, 1)
                time.sleep(delay)
        return self._result(issue, None, calls, error=error)

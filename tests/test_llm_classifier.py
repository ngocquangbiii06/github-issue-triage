import hashlib
import json
import logging
from datetime import datetime, timezone
from email.utils import format_datetime
from unittest.mock import Mock

import pytest
import requests

import config
import llm_classifier as llm


def prediction(**changes):
    return {
        "component": config.GROUP_NAMES[0], "form_type_guess": "bug",
        "confidence": 0.9, "reason": "Existing behavior fails.", **changes,
    }


def response(content=None, *, status=200, headers=None, usage=None):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers or {})
    payload = {"choices": [{"message": {"content": content}}],
               "usage": usage or {"prompt_tokens": 42, "completion_tokens": 17}}
    result._content = json.dumps(payload).encode()
    return result


def success(**changes):
    return response(json.dumps(prediction(**changes)))


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    # Không đọc .env thật hoặc dùng API key thật trong test.
    monkeypatch.setattr(llm, "load_dotenv", Mock())
    monkeypatch.setenv("GROQ_API_KEY", "offline-test-key")
    monkeypatch.setattr(llm.time, "sleep", Mock())


@pytest.fixture
def issue():
    return {"number": 7, "title": "App fails", "body": "Details",
            "template_label": "enhancement"}


def client(monkeypatch, tmp_path, responses, **options):
    post = Mock(side_effect=responses)
    monkeypatch.setattr(llm.requests, "post", post)
    return llm.LLMClassifier(cache_dir=tmp_path / "cache", **options), post


def test_valid_output_and_strict_request(monkeypatch, tmp_path, issue, caplog):
    classifier, post = client(monkeypatch, tmp_path, [success()])
    monkeypatch.setattr(llm.time, "perf_counter", Mock(side_effect=[10, 10.125]))
    with caplog.at_level(logging.INFO, logger=llm.__name__):
        result = classifier.classify(issue)
    assert result["status"] == "ok"
    assert {key: result[key] for key in prediction()} == prediction()
    assert result["is_misfiled"] is True
    assert result["needs_human"] is False
    assert result["retries"] == 0
    assert result["prompt_tokens"] == 42
    assert result["completion_tokens"] == 17
    assert result["latency_ms"] == pytest.approx(125)
    assert result["calls"][0]["latency_ms"] == pytest.approx(125)
    assert result["calls"][0]["retry"] == 0
    assert "prompt_tokens" in caplog.text
    assert "offline-test-key" not in caplog.text
    call = post.call_args
    assert call.args == ("https://api.groq.com/openai/v1/chat/completions",)
    assert call.kwargs["timeout"] > 0
    payload = call.kwargs["json"]
    assert payload["model"] == "openai/gpt-oss-20b"
    assert payload["max_completion_tokens"] == 300
    assert payload["reasoning_effort"] == "low"
    schema_format = payload["response_format"]
    assert schema_format["type"] == "json_schema"
    assert schema_format["json_schema"]["strict"] is True
    schema = schema_format["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(prediction())
    assert schema["properties"]["component"]["enum"] == config.GROUP_NAMES
    assert result["prompt_version"] == "component_v1"
    system = payload["messages"][0]["content"]
    assert result["prompt_hash"] == hashlib.sha256(system.encode()).hexdigest()


@pytest.mark.parametrize("changes", [
    {"component": "unknown"}, {"component": "other"}, {"confidence": -0.1}, {"confidence": 1.1},
    {"confidence": True}, {"confidence": "0.9"}, {"confidence": float("nan")},
    {"confidence": float("inf")}, {"reason": "x" * 201},
    {"form_type_guess": "question"}, {"extra": "not permitted"},
])
def test_invalid_schema_retries_then_returns_error(monkeypatch, tmp_path, issue, changes):
    classifier, post = client(monkeypatch, tmp_path, [success(**changes)] * 3)
    result = classifier.classify(issue)
    assert result["status"] == "error"
    assert result["needs_human"] is True
    assert result["component"] is None
    assert result["is_misfiled"] is None
    assert result["retries"] == 2
    assert post.call_count == 3
    assert not list((tmp_path / "cache").glob("*.json"))
    reminder = post.call_args.kwargs["json"]["messages"][-1]["content"]
    assert '"additionalProperties": false' in reminder


@pytest.mark.parametrize("bad", ["{broken", "{}", "[]", "null"])
def test_bad_json_then_success(monkeypatch, tmp_path, issue, bad):
    classifier, post = client(monkeypatch, tmp_path, [response(bad), success()])
    result = classifier.classify(issue)
    assert result["status"] == "ok"
    assert result["retries"] == 1
    assert len(result["calls"]) == 2
    assert result["prompt_tokens"] == 84
    assert result["completion_tokens"] == 34
    assert post.call_count == 2


@pytest.mark.parametrize("confidence,needs_human", [(0.59, True), (0.6, False)])
def test_confidence_threshold(monkeypatch, tmp_path, issue, confidence, needs_human):
    classifier, _ = client(monkeypatch, tmp_path, [success(confidence=confidence)])
    assert classifier.classify(issue)["needs_human"] is needs_human


@pytest.mark.parametrize("label,form,expected", [
    ("bug", None, False), (None, "feature_form", True),
    (None, "bug_form", False), (None, "other", None),
])
def test_misfiled_uses_original_form(monkeypatch, tmp_path, issue, label, form, expected):
    classifier, _ = client(monkeypatch, tmp_path, [success()])
    issue.update(template_label=label, form=form)
    assert classifier.classify(issue)["is_misfiled"] is expected


def test_429_uses_retry_after(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [
        response(status=429, headers={"Retry-After": "7.5"}), success()])
    result = classifier.classify(issue)
    assert result["retries"] == 0
    assert [call["retry"] for call in result["calls"]] == [0, 0]
    llm.time.sleep.assert_called_once_with(7.5)
    assert post.call_count == 2


@pytest.mark.parametrize(("reset", "seconds"), [("2.332s", 2.332), ("1m26.4s", 86.4)])
def test_token_budget_waits_before_next_uncached_request(monkeypatch, tmp_path, issue, reset, seconds):
    headers = {"X-RateLimit-Remaining-Tokens": "1", "X-RateLimit-Reset-Tokens": reset,
               "X-RateLimit-Limit-Tokens": "8000", "Authorization": "do-not-record"}
    classifier, post = client(monkeypatch, tmp_path, [
        response(json.dumps(prediction()), headers=headers), success()])
    monkeypatch.setattr(llm.time, "monotonic", lambda: 100.0)
    result = classifier.classify(issue)
    assert result["rate_limit_headers"] == {
        "x-ratelimit-remaining-tokens": "1", "x-ratelimit-reset-tokens": reset,
        "x-ratelimit-limit-tokens": "8000",
    }
    assert classifier.classify(issue)["rate_limit_headers"] is None
    llm.time.sleep.assert_not_called()
    classifier.classify({**issue, "number": 8})
    llm.time.sleep.assert_called_once()
    assert llm.time.sleep.call_args.args[0] == pytest.approx(seconds)
    assert post.call_count == 2


def test_short_rate_limit_retry_preserves_json_retry_budget(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [
        response("broken JSON"), response(status=429, headers={"Retry-After": "1"}),
        response("broken JSON"), success(),
    ])
    result = classifier.classify(issue)
    assert result["status"] == "ok"
    assert result["retries"] == 2
    assert post.call_count == 4


def test_daily_quota_detected_from_request_budget(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [
        response(status=429, headers={"Retry-After": "2", "X-RateLimit-Remaining-Requests": "0"}),
    ])
    with pytest.raises(llm.QuotaExhausted) as exc:
        classifier.classify(issue)
    assert exc.value.rate_limit_headers == {"x-ratelimit-remaining-requests": "0"}
    assert exc.value.calls[-1]["http_status"] == 429
    assert post.call_count == 1
    llm.time.sleep.assert_not_called()


def test_429_http_date(monkeypatch, tmp_path, issue):
    monkeypatch.setattr(llm.time, "time", lambda: 1_000)
    retry_date = format_datetime(datetime.fromtimestamp(1_009, timezone.utc), usegmt=True)
    classifier, _ = client(monkeypatch, tmp_path, [
        response(status=429, headers={"Retry-After": retry_date}), success()])
    assert classifier.classify(issue)["status"] == "ok"
    llm.time.sleep.assert_called_once_with(9)


def test_daily_quota_raises_without_sleep(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [
        response(status=429, headers={"Retry-After": "121"})])
    with pytest.raises(llm.QuotaExhausted, match="quota"):
        classifier.classify(issue)
    assert post.call_count == 1
    llm.time.sleep.assert_not_called()


@pytest.mark.parametrize("failure", [
    response(status=503), requests.Timeout("secret-response"),
])
def test_transient_failures_backoff_and_stop(monkeypatch, tmp_path, issue, failure):
    classifier, post = client(monkeypatch, tmp_path, [failure] * 3)
    monkeypatch.setattr(llm.random, "uniform", lambda a, b: 0.25)
    result = classifier.classify(issue)
    assert result["status"] == "error"
    assert result["needs_human"] is True
    assert result["retries"] == 2
    assert len(result["calls"]) == 3
    assert [c.args[0] for c in llm.time.sleep.call_args_list] == [1.25, 2.25]
    assert post.call_count == 3
    assert "secret-response" not in json.dumps(result)


@pytest.mark.parametrize("headers", [{}, {"Retry-After": "invalid"}, {"Retry-After": "NaN"}])
def test_persistent_429_without_usable_retry_after_pauses(monkeypatch, tmp_path, issue, headers):
    classifier, post = client(monkeypatch, tmp_path, [response(status=429, headers=headers)] * 3)
    monkeypatch.setattr(llm.random, "uniform", lambda a, b: 0.25)
    with pytest.raises(llm.QuotaExhausted) as exc:
        classifier.classify(issue)
    assert len(exc.value.calls) == post.call_count == 3
    assert [call.args[0] for call in llm.time.sleep.call_args_list] == [1.25, 2.25]


def test_permanent_http_error_is_sanitized(monkeypatch, tmp_path, issue, caplog):
    classifier, post = client(monkeypatch, tmp_path, [
        response("offline-test-key", status=401)])
    result = classifier.classify(issue)
    assert result["status"] == "error"
    assert post.call_count == 1
    assert "offline-test-key" not in json.dumps(result) + caplog.text
    llm.time.sleep.assert_not_called()


def test_missing_key_is_clear_and_does_not_load_real_env(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.setenv("UNRELATED_SECRET", "do-not-disclose")
    with pytest.raises(llm.MissingAPIKey, match="GROQ_API_KEY") as error:
        llm.LLMClassifier(cache_dir=tmp_path)
    assert "do-not-disclose" not in str(error.value)
    llm.load_dotenv.assert_called_once_with()


def test_input_is_bounded_and_excludes_labels(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [success()])
    issue.update(title="x" * 1700, body="private-tail", labels=["area:leak"])
    classifier.classify(issue)
    content = post.call_args.kwargs["json"]["messages"][1]["content"]
    assert len(content) == 1500
    assert "private-tail" not in content
    assert "area:leak" not in content


def test_clean_text_and_nullable_body(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [success(), success(), success()])
    issue.update(text_component="Component issue content", text_clean="Clean issue content", body=None)
    classifier.classify(issue)
    assert post.call_args.kwargs["json"]["messages"][1]["content"] == "Component issue content"
    issue["text_component"] = None
    classifier.classify(issue)
    assert post.call_args.kwargs["json"]["messages"][1]["content"] == "Clean issue content"
    issue.pop("text_clean")
    issue["number"] = 8
    classifier.classify(issue)
    assert "None" not in post.call_args.kwargs["json"]["messages"][1]["content"]


def test_config_drives_schema_prompt_and_validation(monkeypatch, tmp_path, issue):
    monkeypatch.setattr(config, "GROUP_NAMES", ["temporary"])
    monkeypatch.setattr(config, "GROUP_DESCRIPTIONS", {"temporary": "Temporary subsystem."})
    classifier, post = client(monkeypatch, tmp_path, [success(component="temporary")])
    result = classifier.classify(issue)
    assert result["component"] == "temporary"
    payload = post.call_args.kwargs["json"]
    assert payload["response_format"]["json_schema"]["schema"]["properties"]["component"]["enum"] == [
        "temporary"]
    assert "temporary: Temporary subsystem." in payload["messages"][0]["content"]
    assert "data_display" not in payload["messages"][0]["content"]


def test_model_override_and_json_object_config(monkeypatch, tmp_path, issue):
    monkeypatch.setattr(config, "RESPONSE_FORMAT", "json_object")
    monkeypatch.setattr(config, "REASONING_EFFORT", None)
    classifier, post = client(monkeypatch, tmp_path, [success()], model="different-model")
    assert classifier.classify(issue)["model"] == "different-model"
    payload = post.call_args.kwargs["json"]
    assert payload["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in payload
    assert "JSON" in payload["messages"][0]["content"]


def test_cache_hit_no_http_and_recomputes_review_fields(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [success(confidence=0.7)])
    first = classifier.classify(issue)
    assert first["cache_hit"] is False
    assert first["is_misfiled"] is True
    monkeypatch.setattr(config, "CONFIDENCE_THRESHOLD", 0.8)
    second_client = llm.LLMClassifier(cache_dir=tmp_path / "cache")
    issue["template_label"] = "bug"
    cached = second_client.classify(issue)
    assert cached["cache_hit"] is True
    assert cached["needs_human"] is True
    assert cached["is_misfiled"] is False
    assert post.call_count == 1
    assert cached["calls"] == []
    assert cached["prompt_tokens"] == cached["completion_tokens"] == 0
    assert cached["latency_ms"] == 0
    saved = "".join(path.read_text() for path in (tmp_path / "cache").glob("*.json"))
    assert "offline-test-key" not in saved


@pytest.mark.parametrize("change", ["number", "model", "prompt", "description", "text"])
def test_cache_invalidation(monkeypatch, tmp_path, issue, change):
    classifier, post = client(monkeypatch, tmp_path, [success(), success()])
    first = classifier.classify(issue)
    options = {}
    if change == "number":
        issue["number"] += 1
    elif change == "model":
        options["model"] = "new-model"
    elif change == "text":
        issue["title"] = "Edited title"
    elif change == "description":
        monkeypatch.setattr(config, "GROUP_DESCRIPTIONS", {
            **config.GROUP_DESCRIPTIONS, config.GROUP_NAMES[0]: "Changed description."})
    else:
        prompt_path = tmp_path / "component_v2.md"
        prompt_path.write_text(config.PROMPT_PATH.read_text(encoding="utf-8") + "\nNew guidance.", encoding="utf-8")
        options["prompt_path"] = prompt_path
    second = llm.LLMClassifier(cache_dir=tmp_path / "cache", **options).classify(issue)
    assert second["cache_hit"] is False
    assert post.call_count == 2
    if change in ("prompt", "description"):
        assert second["prompt_hash"] != first["prompt_hash"]


def test_corrupt_cache_is_ignored(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [success(), success()])
    classifier.classify(issue)
    for path in (tmp_path / "cache").glob("*.json"):
        path.write_text("{broken", encoding="utf-8")
    assert classifier.classify(issue)["status"] == "ok"
    assert post.call_count == 2


def test_failed_result_is_not_cached(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [response("bad")] * 3 + [success()])
    assert classifier.classify(issue)["status"] == "error"
    assert classifier.classify(issue)["status"] == "ok"
    assert post.call_count == 4


def test_cache_cleanup_failure_preserves_prediction(monkeypatch, tmp_path, issue):
    classifier, _ = client(monkeypatch, tmp_path, [success()])
    with monkeypatch.context() as scoped:
        scoped.setattr(llm.os, "replace", Mock(side_effect=PermissionError("locked")))
        scoped.setattr(llm.Path, "unlink", Mock(side_effect=PermissionError("locked")))
        result = classifier.classify(issue)
    assert result["status"] == "ok"
    assert result["needs_human"] is False


def test_cache_schema_is_validated(monkeypatch, tmp_path, issue):
    classifier, post = client(monkeypatch, tmp_path, [success(), success()])
    classifier.classify(issue)
    for path in (tmp_path / "cache").glob("*.json"):
        cached = json.loads(path.read_text())
        cached["prediction"]["confidence"] = "invalid"
        path.write_text(json.dumps(cached), encoding="utf-8")
    result = classifier.classify(issue)
    assert result["status"] == "ok"
    assert result["cache_hit"] is False
    assert post.call_count == 2


def test_json_object_mode_still_validates_locally(monkeypatch, tmp_path, issue):
    monkeypatch.setattr(config, "RESPONSE_FORMAT", "json_object")
    classifier, post = client(monkeypatch, tmp_path, [success(component="outside")] * 3)
    assert classifier.classify(issue)["status"] == "error"
    assert post.call_count == 3


@pytest.mark.parametrize("payload", [None, {}, {"choices": []}, {"choices": [{"message": {"content": None}}]}])
def test_malformed_api_envelope_retries(monkeypatch, tmp_path, issue, payload):
    broken = response()
    broken._content = json.dumps(payload).encode()
    classifier, _ = client(monkeypatch, tmp_path, [broken, success()])
    result = classifier.classify(issue)
    assert result["status"] == "ok"
    assert result["retries"] == 1
    assert result["calls"][0]["prompt_tokens"] is None


def test_default_cache_is_configured(monkeypatch, tmp_path, issue):
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "default-cache")
    post = Mock(return_value=success(confidence=1.0))
    monkeypatch.setattr(llm.requests, "post", post)
    result = llm.LLMClassifier().classify(issue)
    assert result["component"] == config.GROUP_NAMES[0]
    assert list((tmp_path / "default-cache").glob("*.json"))


@pytest.mark.parametrize("number", [None, 0, -1, True, "../bad"])
def test_invalid_number_rejected_before_http(monkeypatch, tmp_path, issue, number):
    classifier, post = client(monkeypatch, tmp_path, [])
    issue["number"] = number
    with pytest.raises(ValueError, match="number"):
        classifier.classify(issue)
    post.assert_not_called()

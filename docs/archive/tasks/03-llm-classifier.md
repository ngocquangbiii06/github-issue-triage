# Task 03 — LLM classifier (Groq free tier)

## Mục tiêu
Module `src/llm_classifier.py` phân loại 1 issue → `{area, is_misfiled, confidence, reason}` bằng Groq, output hợp lệ theo JSON schema, chịu lỗi tốt, không chắc thì đẩy sang người duyệt.

## Yêu cầu
- Gọi Groq qua HTTP (`requests`) tới endpoint OpenAI-compatible `https://api.groq.com/openai/v1/chat/completions` (không cần SDK). Key: `os.getenv("GROQ_API_KEY")` sau `load_dotenv()`. Thiếu key → báo lỗi rõ ràng, không in gì về key.
- Model mặc định đặt trong config (`src/config.py`): `openai/gpt-oss-20b` (production, hỗ trợ `json_schema` strict theo docs Groq đọc ngày 2026-11-17). Cho phép đổi bằng tham số (vd. `openai/gpt-oss-120b`).
- Quota free tier có thể chỉ ~200K token/ngày/model → giữ prompt ngắn: cắt input issue ≤ 1.500 ký tự, định nghĩa area ngắn gọn, `max_completion_tokens` nhỏ (vd. 300; gpt-oss có reasoning → đặt `reasoning_effort="low"` nếu API chấp nhận, cho phép tắt qua config). Khi nhận 429 kiểu hết quota ngày (retry-after rất lớn, > 120s) → dừng hẳn với lỗi `QuotaExhausted` thay vì ngủ chờ.
- Prompt nằm trong `prompts/area_v1.md` (system + hướng dẫn + định nghĩa từng area lấy từ AREAS, + few-shot tuỳ chọn). Prompt có version; kết quả ghi kèm `prompt_version` và hash.
- Output JSON schema (Pydantic hoặc jsonschema): `area` ∈ AREAS ∪ {"other"}, `form_type_guess` ∈ {"bug","enhancement"}, `confidence` ∈ [0,1], `reason` (≤ 200 ký tự). Dùng `response_format={"type":"json_schema","json_schema":{"name":"triage","strict":true,"schema":...}}` (mọi field required, `additionalProperties:false`); config có tuỳ chọn fallback `json_object` cho model không hỗ trợ. Vẫn phải validate phía client.
- Retry: JSON sai/thiếu field → retry tối đa 2 lần (nhắc lại schema). HTTP 429 → đọc `retry-after` header nếu có, nếu không thì exponential backoff + jitter. 5xx → backoff. Hết retry → trả `status="error"`.
- `needs_human = True` khi confidence < ngưỡng (config, mặc định 0.6) hoặc status error.
- Cache: kết quả theo khoá (issue number, prompt hash, model) ở `data/cache/llm/` (gitignore) để chạy lại không tốn quota.
- Ghi lại mỗi lần gọi: latency (ms), prompt/completion tokens (từ field `usage` của response), số lần retry.
- Thêm `data/cache/` vào `.gitignore`.

## Tests (`tests/test_llm_classifier.py`, mock HTTP, không mạng) PHẢI PASS
- JSON hợp lệ → parse đúng; area ngoài danh sách → retry rồi lỗi.
- JSON hỏng lần 1, đúng lần 2 → thành công, retries=1.
- 429 với retry-after → sleep đúng (mock sleep).
- confidence thấp → needs_human.
- Cache hit → không gọi HTTP.
- Thiếu GROQ_API_KEY → exception rõ ràng, message không chứa giá trị nào của env.
```
uv run pytest tests -q
```

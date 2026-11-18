FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY src/ ./src/

ENV PATH="/app/.venv/bin:${PATH}"
CMD ["uvicorn", "predictor_api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]

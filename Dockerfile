FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY prompts/ ./prompts/
COPY data/processed/ ./data/processed/
COPY reports/results_ensemble.json ./reports/results_ensemble.json

ENV PATH="/app/.venv/bin:${PATH}"
# Build the TF-IDF model into the image so a fresh clone needs no host models/ directory.
RUN python src/ensure_tfidf_model.py
CMD ["uvicorn", "predictor_api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]

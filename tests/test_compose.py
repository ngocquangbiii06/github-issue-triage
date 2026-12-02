import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def _services():
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]


def _lines(name):
    return (ROOT / name).read_text(encoding="utf-8").splitlines()


def _volume_target(volume: str | dict) -> str:
    """Return the normalized container target path for a short- or long-form Compose volume mount."""
    if isinstance(volume, dict):
        return str(volume["target"]).rstrip("/") or "/"
    spec = str(volume)
    # Strip a Windows drive prefix on the host source (e.g. C:\path:/app/models:ro) before splitting on ":".
    if len(spec) >= 3 and spec[0].isalpha() and spec[1] == ":" and spec[2] in ("/", "\\"):
        parts = spec[2:].split(":")
        target = parts[1] if len(parts) >= 2 else spec
    else:
        parts = spec.split(":")
        target = parts[0] if len(parts) == 1 else parts[1]
    return target.rstrip("/") or "/"


def test_compose_services_and_configuration():
    services = _services()
    assert set(services) == {"postgres", "n8n", "predictor"}
    assert services["postgres"]["image"] == "postgres:16"
    assert services["postgres"]["healthcheck"]["test"]
    assert "./pg_data:/var/lib/postgresql/data" in services["postgres"]["volumes"]
    assert "./n8n_data:/home/node/.n8n" in services["n8n"]["volumes"]
    assert services["n8n"]["environment"]["DB_TYPE"] == "postgresdb"
    assert services["n8n"]["environment"]["DB_POSTGRESDB_HOST"] == "postgres"
    assert services["n8n"]["environment"]["PREDICTOR_URL"] == "http://predictor:8000"
    assert services["predictor"]["environment"]["GITHUB_TOKEN"] == "${GITHUB_TOKEN:-}"
    for service in ("n8n", "predictor"):
        assert services[service]["depends_on"]["postgres"]["condition"] == "service_healthy"
        assert services[service]["environment"]["PREDICTOR_TOKEN"] == "${PREDICTOR_TOKEN:-}"


def test_volume_target_parses_short_and_long_mounts():
    for mount in (
        "./models:/app/models:rw",
        "./models:/app/models:ro",
        "./models:/app/models:z",
        "./models:/app/models",
        r"C:\repo\models:/app/models:ro",
        {"type": "bind", "source": "./models", "target": "/app/models"},
    ):
        assert _volume_target(mount) == "/app/models"


def test_predictor_keeps_baked_model_and_uses_isolated_port():
    predictor = _services()["predictor"]
    targets = [_volume_target(volume) for volume in predictor["volumes"]]
    # A mount on /app/models (or on all of /app) would hide the model built into the image.
    assert not {"/app", "/app/models"} & set(targets)
    assert not any(target.startswith("/app/models/") for target in targets)
    assert "./prompts:/app/prompts:ro" in predictor["volumes"]
    assert "./reports:/app/reports:ro" in predictor["volumes"]
    assert predictor["ports"] == ["127.0.0.1:${PREDICTOR_PORT:-8020}:8000"]


def test_image_builds_model_from_committed_data():
    dockerfile = _lines("Dockerfile")
    for copy in (
        "COPY src/ ./src/",
        "COPY scripts/ ./scripts/",
        "COPY prompts/ ./prompts/",
        "COPY data/processed/ ./data/processed/",
        "COPY reports/results_ensemble.json ./reports/results_ensemble.json",
    ):
        assert dockerfile.index(copy) < dockerfile.index("RUN python src/ensure_tfidf_model.py")
    assert dockerfile.index('ENV PATH="/app/.venv/bin:${PATH}"') < dockerfile.index(
        "RUN python src/ensure_tfidf_model.py"
    )

    ignored = _lines(".dockerignore")
    for exclude, include in (
        (".env.*", "!.env.example"),
        ("**/.env.*", "!**/.env.example"),
        ("data/*", "!data/processed/"),
        ("data/processed/*", "!data/processed/issues.parquet"),
        ("data/processed/*", "!data/processed/split_meta.json"),
        ("reports/*", "!reports/results_ensemble.json"),
    ):
        assert ignored.index(exclude) < ignored.index(include)
    assert not {"data/", "reports/"} & set(ignored)
    for pattern in (".env", ".env.*", "*.env", "**/.env", "**/.env.*", "**/*.env", "!.env.example",
                    "!**/.env.example", ".git/", ".venv/", "models/", "n8n_data/",
                    "pg_data/", ".test-tmp/", ".pytest_cache/", "tests/", "logs/"):
        assert pattern in ignored

    gitignored = _lines(".gitignore")
    for exclude, include in (
        (".env.*", "!.env.example"),
        ("models/*", "!models/tfidf_component.joblib"),
    ):
        assert gitignored.index(exclude) < gitignored.index(include)
    assert "models/" not in gitignored


def test_compose_uses_secret_placeholders():
    services = _services()
    for service, key, variable in (
        ("postgres", "POSTGRES_PASSWORD", "POSTGRES_PASSWORD"),
        ("n8n", "DB_POSTGRESDB_PASSWORD", "POSTGRES_PASSWORD"),
        ("n8n", "N8N_ENCRYPTION_KEY", "N8N_ENCRYPTION_KEY"),
        ("predictor", "GROQ_API_KEY", "GROQ_API_KEY"),
    ):
        value = services[service]["environment"][key]
        # GROQ_API_KEY may be empty: SHADOW_LLM_POLICY=off runs TF-IDF only.
        optional = r"|:-" if variable == "GROQ_API_KEY" else ""
        assert re.fullmatch(r"\$\{" + variable + r"(?::\?[^}]+" + optional + r")?\}", value)
    db_url = services["predictor"]["environment"]["DATABASE_URL"]
    assert "@postgres:5432/" in db_url
    assert "shadow:${POSTGRES_PASSWORD" in db_url

    example = _lines(".env.example")
    for key in ("GROQ_API_KEY", "GITHUB_TOKEN", "POSTGRES_PASSWORD", "N8N_ENCRYPTION_KEY", "DATABASE_URL",
                "PREDICTOR_TOKEN"):
        assert f"{key}=" in example
    assert "PREDICTOR_PORT=8020" in example

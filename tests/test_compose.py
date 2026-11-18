import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_compose_services_and_configuration():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    assert set(services) == {"postgres", "n8n", "predictor"}
    assert services["postgres"]["image"] == "postgres:16"
    assert services["postgres"]["healthcheck"]["test"]
    assert "./pg_data:/var/lib/postgresql/data" in services["postgres"]["volumes"]
    assert "./n8n_data:/home/node/.n8n" in services["n8n"]["volumes"]
    assert "./models:/app/models:ro" in services["predictor"]["volumes"]
    assert services["n8n"]["environment"]["DB_TYPE"] == "postgresdb"
    assert services["n8n"]["environment"]["DB_POSTGRESDB_HOST"] == "postgres"
    assert services["n8n"]["environment"]["PREDICTOR_URL"] == "http://predictor:8000"
    for service in ("n8n", "predictor"):
        assert services[service]["depends_on"]["postgres"]["condition"] == "service_healthy"
        assert services[service]["environment"]["PREDICTOR_TOKEN"] == "${PREDICTOR_TOKEN:-}"


def test_compose_uses_secret_placeholders():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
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

    example = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    for key in ("GROQ_API_KEY", "POSTGRES_PASSWORD", "N8N_ENCRYPTION_KEY", "DATABASE_URL", "PREDICTOR_TOKEN"):
        assert f"{key}=" in example

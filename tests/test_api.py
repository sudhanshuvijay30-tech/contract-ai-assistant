import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


def test_allowed_origins_accept_codespaces_csv_env(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        "https://example-3000.app.github.dev,http://localhost:3000",
    )

    settings = Settings(_env_file=None)

    assert settings.allowed_origins == [
        "https://example-3000.app.github.dev",
        "http://localhost:3000",
    ]


def test_allowed_origins_accept_json_env(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        '["https://example-3000.app.github.dev", "http://localhost:3000"]',
    )

    settings = Settings(_env_file=None)

    assert settings.allowed_origins == [
        "https://example-3000.app.github.dev",
        "http://localhost:3000",
    ]


def test_health_endpoint():
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_local_react_dev_origin_is_allowed(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    get_settings.cache_clear()
    client = TestClient(create_app())

    response = client.get("/health", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    get_settings.cache_clear()


def test_metrics_requires_bearer_token_when_auth_enabled(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("API_AUTH_TOKEN", "secret-token")
    get_settings.cache_clear()
    client = TestClient(create_app())

    missing = client.get("/metrics")
    allowed = client.get("/metrics", headers={"Authorization": "Bearer secret-token"})

    assert missing.status_code == 401
    assert allowed.status_code == 200
    assert "contract_ai_requests_total" in allowed.text
    get_settings.cache_clear()


def test_production_auth_requires_token(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("API_AUTH_TOKEN", "")
    get_settings.cache_clear()

    with pytest.raises(RuntimeError):
        create_app()

    get_settings.cache_clear()

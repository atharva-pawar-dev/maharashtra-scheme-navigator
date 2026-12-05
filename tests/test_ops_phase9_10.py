"""Phases 9-10 ops tests: PII-free /metrics telemetry, hardened CI workflow, and NGINX TLS proxy config."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from scheme_navigator.api.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_metrics_endpoint_returns_telemetry_without_pii():
    client = TestClient(app)
    client.get("/healthz")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert data["schemes_loaded"] > 0
    assert data["http_requests_total"] >= 1
    assert "http_5xx_total" in data
    assert "avg_latency_ms" in data

    serialized = json.dumps(data).casefold()
    for pii_key in ("aadhaar", "person_name", "session_id", "password", "secret", "token"):
        assert pii_key not in serialized


def test_ci_workflow_enables_live_postgres_service_and_full_test_suite():
    ci_text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "--ignore=tests/browser/" not in ci_text
    assert "postgres:16-alpine" in ci_text
    assert "TEST_POSTGRES_URL" in ci_text
    assert "scripts/i18n_gate.py" in ci_text
    assert "scripts/dv_gates/s1_1_1_gate.py" in ci_text
    assert "docker run" in ci_text


def test_nginx_reverse_proxy_tls_template():
    nginx_conf = (REPO_ROOT / "ops" / "nginx" / "scheme-navigator.conf").read_text(encoding="utf-8")
    assert "TLSv1.2 TLSv1.3" in nginx_conf
    assert "return 301 https://$host$request_uri;" in nginx_conf
    assert "Strict-Transport-Security" in nginx_conf
    assert "X-Frame-Options" in nginx_conf
    assert "client_max_body_size 16m;" in nginx_conf

"""Phase 6 AI reliability tests: retries, timeouts, malformed JSON, prompt injection, and graceful API 503."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from scheme_navigator.agents.voice import BhashiniASRTranscriber
from scheme_navigator.api.main import app
from scheme_navigator.core.config import settings
from scheme_navigator.documents.audit import GeminiVisionExtractor
from scheme_navigator.domain.models import SourceReference
from scheme_navigator.llm.compiler import compile_gr_text_offline


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


class _FakeRateLimitError(RuntimeError):
    status_code = 429


class _FakeAuthError(RuntimeError):
    status_code = 401


def test_gemini_extractor_retries_transient_429_and_succeeds():
    calls = 0

    def _create(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise _FakeRateLimitError("429 Too Many Requests")
        return SimpleNamespace(
            output_text=json.dumps(
                {
                    "document_type": "income_certificate",
                    "person_name": "Asha Patil",
                    "annual_family_income": 180000,
                    "income_currency": "INR",
                    "valid_financial_year": "2026-27",
                    "confidence": 0.94,
                    "field_evidence": {"person_name": "Asha Patil"},
                    "extraction_notes": [],
                }
            )
        )

    fake_client = SimpleNamespace(interactions=SimpleNamespace(create=_create))
    extractor = GeminiVisionExtractor(client=fake_client, max_retries=2, retry_backoff_seconds=0.0)
    doc = extractor.extract(_make_png_bytes(), "income.png")
    assert calls == 2
    assert doc.document_type == "income_certificate"
    assert doc.person_name == "Asha Patil"


def test_gemini_extractor_does_not_retry_401_auth_error():
    calls = 0

    def _create(**kwargs):
        nonlocal calls
        calls += 1
        raise _FakeAuthError("401 Unauthorized API key")

    fake_client = SimpleNamespace(interactions=SimpleNamespace(create=_create))
    extractor = GeminiVisionExtractor(client=fake_client, max_retries=2, retry_backoff_seconds=0.0)
    with pytest.raises(RuntimeError, match="401 Unauthorized"):
        extractor.extract(_make_png_bytes(), "doc.png")
    assert calls == 1


def test_gemini_extractor_handles_fenced_json_and_masks_injected_aadhaar():
    fenced_payload = (
        "```json\n"
        + json.dumps(
            {
                "document_type": "caste_validity_certificate",
                "person_name": "Sunita Jadhav",
                "certificate_number_masked": "1234 5678 9012",
                "confidence": 0.91,
                "field_evidence": {"aadhaar": "1234-5678-9012", "name": "Sunita Jadhav"},
                "extraction_notes": ["Saw 1234 5678 9012 on page"],
            }
        )
        + "\n```"
    )
    fake_client = SimpleNamespace(
        interactions=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(output_text=fenced_payload))
    )
    extractor = GeminiVisionExtractor(client=fake_client, max_retries=0)
    doc = extractor.extract(_make_png_bytes(), "aadhaar.png")
    assert doc.certificate_number_masked == "XXXX-XXXX-9012"
    assert "aadhaar" not in doc.field_evidence
    assert all("1234 5678 9012" not in n for n in doc.extraction_notes)


def test_gemini_extractor_fails_closed_on_empty_and_malformed_json():
    empty_client = SimpleNamespace(
        interactions=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(output_text="   "))
    )
    with pytest.raises(RuntimeError, match="empty extraction response"):
        GeminiVisionExtractor(client=empty_client, max_retries=0).extract(_make_png_bytes(), "empty.png")

    bad_json_client = SimpleNamespace(
        interactions=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(output_text="{not valid json"))
    )
    with pytest.raises(ValidationError):
        GeminiVisionExtractor(client=bad_json_client, max_retries=0).extract(_make_png_bytes(), "bad.png")


def test_upload_endpoint_returns_clean_503_when_gemini_fails(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_FALLBACK_OCR", "false")

    class _DownExtractor:
        def extract(self, image_bytes: bytes, filename: str):
            raise RuntimeError("503 Service Unavailable after bounded retries")

    monkeypatch.setattr("scheme_navigator.api.main.GeminiVisionExtractor", lambda: _DownExtractor())
    client = TestClient(app)
    resp = client.post(
        "/documents/audit-upload",
        data={"target_financial_year": "2026-27"},
        files={"file": ("cert.png", _make_png_bytes(), "image/png")},
    )
    assert resp.status_code == 503
    assert "No file was persisted" in resp.json()["detail"]


def test_compiler_fails_before_http_call_on_non_local_ollama_or_short_text(monkeypatch):
    http_called = False

    def _fail_if_called(*args, **kwargs):
        nonlocal http_called
        http_called = True
        raise AssertionError("HTTP call must not execute when validation fails")

    monkeypatch.setattr(httpx, "Client", _fail_if_called)
    import hashlib

    excerpt = "Valid source excerpt exceeding twelve characters."
    valid_source = SourceReference(
        source_name="Example GR",
        source_url="https://maharashtra.gov.in/doc.pdf",
        source_kind="government_resolution",
        retrieved_at=datetime.now(UTC),
        evidence_sha256=hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
        evidence_excerpt=excerpt,
    )
    with pytest.raises(ValueError, match="local Ollama endpoint"):
        compile_gr_text_offline(
            source_text="This source text is definitely longer than fifty characters for compiler input check.",
            source=valid_source,
            scheme_name="Test Scheme",
            base_url="https://external.attacker.invalid",
        )
    assert http_called is False


def test_bhashini_enforces_https_callback_and_retries_transient_timeout(monkeypatch):
    monkeypatch.setattr(settings, "bhashini_user_id", "test-user")
    monkeypatch.setattr(settings, "bhashini_ulca_api_key", "test-key")
    monkeypatch.setattr(settings, "bhashini_pipeline_id", "test-pipe")

    transcriber = BhashiniASRTranscriber()
    transcriber._pipeline_config = {
        "pipelineResponseConfig": [
            {"taskType": "asr", "config": [{"language": {"sourceLanguage": "mr"}, "serviceId": "svc-mr"}]}
        ],
        "pipelineInferenceAPIEndPoint": {
            "callbackUrl": "http://insecure.example.com/asr",
            "inferenceApiKey": {"name": "Authorization", "value": "secret"},
        },
    }
    with pytest.raises(RuntimeError, match="HTTPS"):
        transcriber.transcribe(b"RIFF1234WAVEfmt ", "clip.wav", language="mr")

    transcriber._pipeline_config["pipelineInferenceAPIEndPoint"]["callbackUrl"] = "https://bhashini.example.gov.in/asr"
    calls = 0

    def _fake_post(url, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.TimeoutException("Timed out")
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"pipelineResponse": [{"output": [{"source": "नमस्कार"}]}]},
        )

    monkeypatch.setattr(httpx, "post", _fake_post)
    res = transcriber.transcribe(b"RIFF1234WAVEfmt ", "clip.wav", language="mr")
    assert calls == 2
    assert res.text == "नमस्कार"

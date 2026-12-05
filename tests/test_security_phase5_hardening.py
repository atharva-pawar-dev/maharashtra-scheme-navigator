"""Phase 5 security closure tests: compose secrets, upload decompression bombs, config guards."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from scheme_navigator.core.config import Settings
from scheme_navigator.security.upload import MAX_IMAGE_PIXELS, validate_uploaded_document_security

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_docker_compose_contains_zero_hardcoded_secrets():
    compose_text = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    forbidden_substrings = [
        "msn_secure_pass_123",
        "minio_admin_msn",
        "minio_secret_msn_pass_123",
        "default_dev_secret_must_be_32_chars_minimum",
        "distinct_dev_release_key_must_be_32_chars_min",
    ]
    for secret in forbidden_substrings:
        assert secret not in compose_text, f"Hardcoded credential found in docker-compose.yml: {secret}"

    assert "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD must be set}" in compose_text
    assert "${MINIO_ROOT_PASSWORD:?MINIO_ROOT_PASSWORD must be set}" in compose_text
    assert "${SCHEME_NAVIGATOR_AUTH_SECRET:?SCHEME_NAVIGATOR_AUTH_SECRET must be set" in compose_text
    assert "${SCHEME_NAVIGATOR_RELEASE_KEY:?SCHEME_NAVIGATOR_RELEASE_KEY must be set" in compose_text
    assert "no-new-privileges:true" in compose_text
    assert "internal: true" in compose_text


def test_env_example_uses_canonical_release_key_name():
    env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "SCHEME_NAVIGATOR_RELEASE_KEY=" in env_example
    assert "CATALOGUE_RELEASE_SIGNING_KEY=" not in env_example


def test_c8_rejects_former_compose_defaults_and_short_bootstrap_key():
    s = Settings(
        app_env="production",
        debug=False,
        reload=False,
        scheme_navigator_auth_secret="default_dev_secret_must_be_32_chars_minimum",
        scheme_navigator_release_key="valid_distinct_release_key_more_than_32_chars",
        database_url="postgresql://user:pass@host:5432/db",
    )
    with pytest.raises(RuntimeError, match="strictly forbidden in production"):
        s.validate_production_startup()

    s_short_boot = Settings(
        app_env="production",
        debug=False,
        reload=False,
        scheme_navigator_auth_secret="valid_prod_auth_secret_more_than_32_chars_001",
        scheme_navigator_release_key="valid_prod_release_key_more_than_32_chars_002",
        admin_bootstrap_key="short-key",
        database_url="postgresql://user:pass@host:5432/db",
    )
    with pytest.raises(RuntimeError, match="ADMIN_BOOTSTRAP_KEY"):
        s_short_boot.validate_production_startup()


def test_upload_blocks_image_decompression_bomb_while_allowing_normal_png():
    # Normal 64x64 PNG must pass
    normal_buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(normal_buf, format="PNG")
    safe_name, mime = validate_uploaded_document_security(normal_buf.getvalue(), "normal.png", "image/png")
    assert safe_name == "normal.png"
    assert mime == "image/png"

    # Huge pixel dimensions (> 25MP) stored as compressed PNG must fail closed
    assert MAX_IMAGE_PIXELS == 25_000_000
    bomb_buf = io.BytesIO()
    Image.new("1", (6000, 5000), color=0).save(bomb_buf, format="PNG")
    with pytest.raises(ValueError, match="decompression bomb|pixel limit"):
        validate_uploaded_document_security(bomb_buf.getvalue(), "bomb.png", "image/png")

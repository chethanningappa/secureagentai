from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import secureshield.security as security_module
import secureshield.storage as storage_module
from secureshield.security import (
    require_inference_key,
    require_training_key,
    validate_tenant,
)
from secureshield.storage import TenantStore


def test_training_samples_are_encrypted_and_audit_omits_text(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        storage_module,
        "settings",
        SimpleNamespace(fernet_key="", app_env="development", data_dir=tmp_path / "key-root"),
    )
    tenant_store = TenantStore()
    tenant_store.root = tmp_path / "workspace"
    text = "Customer policy POL-1"

    sample_id = tenant_store.add_sample("tenant-a", {"text": text, "entities": {"policy_number": ["POL-1"]}})

    encrypted = (tenant_store.root / "tenant-a" / "samples.enc").read_bytes()
    audit = (tenant_store.root / "tenant-a" / "audit.jsonl").read_text()
    assert b"POL-1" not in encrypted
    assert b"Customer policy" not in audit.encode()
    assert tenant_store.samples("tenant-a")[0]["id"] == sample_id
    assert tenant_store.samples("tenant-a")[0]["text"] == text


def test_tenant_path_traversal_is_rejected() -> None:
    with pytest.raises(HTTPException):
        validate_tenant("../other-tenant")


def test_duplicate_document_annotations_merge_without_duplicate_sample(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        storage_module,
        "settings",
        SimpleNamespace(fernet_key="", app_env="development", data_dir=tmp_path / "key-root"),
    )
    tenant_store = TenantStore()
    tenant_store.root = tmp_path / "workspace"

    first_id = tenant_store.add_sample("tenant-a", {"text": "PAN A12345678", "entities": {"pan": ["A12345678"]}})
    second_id = tenant_store.add_sample(
        "tenant-a", {"text": "PAN A12345678", "entities": {"policy_number": ["PAN A12345678"]}}
    )

    samples = tenant_store.samples("tenant-a")
    assert first_id == second_id
    assert len(samples) == 1
    assert samples[0]["entities"]["pan"] == ["A12345678"]
    assert samples[0]["entities"]["policy_number"] == ["PAN A12345678"]


def test_inference_key_does_not_authorize_training(monkeypatch) -> None:
    monkeypatch.setattr(
        security_module,
        "settings",
        SimpleNamespace(
            app_env="production",
            inference_api_keys=frozenset({"inference-secret"}),
            training_api_keys=frozenset({"training-secret"}),
        ),
    )
    inference_request = Request({"type": "http", "headers": [(b"x-api-key", b"inference-secret")]})
    training_request = Request({"type": "http", "headers": [(b"x-training-key", b"training-secret")]})

    require_inference_key(inference_request)
    require_training_key(training_request)
    with pytest.raises(HTTPException):
        require_training_key(inference_request)
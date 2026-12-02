from types import SimpleNamespace

import pytest

import secureshield.registry as registry_module
from secureshield.registry import ModelRegistry


def test_activation_requires_gate_and_supports_rollback(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(registry_module, "settings", SimpleNamespace(models_dir=tmp_path))
    model_registry = ModelRegistry()
    model_registry.create("tenant-a", "v1", "evaluated", gate_passed=True)
    model_registry.approve("tenant-a", "v1")
    model_registry.activate("tenant-a", "v1")
    model_registry.create("tenant-a", "v2", "evaluated", gate_passed=True)
    model_registry.approve("tenant-a", "v2")
    model_registry.activate("tenant-a", "v2")

    model_registry.activate("tenant-a", "v1")

    index = model_registry.list("tenant-a")
    assert index["active_version"] == "v1"
    assert next(item for item in index["versions"] if item["version"] == "v2")["status"] == "retired"


def test_activation_rejects_models_without_gate_pass(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(registry_module, "settings", SimpleNamespace(models_dir=tmp_path))
    model_registry = ModelRegistry()
    model_registry.create("tenant-a", "v1", "evaluated", gate_passed=False)

    with pytest.raises(ValueError, match="quality gate"):
        model_registry.activate("tenant-a", "v1")
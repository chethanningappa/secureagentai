"""Versioned per-tenant adapter registry; only approved versions can be activated."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .config import settings
from .security import validate_tenant
from .storage import _write_json

_LOCK = threading.RLock()


class ModelRegistry:
    def _tenant_dir(self, tenant: str) -> Path:
        tenant = validate_tenant(tenant)
        root = settings.models_dir.resolve()
        path = (root / tenant).resolve()
        if path.parent != root:
            raise ValueError("Invalid tenant model path")
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        return path

    def _index(self, tenant: str) -> dict[str, Any]:
        path = self._tenant_dir(tenant) / "registry.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"active_version": None, "versions": []}

    def list(self, tenant: str) -> dict[str, Any]:
        with _LOCK:
            return self._index(tenant)

    def next_version(self, tenant: str) -> str:
        versions = self.list(tenant)["versions"]
        return f"v{len(versions) + 1}"

    def adapter_path(self, tenant: str, version: str) -> Path:
        tenant_dir = self._tenant_dir(tenant)
        index = self._index(tenant)
        record = next((item for item in index["versions"] if item["version"] == version), None)
        stored_path = record.get("adapter_dir") if record else None
        path = Path(stored_path).resolve() if stored_path else (tenant_dir / version / "adapter").resolve()
        if not path.is_relative_to(tenant_dir.resolve()):
            raise ValueError("Invalid model adapter path")
        return path

    def create(self, tenant: str, version: str, status: str, **metadata: Any) -> None:
        with _LOCK:
            index = self._index(tenant)
            index["versions"].append({"version": version, "status": status, **metadata})
            _write_json(self._tenant_dir(tenant) / "registry.json", index)

    def update(self, tenant: str, version: str, status: str, **metadata: Any) -> None:
        with _LOCK:
            index = self._index(tenant)
            for record in index["versions"]:
                if record["version"] == version:
                    record.update(status=status, **metadata)
                    _write_json(self._tenant_dir(tenant) / "registry.json", index)
                    return
        raise KeyError(version)

    def approve(self, tenant: str, version: str) -> None:
        index = self._index(tenant)
        record = next((item for item in index["versions"] if item["version"] == version), None)
        if record is None:
            raise KeyError(version)
        if record["status"] != "evaluated" or not record.get("gate_passed"):
            raise ValueError("Only models that passed the quality gate can be approved")
        self.update(tenant, version, "approved")

    def activate(self, tenant: str, version: str) -> None:
        with _LOCK:
            index = self._index(tenant)
            record = next((item for item in index["versions"] if item["version"] == version), None)
            if record is None:
                raise KeyError(version)
            if record["status"] not in {"approved", "retired", "active"} or not record.get("gate_passed"):
                raise ValueError("Only models that passed the quality gate can be activated")
            previous = index.get("active_version")
            if previous:
                for item in index["versions"]:
                    if item["version"] == previous:
                        item["status"] = "retired"
            record["status"] = "active"
            index["active_version"] = version
            _write_json(self._tenant_dir(tenant) / "registry.json", index)


registry = ModelRegistry()
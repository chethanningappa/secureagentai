"""Tenant-isolated JSON metadata and encrypted human-reviewed training samples."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken

from .config import settings
from .security import validate_tenant

DEFAULT_LABELS = {
    "aadhaar": "Indian national identity number",
    "bank_account_number": "Bank account number",
    "email": "Email address",
    "ifsc_code": "Indian Financial System Code",
    "pan": "Permanent Account Number",
    "person": "Person name",
    "phone_number": "Telephone number",
    "policy_number": "Insurance policy identifier",
    "claim_number": "Insurance claim identifier",
    "upi_id": "Unified Payments Interface identifier",
}

_LOCK = threading.RLock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=True, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _write_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class TenantStore:
    def __init__(self) -> None:
        self.root = settings.data_dir.resolve()

    def _tenant_dir(self, tenant: str) -> Path:
        name = validate_tenant(tenant)
        path = (self.root / name).resolve()
        if path.parent != self.root:
            raise ValueError("Invalid tenant path")
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        return path

    def _cipher(self) -> Fernet:
        if settings.fernet_key:
            return Fernet(settings.fernet_key.encode("ascii"))
        if settings.app_env == "production":
            raise RuntimeError("FERNET_KEY is required in production")
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        key_path = self.root / ".development-fernet-key"
        try:
            descriptor = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            key = key_path.read_bytes()
        else:
            key = Fernet.generate_key()
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(key)
        return Fernet(key)

    def labels(self, tenant: str) -> dict[str, str]:
        path = self._tenant_dir(tenant) / "labels.json"
        with _LOCK:
            if not path.exists():
                _write_json(path, DEFAULT_LABELS)
            return json.loads(path.read_text(encoding="utf-8"))

    def add_label(self, tenant: str, name: str, description: str) -> None:
        path = self._tenant_dir(tenant) / "labels.json"
        with _LOCK:
            labels = self.labels(tenant)
            labels[name] = description
            _write_json(path, labels)
        self.audit(tenant, "label_added", {"label": name})

    def samples(self, tenant: str) -> list[dict[str, Any]]:
        path = self._tenant_dir(tenant) / "samples.enc"
        if not path.exists():
            return []
        try:
            clear = self._cipher().decrypt(path.read_bytes())
            return json.loads(clear)
        except (InvalidToken, json.JSONDecodeError) as exc:
            raise RuntimeError("Tenant training data could not be decrypted") from exc

    def add_sample(self, tenant: str, sample: dict[str, Any]) -> str:
        with _LOCK:
            rows = self.samples(tenant)
            path = self._tenant_dir(tenant) / "samples.enc"
            fingerprint = hashlib.sha256(sample["text"].encode("utf-8")).digest()
            existing = next(
                (row for row in rows if hashlib.sha256(row["text"].encode("utf-8")).digest() == fingerprint), None
            )
            if existing:
                entities = existing.setdefault("entities", {})
                for label, values in sample["entities"].items():
                    entities[label] = list(dict.fromkeys([*entities.get(label, []), *values]))
                sample_id = existing["id"]
                event = "sample_annotations_merged"
            else:
                sample_id = str(uuid4())
                rows.append({"id": sample_id, "created_at": _now(), **sample})
                event = "sample_saved"
            encrypted = self._cipher().encrypt(json.dumps(rows, ensure_ascii=True).encode("utf-8"))
            _write_bytes(path, encrypted)
        self.audit(tenant, event, {"sample_id": sample_id})
        return sample_id

    def jobs(self, tenant: str) -> list[dict[str, Any]]:
        path = self._tenant_dir(tenant) / "jobs.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def protection_dashboard(self, tenant: str) -> dict[str, Any]:
        path = self._tenant_dir(tenant) / "protection_metrics.json"
        with _LOCK:
            if not path.exists():
                return {
                    "documents_inspected": 0,
                    "sensitive_findings": 0,
                    "pending_review": 0,
                    "blocked_exposures": 0,
                    "failed_requests": 0,
                    "decisions": {"ALLOW": 0, "MASK": 0, "REVIEW": 0, "BLOCK": 0},
                    "recent": [],
                }
            return json.loads(path.read_text(encoding="utf-8"))

    def record_protection(
        self,
        tenant: str,
        *,
        decision: str,
        finding_count: int,
        risk_score: float,
        model_version: str,
        source: str,
    ) -> None:
        path = self._tenant_dir(tenant) / "protection_metrics.json"
        with _LOCK:
            metrics = self.protection_dashboard(tenant)
            metrics["documents_inspected"] += 1
            metrics["sensitive_findings"] += finding_count
            metrics["decisions"][decision] = metrics["decisions"].get(decision, 0) + 1
            if decision == "REVIEW":
                metrics["pending_review"] += 1
            if decision == "BLOCK":
                metrics["blocked_exposures"] += 1
            event = {
                "id": str(uuid4()),
                "at": _now(),
                "source": source,
                "decision": decision,
                "finding_count": finding_count,
                "risk_score": risk_score,
                "model_version": model_version,
            }
            metrics["recent"] = [event, *metrics["recent"]][:100]
            _write_json(path, metrics)
        self.audit(
            tenant,
            "protection_decision",
            {"decision": decision, "findings": str(finding_count), "model_version": model_version},
        )

    def record_protection_failure(self, tenant: str, reason_code: str) -> None:
        path = self._tenant_dir(tenant) / "protection_metrics.json"
        with _LOCK:
            metrics = self.protection_dashboard(tenant)
            metrics["failed_requests"] += 1
            metrics["blocked_exposures"] += 1
            metrics["decisions"]["BLOCK"] += 1
            event = {
                "id": str(uuid4()),
                "at": _now(),
                "source": "request",
                "decision": "BLOCK",
                "finding_count": 0,
                "risk_score": 1.0,
                "model_version": "unavailable",
                "reason_code": reason_code,
            }
            metrics["recent"] = [event, *metrics["recent"]][:100]
            _write_json(path, metrics)
        self.audit(tenant, "protection_blocked", {"reason_code": reason_code})

    def create_job(self, tenant: str, kind: str) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "tenant_id": tenant,
            "kind": kind,
            "status": "queued",
            "created_at": _now(),
            "updated_at": _now(),
            "detail": None,
        }
        with _LOCK:
            path = self._tenant_dir(tenant) / "jobs.json"
            rows = self.jobs(tenant)
            rows.append(row)
            _write_json(path, rows)
        self.audit(tenant, "training_queued", {"job_id": row["id"]})
        return row

    def update_job(self, tenant: str, job_id: str, status: str, detail: str | None = None) -> None:
        with _LOCK:
            rows = self.jobs(tenant)
            for row in rows:
                if row["id"] == job_id:
                    row.update(status=status, updated_at=_now(), detail=detail)
                    _write_json(self._tenant_dir(tenant) / "jobs.json", rows)
                    return
        raise KeyError(job_id)

    def audit(self, tenant: str, event: str, metadata: dict[str, str]) -> None:
        path = self._tenant_dir(tenant) / "audit.jsonl"
        entry = json.dumps({"at": _now(), "event": event, **metadata}, ensure_ascii=True)
        descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        with _LOCK, os.fdopen(descriptor, "a", encoding="utf-8") as stream:
            stream.write(entry + "\n")
            stream.flush()


store = TenantStore()
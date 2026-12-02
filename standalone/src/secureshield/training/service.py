"""Validated sample intake and subprocess-based LoRA retraining queue."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from ..config import settings
from ..registry import registry
from ..storage import store

_MINIMUM_SAMPLES = max(settings.min_samples_for_split, settings.gate_min_eval_samples * 5)


def validate_sample(sample: dict[str, Any], labels: dict[str, str]) -> dict[str, Any]:
    text = sample.get("text")
    entities = sample.get("entities")
    if not isinstance(text, str) or not text.strip() or not isinstance(entities, dict):
        raise ValueError("A sample must include text and an entity map")
    clean: dict[str, list[str]] = {}
    for label, values in entities.items():
        if label not in labels:
            raise ValueError(f"Unknown label: {label}")
        if not isinstance(values, list) or any(not isinstance(value, str) or not value for value in values):
            raise ValueError("Entity values must be non-empty strings")
        if any(value not in text for value in values):
            raise ValueError("Every reviewed entity must be an exact quote from its sample")
        clean[label] = list(dict.fromkeys(values))
    for label in labels:
        clean.setdefault(label, [])
    return {"text": text, "entities": clean, "reviewed": True}


def enqueue_retraining(tenant: str) -> dict[str, Any]:
    job = store.create_job(tenant, "lora_retrain")
    samples = store.samples(tenant)
    if len(samples) < _MINIMUM_SAMPLES:
        detail = f"Waiting for at least {_MINIMUM_SAMPLES} reviewed samples before training and holdout evaluation"
        store.update_job(tenant, job["id"], "waiting_for_samples", detail)
        job.update(status="waiting_for_samples", detail=detail)
        return job

    version = registry.next_version(tenant)
    tenant_models = (settings.models_dir / tenant).resolve()
    tenant_models.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = tenant_models / "training.lock"
    try:
        descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        detail = "Another training job is already running for this tenant"
        store.update_job(tenant, job["id"], "queued", detail)
        job.update(status="queued", detail=detail)
        return job
    with os.fdopen(descriptor, "w", encoding="ascii") as stream:
        stream.write(job["id"])

    registry.create(tenant, version, "training", job_id=job["id"], base_model=settings.base_model)
    store.update_job(tenant, job["id"], "running", f"Training tenant adapter {version}")
    allowed = ("PATH", "HOME", "TMPDIR", "HF_HOME", "PYTHONPATH")
    child_env = {key: os.environ[key] for key in allowed if key in os.environ}
    child_env.update(
        {
            "APP_ENV": settings.app_env,
            "DATA_DIR": str(settings.data_dir),
            "MODELS_DIR": str(settings.models_dir),
            "GLINER_BASE_MODEL": settings.base_model,
            "GATE_MIN_PRECISION": str(settings.gate_min_precision),
            "GATE_MIN_RECALL": str(settings.gate_min_recall),
            "GATE_MIN_EVAL_SAMPLES": str(settings.gate_min_eval_samples),
            "FERNET_KEY": settings.fernet_key,
        }
    )
    try:
        subprocess.Popen(
            [sys.executable, "-m", "secureshield.training.worker", tenant, job["id"], version],
            env=child_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
    except OSError:
        lock_path.unlink(missing_ok=True)
        registry.update(tenant, version, "failed")
        store.update_job(tenant, job["id"], "failed", "Training worker could not be started")
        job.update(status="failed", detail="Training worker could not be started")
    else:
        job.update(status="running", detail=f"Training tenant adapter {version}")
    return job
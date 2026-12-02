"""Request authentication and identifiers that cannot escape tenant storage roots."""

from __future__ import annotations

import hmac
import re

from fastapi import HTTPException, Request

from .config import settings

_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
_LABEL = re.compile(r"^[a-z][a-z0-9_]{0,47}$")


def validate_tenant(tenant: str) -> str:
    if not _IDENTIFIER.fullmatch(tenant):
        raise HTTPException(status_code=422, detail="Invalid tenant identifier")
    return tenant


def validate_label(label: str) -> str:
    normalized = label.strip().lower()
    if not _LABEL.fullmatch(normalized):
        raise HTTPException(status_code=422, detail="Labels must use lowercase letters, digits, and underscores")
    return normalized


def _authorize(request: Request, keys: frozenset[str], flow: str, header: str) -> None:
    if not keys and settings.app_env != "production":
        return
    supplied = request.headers.get(header, "")
    if not supplied or not any(hmac.compare_digest(supplied, expected) for expected in keys):
        raise HTTPException(status_code=401, detail=f"A valid {flow} API key is required")


def require_inference_key(request: Request) -> None:
    _authorize(request, settings.inference_api_keys, "inference", "X-API-Key")


def require_training_key(request: Request) -> None:
    _authorize(request, settings.training_api_keys, "training", "X-Training-Key")
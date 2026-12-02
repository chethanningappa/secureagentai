"""Standalone FastAPI service and local document-review interface."""

from __future__ import annotations

import importlib.util
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .detector import DetectorUnavailable
from .documents import extract_document
from .pipeline import protect, protect_events
from .registry import registry
from .schemas import (
    JobResponse,
    LabelInput,
    ModelResponse,
    ProtectRequest,
    ProtectResponse,
    SampleInput,
)
from .security import (
    require_inference_key,
    require_training_key,
    validate_label,
    validate_tenant,
)
from .storage import store
from .training.importer import parse_annotated_file
from .training.service import enqueue_retraining, validate_sample

STATIC_DIR = Path(__file__).with_name("static")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.validate()
    settings.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    settings.models_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    yield


app = FastAPI(
    title="SecureShield",
    description="Tenant-scoped PII protection and reviewed GLiNER2 adapter training.",
    version="0.1.0",
    lifespan=lifespan,
)
app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


@app.exception_handler(RequestValidationError)
async def sanitized_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{"loc": error.get("loc", ()), "msg": error.get("msg", "Invalid input"), "type": error.get("type")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.middleware("http")
async def privacy_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )
    return response


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {
        "status": "healthy",
        "service": "secureshield-standalone",
        "detector_runtime": "available" if importlib.util.find_spec("gliner2") else "missing",
    }


def _record_protection_result(tenant: str, result: ProtectResponse, source: str) -> None:
    store.record_protection(
        tenant,
        decision=result.decision,
        finding_count=len(result.entities),
        risk_score=result.risk_score,
        model_version=result.model_version,
        source=source,
    )


def _record_stream_result(tenant: str, event: dict[str, object], source: str) -> None:
    result = event.get("result")
    if event.get("node") != "complete" or not isinstance(result, dict):
        return
    store.record_protection(
        tenant,
        decision=str(result.get("decision", "BLOCK")),
        finding_count=len(result.get("entities", [])),
        risk_score=float(result.get("risk_score", 0.0)),
        model_version=str(result.get("model_version", "base")),
        source=source,
    )


def _check_sensitive_response(request: Request, include_values: bool, return_source: bool) -> None:
    if include_values or return_source:
        require_training_key(request)


@app.post("/v1/protect", response_model=ProtectResponse)
async def protect_text(
    body: ProtectRequest,
    request: Request,
    _: Annotated[None, Depends(require_inference_key)],
) -> ProtectResponse:
    validate_tenant(body.tenant_id)
    _check_sensitive_response(request, body.include_values, body.return_source)
    try:
        result = await protect(body)
        _record_protection_result(body.tenant_id, result, "text")
        return result
    except DetectorUnavailable as exc:
        store.record_protection_failure(body.tenant_id, exc.code)
        raise HTTPException(status_code=503, detail={"code": exc.code, "message": str(exc)}) from exc
    except Exception as exc:
        store.record_protection_failure(body.tenant_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="Protection unavailable; request blocked") from exc


@app.post("/v1/protect/stream")
async def protect_stream(
    body: ProtectRequest,
    request: Request,
    _: Annotated[None, Depends(require_inference_key)],
) -> StreamingResponse:
    validate_tenant(body.tenant_id)
    _check_sensitive_response(request, body.include_values, body.return_source)

    async def events():
        try:
            async for event in protect_events(body):
                _record_stream_result(body.tenant_id, event, "text")
                yield f"data: {json.dumps(event, ensure_ascii=True)}\n\n"
        except DetectorUnavailable as exc:
            store.record_protection_failure(body.tenant_id, exc.code)
            event = {"node": "detect", "status": "failed", "code": exc.code, "message": str(exc)}
            yield f"data: {json.dumps(event, ensure_ascii=True)}\n\n"
        except Exception as exc:
            store.record_protection_failure(body.tenant_id, type(exc).__name__)
            yield f"data: {json.dumps({'node': 'complete', 'status': 'failed', 'decision': 'BLOCK'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.post("/v1/protect/upload", response_model=ProtectResponse)
async def protect_upload(
    request: Request,
    tenant_id: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    policy: Annotated[str, Form()] = "mask",
    include_values: Annotated[bool, Form()] = False,
    return_source: Annotated[bool, Form()] = False,
    _: Annotated[None, Depends(require_inference_key)] = None,
) -> ProtectResponse:
    tenant_id = validate_tenant(tenant_id)
    _check_sensitive_response(request, include_values, return_source)
    if policy not in {"mask", "review", "block"}:
        raise HTTPException(status_code=422, detail="Invalid policy")
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Document exceeds the configured upload limit")
    try:
        text = extract_document(data, file.filename or "")
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=415, detail="Unsupported or unreadable document") from None
    except Exception:
        raise HTTPException(status_code=422, detail="Document text could not be extracted") from None
    body = ProtectRequest(
        tenant_id=tenant_id,
        text=text,
        policy=policy,
        include_values=include_values,
        return_source=return_source,
    )
    try:
        result = await protect(body)
        _record_protection_result(tenant_id, result, "upload")
        return result
    except DetectorUnavailable as exc:
        store.record_protection_failure(tenant_id, exc.code)
        raise HTTPException(status_code=503, detail={"code": exc.code, "message": str(exc)}) from exc
    except Exception as exc:
        store.record_protection_failure(tenant_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="Protection unavailable; request blocked") from exc


@app.post("/v1/protect/upload/stream")
async def protect_upload_stream(
    request: Request,
    tenant_id: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    policy: Annotated[str, Form()] = "mask",
    include_values: Annotated[bool, Form()] = False,
    return_source: Annotated[bool, Form()] = False,
    _: Annotated[None, Depends(require_inference_key)] = None,
) -> StreamingResponse:
    tenant_id = validate_tenant(tenant_id)
    _check_sensitive_response(request, include_values, return_source)
    if policy not in {"mask", "review", "block"}:
        raise HTTPException(status_code=422, detail="Invalid policy")
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Document exceeds the configured upload limit")
    try:
        text = extract_document(data, file.filename or "")
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=415, detail="Unsupported or unreadable document") from None
    except Exception:
        raise HTTPException(status_code=422, detail="Document text could not be extracted") from None
    body = ProtectRequest(
        tenant_id=tenant_id,
        text=text,
        policy=policy,
        include_values=include_values,
        return_source=return_source,
    )

    async def events():
        try:
            async for event in protect_events(body):
                _record_stream_result(tenant_id, event, "upload")
                yield f"data: {json.dumps(event, ensure_ascii=True)}\n\n"
        except DetectorUnavailable as exc:
            store.record_protection_failure(tenant_id, exc.code)
            event = {"node": "detect", "status": "failed", "code": exc.code, "message": str(exc)}
            yield f"data: {json.dumps(event, ensure_ascii=True)}\n\n"
        except Exception as exc:
            store.record_protection_failure(tenant_id, type(exc).__name__)
            yield f"data: {json.dumps({'node': 'complete', 'status': 'failed', 'decision': 'BLOCK'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.get("/v1/dashboard/{tenant_id}")
async def dashboard_summary(
    tenant_id: str,
    _: Annotated[None, Depends(require_inference_key)],
) -> dict[str, object]:
    return store.protection_dashboard(validate_tenant(tenant_id))


@app.get("/v1/model/{tenant_id}", response_model=ModelResponse)
async def model_status(
    tenant_id: str,
    _: Annotated[None, Depends(require_inference_key)],
) -> ModelResponse:
    tenant_id = validate_tenant(tenant_id)
    index = registry.list(tenant_id)
    return ModelResponse(
        tenant_id=tenant_id,
        active_version=index.get("active_version"),
        labels=store.labels(tenant_id),
        versions=index.get("versions", []),
    )


@app.get("/v1/tenants/{tenant_id}/labels")
async def labels(
    tenant_id: str,
    _: Annotated[None, Depends(require_training_key)],
) -> dict[str, str]:
    return store.labels(validate_tenant(tenant_id))


@app.post("/v1/tenants/{tenant_id}/labels", status_code=202)
async def select_label(
    tenant_id: str,
    body: LabelInput,
    _: Annotated[None, Depends(require_training_key)],
) -> dict[str, object]:
    tenant_id = validate_tenant(tenant_id)
    name = validate_label(body.name)
    labels = store.labels(tenant_id)
    is_new_label = name not in labels
    description = body.description.strip()
    if is_new_label and len(description) < 3:
        raise HTTPException(status_code=422, detail="A label description is required")
    if is_new_label:
        labels[name] = description
    sample = None
    sample_id = None
    if body.sample:
        sample = validate_sample(body.sample.model_dump(), labels)
        if not sample["entities"].get(name):
            raise HTTPException(status_code=422, detail="The reviewed sample must include the selected label")
    if is_new_label:
        store.add_label(tenant_id, name, description)
    if sample:
        sample_id = store.add_sample(tenant_id, sample)
    job = enqueue_retraining(tenant_id)
    return {"label": name, "sample_id": sample_id, "job": job}


@app.post("/v1/tenants/{tenant_id}/samples", status_code=202)
async def add_sample(
    tenant_id: str,
    body: SampleInput,
    _: Annotated[None, Depends(require_training_key)],
) -> dict[str, object]:
    tenant_id = validate_tenant(tenant_id)
    sample = validate_sample(body.model_dump(), store.labels(tenant_id))
    sample_id = store.add_sample(tenant_id, sample)
    job = enqueue_retraining(tenant_id)
    return {"sample_id": sample_id, "job": job}


@app.post("/v1/tenants/{tenant_id}/samples/upload", status_code=202)
async def upload_annotated_samples(
    tenant_id: str,
    file: Annotated[UploadFile, File()],
    _: Annotated[None, Depends(require_training_key)],
) -> dict[str, object]:
    tenant_id = validate_tenant(tenant_id)
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Annotated file exceeds the configured upload limit")
    try:
        parsed = parse_annotated_file(data, file.filename or "")
        labels = store.labels(tenant_id)
        normalized: list[dict[str, object]] = []
        added_labels: dict[str, str] = {}
        for row in parsed:
            entities: dict[str, list[str]] = {}
            for label, values in row["entities"].items():
                normalized_label = validate_label(label)
                entities.setdefault(normalized_label, []).extend(values)
                if normalized_label not in labels:
                    added_labels.setdefault(normalized_label, normalized_label.replace("_", " ").title())
            normalized.append({"text": row["text"], "entities": entities})
        all_labels = {**labels, **added_labels}
        validated = [validate_sample(row, all_labels) for row in normalized]
    except HTTPException:
        raise
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    for label, description in added_labels.items():
        store.add_label(tenant_id, label, description)
    sample_ids = [store.add_sample(tenant_id, sample) for sample in validated]
    unique_count = len(store.samples(tenant_id))
    job = enqueue_retraining(tenant_id)
    return {
        "imported_examples": len(validated),
        "unique_reviewed_samples": unique_count,
        "added_labels": added_labels,
        "sample_ids": sample_ids,
        "job": job,
    }


@app.get("/v1/tenants/{tenant_id}/jobs", response_model=list[JobResponse])
async def training_jobs(
    tenant_id: str,
    _: Annotated[None, Depends(require_training_key)],
) -> list[dict[str, object]]:
    return store.jobs(validate_tenant(tenant_id))


@app.post("/v1/tenants/{tenant_id}/models/{version}/approve", status_code=204)
async def approve_model(
    tenant_id: str,
    version: str,
    _: Annotated[None, Depends(require_training_key)],
) -> None:
    try:
        registry.approve(validate_tenant(tenant_id), version)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.audit(tenant_id, "model_approved", {"version": version})


@app.post("/v1/tenants/{tenant_id}/models/{version}/activate", status_code=204)
async def activate_model(
    tenant_id: str,
    version: str,
    _: Annotated[None, Depends(require_training_key)],
) -> None:
    try:
        registry.activate(validate_tenant(tenant_id), version)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store.audit(tenant_id, "model_activated", {"version": version})


def main() -> None:
    import uvicorn

    uvicorn.run("secureshield.app:app", host="127.0.0.1", port=8001)


if __name__ == "__main__":
    main()
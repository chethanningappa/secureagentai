from __future__ import annotations

import json

from fastapi.testclient import TestClient

from secureshield import app as app_module
from secureshield import pipeline
from secureshield.detector import DetectorUnavailable


def test_health_and_workbench_are_served() -> None:
    with TestClient(app_module.app) as client:
        health = client.get("/healthz")
        page = client.get("/")

    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert page.status_code == 200
    assert "Inspect before it leaves" in page.text
    assert page.headers["cache-control"] == "no-store"


def test_protect_endpoint_uses_injected_detection_and_masks(monkeypatch) -> None:
    def fake_detect(tenant: str, text: str):
        start = text.index("POL-1")
        return [{"label": "policy_number", "start": start, "end": start + 5, "confidence": 0.99}], "test-v1"

    monkeypatch.setattr(pipeline.detector, "detect", fake_detect)
    with TestClient(app_module.app) as client:
        response = client.post("/v1/protect", json={"tenant_id": "tenant-a", "text": "Policy POL-1"})

    assert response.status_code == 200
    assert response.json()["decision"] == "MASK"
    assert response.json()["sanitized_text"] == "Policy <POLICY_NUMBER>"
    assert response.json()["entities"][0]["text"] is None


def test_dashboard_counts_decisions_without_storing_entity_values(monkeypatch) -> None:
    def fake_detect(tenant: str, text: str):
        if "PAN" in text:
            start = text.index("ABCDE1234F")
            return [{"label": "pan", "start": start, "end": start + 10, "confidence": 0.99}], "test-v1"
        if "LOW" in text:
            start = text.index("POL-LOW")
            return [{"label": "policy_number", "start": start, "end": start + 7, "confidence": 0.6}], "test-v1"
        return [], "test-v1"

    monkeypatch.setattr(pipeline.detector, "detect", fake_detect)
    with TestClient(app_module.app) as client:
        client.post("/v1/protect", json={"tenant_id": "dashboard-count-test", "text": "No sensitive values here."})
        client.post("/v1/protect", json={"tenant_id": "dashboard-count-test", "text": "PAN ABCDE1234F"})
        client.post("/v1/protect", json={"tenant_id": "dashboard-count-test", "text": "LOW POL-LOW"})
        response = client.get("/v1/dashboard/dashboard-count-test")

    assert response.status_code == 200
    metrics = response.json()
    assert metrics["documents_inspected"] == 3
    assert metrics["sensitive_findings"] == 2
    assert metrics["pending_review"] == 1
    assert metrics["decisions"] == {"ALLOW": 1, "MASK": 1, "REVIEW": 1, "BLOCK": 0}
    assert "ABCDE1234F" not in response.text


def test_validation_errors_never_echo_submitted_text() -> None:
    with TestClient(app_module.app) as client:
        response = client.post(
            "/v1/protect",
            json={"tenant_id": "tenant-a", "text": ["SENSITIVE-CUSTOMER-VALUE"]},
        )

    assert response.status_code == 422
    assert "SENSITIVE-CUSTOMER-VALUE" not in response.text


def test_missing_detector_error_is_actionable_without_echoing_text(monkeypatch) -> None:
    def unavailable(tenant: str, text: str):
        raise DetectorUnavailable(
            "GLiNER2 is not installed. Use Python 3.10-3.12 and install standalone dependencies.",
            code="GLINER2_NOT_INSTALLED",
        )

    monkeypatch.setattr(pipeline.detector, "detect", unavailable)
    with TestClient(app_module.app) as client:
        response = client.post(
            "/v1/protect/stream",
            json={"tenant_id": "tenant-a", "text": "PRIVATE-CUSTOMER-VALUE"},
        )

    assert response.status_code == 200
    assert '"code": "GLINER2_NOT_INSTALLED"' in response.text
    assert "PRIVATE-CUSTOMER-VALUE" not in response.text


def test_uploaded_text_stream_reports_all_inference_nodes(monkeypatch) -> None:
    monkeypatch.setattr(pipeline.detector, "detect", lambda tenant, text: ([], "base"))
    with TestClient(app_module.app) as client:
        response = client.post(
            "/v1/protect/upload/stream",
            data={"tenant_id": "tenant-a", "policy": "mask"},
            files={"file": ("sample.txt", b"No sensitive data.", "text/plain")},
        )

    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert response.status_code == 200
    assert [event["node"] for event in events] == ["detect", "reconcile", "risk", "decision", "complete"]
    assert events[-1]["result"]["decision"] == "ALLOW"


def test_human_label_selection_saves_sample_and_queues_retraining(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "enqueue_retraining",
        lambda tenant: {"id": "job-1", "status": "waiting_for_samples", "detail": "add reviewed samples"},
    )
    with TestClient(app_module.app) as client:
        response = client.post(
            "/v1/tenants/tenant-a/labels",
            json={
                "name": "premium_amount",
                "description": "Insurance premium amount",
                "sample": {"text": "Premium INR 900", "entities": {"premium_amount": ["INR 900"]}},
            },
        )

    assert response.status_code == 202
    assert response.json()["label"] == "premium_amount"
    assert response.json()["job"]["id"] == "job-1"


def test_annotated_jsonl_upload_imports_batch_and_queues_once(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "enqueue_retraining",
        lambda tenant: {"id": "bulk-job", "status": "waiting_for_samples", "detail": "more samples required"},
    )
    data = (
        b'{"input":"Policy file F-1, number POL-1", "output":{"entities":{"file_number":["F-1"],"policy_number":["POL-1"]}}}\n'
        b'{"input":"Policy file F-2, number POL-2", "output":{"entities":{"file_number":["F-2"],"policy_number":["POL-2"]}}}\n'
    )
    with TestClient(app_module.app) as client:
        response = client.post(
            "/v1/tenants/bulk-jsonl-test/samples/upload",
            files={"file": ("reviewed.jsonl", data, "application/jsonl")},
        )

    assert response.status_code == 202
    assert response.json()["imported_examples"] == 2
    assert response.json()["unique_reviewed_samples"] == 2
    assert response.json()["added_labels"] == {"file_number": "File Number"}
    assert response.json()["job"]["id"] == "bulk-job"


def test_policy_details_csv_upload_registers_file_number(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "enqueue_retraining",
        lambda tenant: {"id": "csv-job", "status": "waiting_for_samples", "detail": "more samples required"},
    )
    data = (
        b"policy_details,file_number\n"
        b'"Policy F-101 covers the insured vehicle.",F-101\n'
        b'"Policy F-102 covers the insured home.",F-102\n'
    )
    with TestClient(app_module.app) as client:
        response = client.post(
            "/v1/tenants/policy-csv-test/samples/upload",
            files={"file": ("reviewed.csv", data, "text/csv")},
        )

    assert response.status_code == 202
    assert response.json()["imported_examples"] == 2
    assert response.json()["added_labels"] == {"file_number": "File Number"}
    assert response.json()["job"]["id"] == "csv-job"
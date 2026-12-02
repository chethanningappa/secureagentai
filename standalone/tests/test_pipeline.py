from __future__ import annotations

import json

import pytest

from secureshield.pipeline import detect_policy_identifiers, protect, protect_events
from secureshield.schemas import ProtectRequest


class FakeDetector:
    def __init__(self, spans: list[dict[str, object]]) -> None:
        self.spans = spans
        self.calls = 0

    def detect(self, tenant: str, text: str) -> tuple[list[dict[str, object]], str]:
        self.calls += 1
        return self.spans, "test-v1"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Policy Number: 123456789", "123456789"),
        ("Reference Number REF-2026-44", "REF-2026-44"),
        ("Client Policy POL/2026/123", "POL/2026/123"),
        ("Customer Number CUST7X42", "CUST7X42"),
        ("policy 4821ABC", "4821ABC"),
    ],
)
def test_policy_identifier_variations(text: str, expected: str) -> None:
    spans = detect_policy_identifiers(text)

    assert len(spans) == 1
    assert text[spans[0]["start"] : spans[0]["end"]] == expected
    assert spans[0]["label"] == "policy_number"


def test_policy_identifier_detector_does_not_match_text_or_plain_alphabetic_value() -> None:
    assert detect_policy_identifiers("The policy is active") == []
    assert detect_policy_identifiers("Policy Number ABCXYZ") == []


@pytest.mark.asyncio
async def test_protect_masks_exact_span_and_omits_raw_value_by_default() -> None:
    detector = FakeDetector([{"label": "pan", "start": 4, "end": 14, "confidence": 0.97}])
    request = ProtectRequest(tenant_id="tenant-a", text="PAN ABCDE1234F")

    result = await protect(request, detector)

    assert result.decision == "MASK"
    assert result.sanitized_text == "PAN <PAN>"
    assert result.entities[0].text is None
    assert result.model_version == "test-v1"
    assert detector.calls == 1


@pytest.mark.asyncio
async def test_low_confidence_returns_review_without_text() -> None:
    detector = FakeDetector([{"label": "policy_number", "start": 7, "end": 12, "confidence": 0.4}])

    result = await protect(ProtectRequest(tenant_id="tenant-a", text="Policy POL-1"), detector)

    assert result.decision == "REVIEW"
    assert result.sanitized_text is None


@pytest.mark.asyncio
async def test_offsets_follow_python_code_points_with_non_bmp_characters() -> None:
    text = "🙂 PAN ABCDE1234F"
    detector = FakeDetector([{"label": "pan", "start": 6, "end": 16, "confidence": 0.99}])

    result = await protect(ProtectRequest(tenant_id="tenant-a", text=text), detector)

    assert result.sanitized_text == "🙂 PAN <PAN>"


@pytest.mark.asyncio
async def test_sse_reports_nodes_in_order_and_runs_detection_once() -> None:
    detector = FakeDetector([{"label": "email", "start": 0, "end": 14, "confidence": 0.99}])
    request = ProtectRequest(tenant_id="tenant-a", text="a@example.test")

    events = [event async for event in protect_events(request, detector)]

    assert [event["node"] for event in events] == ["detect", "reconcile", "risk", "decision", "complete"]
    assert events[-1]["result"]["decision"] == "MASK"
    assert "a@example.test" not in json.dumps(events[:-1])
    assert detector.calls == 1
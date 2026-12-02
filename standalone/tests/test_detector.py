from __future__ import annotations

from threading import Lock

from secureshield.detector import GLiNER2Pool, _LoadedModel


class FakeGLiNER2:
    def extract_entities(self, text, labels, include_spans, include_confidence):
        return {
            "entities": {
                "pan": [
                    {"text": "A12345678", "start": 2, "end": 11, "confidence": 0.4},
                    {"text": "B12345678", "start": 16, "end": 25, "confidence": 0.95},
                    {"text": "mismatch", "start": 0, "end": 4, "confidence": 0.99},
                ]
            }
        }


def test_detector_filters_low_confidence_and_rejects_bad_offsets(monkeypatch) -> None:
    pool = GLiNER2Pool()
    loaded = _LoadedModel(FakeGLiNER2(), "test-v1", Lock())
    monkeypatch.setattr(pool, "_load", lambda tenant: loaded)
    monkeypatch.setattr("secureshield.detector.store.labels", lambda tenant: {"pan": "Permanent Account Number"})
    text = "A A12345678 and B12345678"

    spans, version = pool.detect("tenant-a", text)

    assert version == "test-v1"
    assert spans == [{"label": "pan", "start": 16, "end": 25, "confidence": 0.95}]
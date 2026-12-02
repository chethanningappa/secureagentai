"""Lazy GLiNER2 model pool with per-tenant LoRA adapter selection."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Protocol

from .config import settings
from .registry import registry
from .storage import store


class DetectorUnavailable(RuntimeError):
    def __init__(self, message: str, code: str = "GLINER2_UNAVAILABLE") -> None:
        super().__init__(message)
        self.code = code


class EntityDetector(Protocol):
    def detect(self, tenant: str, text: str) -> tuple[list[dict[str, Any]], str]: ...


@dataclass
class _LoadedModel:
    model: Any
    version: str
    lock: threading.Lock


class GLiNER2Pool:
    def __init__(self) -> None:
        self._models: dict[tuple[str, str], _LoadedModel] = {}
        self._lock = threading.RLock()

    def _load(self, tenant: str) -> _LoadedModel:
        record = registry.list(tenant)
        version = record.get("active_version")
        if version is None and settings.require_active_model:
            raise RuntimeError("No approved active model is available for this tenant")
        key = (tenant if version else "__shared_base__", version or "base")
        with self._lock:
            loaded = self._models.get(key)
            if loaded is not None:
                return loaded
            try:
                from gliner2 import AutoExtractor
            except ImportError as exc:
                raise DetectorUnavailable(
                    "GLiNER2 is not installed. Use Python 3.10-3.12, then install standalone dependencies with pip install -e '.[dev]'.",
                    code="GLINER2_NOT_INSTALLED",
                ) from exc
            try:
                model = AutoExtractor.from_pretrained(settings.base_model)
            except (OSError, RuntimeError, ValueError) as exc:
                raise DetectorUnavailable(
                    "GLiNER2 could not load its base model. Check GLINER_BASE_MODEL and model-download access."
                ) from exc
            if version:
                try:
                    model.load_adapter(str(registry.adapter_path(tenant, version)))
                except (OSError, RuntimeError, ValueError) as exc:
                    raise DetectorUnavailable("The active tenant adapter could not be loaded; request blocked.") from exc
            loaded = _LoadedModel(model=model, version=version or "base", lock=threading.Lock())
            self._models[key] = loaded
            return loaded

    def detect(self, tenant: str, text: str) -> tuple[list[dict[str, Any]], str]:
        loaded = self._load(tenant)
        labels = store.labels(tenant)
        with loaded.lock:
            result = loaded.model.extract_entities(
                text,
                labels,
                include_spans=True,
                include_confidence=True,
            )
        entities = result.get("entities", {}) if isinstance(result, dict) else {}
        spans: list[dict[str, Any]] = []
        for label, values in entities.items():
            candidates = values if isinstance(values, list) else [values]
            for value in candidates:
                item = value if isinstance(value, dict) else {"text": value}
                entity_text = item.get("text")
                if not isinstance(entity_text, str) or not entity_text:
                    continue
                start, end = item.get("start"), item.get("end")
                if not isinstance(start, int) or not isinstance(end, int) or text[start:end] != entity_text:
                    spans.extend(
                        span
                        for span in self._find_all(text, entity_text, str(label), item.get("confidence", 0.5))
                        if span["confidence"] >= settings.threshold
                    )
                    continue
                confidence = self._confidence(item.get("confidence"))
                if confidence < settings.threshold:
                    continue
                spans.append(
                    {
                        "label": str(label),
                        "start": start,
                        "end": end,
                        "confidence": confidence,
                    }
                )
        return spans, loaded.version

    @staticmethod
    def _confidence(value: Any) -> float:
        try:
            return min(1.0, max(0.0, float(value)))
        except (TypeError, ValueError):
            return 0.5

    @classmethod
    def _find_all(cls, text: str, value: str, label: str, confidence: Any) -> list[dict[str, Any]]:
        found = []
        cursor = 0
        while (start := text.find(value, cursor)) >= 0:
            found.append(
                {"label": label, "start": start, "end": start + len(value), "confidence": cls._confidence(confidence)}
            )
            cursor = start + max(1, len(value))
        return found


detector: EntityDetector = GLiNER2Pool()
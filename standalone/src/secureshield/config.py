"""Standalone service settings, intentionally independent from the AgentMesh host."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_DIR.parent / ".env")
load_dotenv(PROJECT_DIR / ".env")


def _keys(name: str) -> frozenset[str]:
    return frozenset(value.strip() for value in os.getenv(name, "").split(",") if value.strip())


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development").lower())
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", str(PROJECT_DIR / "workspace"))).expanduser())
    models_dir: Path = field(default_factory=lambda: Path(os.getenv("MODELS_DIR", str(PROJECT_DIR / "models"))).expanduser())
    inference_api_keys: frozenset[str] = field(default_factory=lambda: _keys("INFERENCE_API_KEYS"))
    training_api_keys: frozenset[str] = field(default_factory=lambda: _keys("TRAINING_API_KEYS"))
    fernet_key: str = field(default_factory=lambda: os.getenv("FERNET_KEY", ""))
    base_model: str = field(default_factory=lambda: os.getenv("GLINER_BASE_MODEL", "fastino/gliner2-privacy-filter-PII-multi"))
    threshold: float = field(default_factory=lambda: float(os.getenv("GLINER_THRESHOLD", "0.5")))
    max_upload_bytes: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024)
    review_threshold: float = field(default_factory=lambda: float(os.getenv("REVIEW_THRESHOLD", "0.8")))
    gate_min_precision: float = field(default_factory=lambda: float(os.getenv("GATE_MIN_PRECISION", "0.85")))
    gate_min_recall: float = field(default_factory=lambda: float(os.getenv("GATE_MIN_RECALL", "0.9")))
    gate_min_eval_samples: int = field(default_factory=lambda: int(os.getenv("GATE_MIN_EVAL_SAMPLES", "10")))
    min_samples_for_split: int = field(default_factory=lambda: int(os.getenv("MIN_SAMPLES_FOR_SPLIT", "50")))
    require_active_model: bool = field(default_factory=lambda: os.getenv("REQUIRE_ACTIVE_MODEL", "false").lower() == "true")

    def validate(self) -> None:
        if self.app_env == "production":
            if not self.inference_api_keys or not self.training_api_keys:
                raise RuntimeError("Production requires separate INFERENCE_API_KEYS and TRAINING_API_KEYS")
            if not self.fernet_key:
                raise RuntimeError("Production requires FERNET_KEY for encrypted training samples")
        if not 0 <= self.threshold <= 1 or not 0 <= self.review_threshold <= 1:
            raise RuntimeError("Detection thresholds must be between 0 and 1")
        if not 0 <= self.gate_min_precision <= 1 or not 0 <= self.gate_min_recall <= 1:
            raise RuntimeError("Quality-gate thresholds must be between 0 and 1")
        if self.gate_min_eval_samples < 1 or self.min_samples_for_split < 1:
            raise RuntimeError("Training sample minimums must be positive")
        if self.max_upload_bytes <= 0:
            raise RuntimeError("MAX_UPLOAD_MB must be positive")


settings = Settings()
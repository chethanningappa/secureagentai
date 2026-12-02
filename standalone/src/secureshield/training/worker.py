"""Child process that trains, evaluates, and gates one tenant LoRA adapter."""

from __future__ import annotations

import hashlib
import logging
import sys
from typing import Any

from ..config import settings
from ..registry import registry
from ..storage import store

_LOGGER = logging.getLogger(__name__)


def _split(samples: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    train, validation, test = [], [], []
    for sample in samples:
        bucket = int(hashlib.sha256(sample["text"].encode("utf-8")).hexdigest()[:8], 16) % 10
        (train if bucket < 6 else validation if bucket < 8 else test).append(sample)
    return train, validation, test


def _score(model: Any, samples: list[dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    true_positive = false_positive = false_negative = 0
    label_counts: dict[str, list[int]] = {}
    for sample in samples:
        result = model.extract_entities(
            sample["text"], labels, include_spans=True, include_confidence=False
        ).get("entities", {})
        predicted = {
            (label, item.get("text") if isinstance(item, dict) else item)
            for label, values in result.items()
            for item in (values if isinstance(values, list) else [values])
            if isinstance(item.get("text") if isinstance(item, dict) else item, str)
        }
        expected = {(label, value) for label, values in sample["entities"].items() for value in values}
        true_positive += len(predicted & expected)
        false_positive += len(predicted - expected)
        false_negative += len(expected - predicted)
        for label in labels:
            label_expected = {value for entity_label, value in expected if entity_label == label}
            if label_expected:
                label_predicted = {value for entity_label, value in predicted if entity_label == label}
                counts = label_counts.setdefault(label, [0, 0])
                counts[0] += len(label_expected & label_predicted)
                counts[1] += len(label_expected)
    precision = true_positive / max(1, true_positive + false_positive)
    recall = true_positive / max(1, true_positive + false_negative)
    critical = {"aadhaar", "pan", "bank_account_number", "policy_number", "claim_number", "ifsc_code", "upi_id"}
    critical_recall = {
        label: correct / total for label, (correct, total) in label_counts.items() if label in critical and total
    }
    passed = (
        len(samples) >= settings.gate_min_eval_samples
        and precision >= settings.gate_min_precision
        and recall >= settings.gate_min_recall
        and all(value >= 0.9 for value in critical_recall.values())
    )
    return {
        "samples": len(samples),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "critical_label_recall": critical_recall,
        "gate_passed": passed,
    }


def run(tenant: str, job_id: str, version: str) -> None:
    lock_path = settings.models_dir / tenant / "training.lock"
    try:
        labels = store.labels(tenant)
        train, validation, test = _split(store.samples(tenant))
        minimum = settings.gate_min_eval_samples
        if len(train) < 2 or len(validation) < minimum or len(test) < minimum:
            store.update_job(tenant, job_id, "waiting_for_samples", "Not enough samples in deterministic train/validation/test splits")
            registry.update(tenant, version, "waiting_for_samples")
            return

        from gliner2 import AutoExtractor
        from gliner2.training.data import InputExample
        from gliner2.training.trainer import ExtractorTrainer, TrainingConfig

        examples = lambda rows: [
            InputExample(text=row["text"], entities=row["entities"], entity_descriptions=labels) for row in rows
        ]
        output_dir = registry.adapter_path(tenant, version)
        output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        model = AutoExtractor.from_pretrained(settings.base_model)
        config = TrainingConfig(
            output_dir=str(output_dir),
            num_epochs=5,
            batch_size=4,
            encoder_lr=1e-5,
            task_lr=5e-4,
            use_lora=True,
            lora_r=8,
            lora_alpha=16.0,
            lora_dropout=0.0,
            save_adapter_only=True,
        )
        trainer = ExtractorTrainer(model, config)
        trainer.train(train_data=examples(train), eval_data=examples(validation))
        candidates = [output_dir / "best", output_dir / "final", output_dir]
        adapter_dir = next((path for path in candidates if path.exists() and any(path.iterdir())), None)
        if adapter_dir is None:
            raise RuntimeError("Trainer did not produce an adapter")
        model.load_adapter(str(adapter_dir))
        metrics = _score(model, test, labels)
        registry.update(
            tenant,
            version,
            "evaluated" if metrics["gate_passed"] else "quality_gate_failed",
            gate_passed=metrics["gate_passed"],
            metrics=metrics,
            adapter_dir=str(adapter_dir),
        )
        store.update_job(
            tenant,
            job_id,
            "awaiting_approval" if metrics["gate_passed"] else "quality_gate_failed",
            "Holdout quality gate passed" if metrics["gate_passed"] else "Holdout quality gate did not pass",
        )
    except Exception as exc:
        _LOGGER.error("Training worker failed (%s)", type(exc).__name__)
        try:
            registry.update(tenant, version, "failed")
            store.update_job(tenant, job_id, "failed", "Training or evaluation failed; document content was not logged")
        except Exception as status_exc:
            _LOGGER.error("Could not persist training failure state (%s)", type(status_exc).__name__)
    finally:
        lock_path.unlink(missing_ok=True)


if __name__ == "__main__":
    run(*sys.argv[1:4])
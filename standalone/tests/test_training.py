import pytest

from secureshield.training.service import validate_sample


def test_reviewed_sample_requires_exact_quotes_and_fills_empty_labels() -> None:
    sample = validate_sample(
        {"text": "Policy POL-1", "entities": {"policy_number": ["POL-1"]}},
        {"policy_number": "Policy identifier", "pan": "Permanent Account Number"},
    )

    assert sample["entities"] == {"policy_number": ["POL-1"], "pan": []}
    assert sample["reviewed"] is True


def test_reviewed_sample_rejects_non_exact_quotes() -> None:
    with pytest.raises(ValueError, match="exact quote"):
        validate_sample(
            {"text": "Policy POL-1", "entities": {"policy_number": ["POL-2"]}},
            {"policy_number": "Policy identifier"},
        )


def test_reviewed_sample_rejects_unknown_labels() -> None:
    with pytest.raises(ValueError, match="Unknown label"):
        validate_sample(
            {"text": "POL-1", "entities": {"secret_id": ["POL-1"]}},
            {"policy_number": "Policy identifier"},
        )
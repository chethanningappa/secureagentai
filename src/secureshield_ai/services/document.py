from typing import TypedDict


class SecureShieldState(TypedDict):

    document_text: str

    detected_entities: list

    confidence: float

    risk_level: str

    review_required: bool

    sanitized_document: str

    review_status: str

    reviewer_feedback: str

    missed_entities: list
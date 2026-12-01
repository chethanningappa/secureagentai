from secureshield_ai.services.redaction_service import (
    RedactionService
)

redactor = RedactionService()


def redact_document(state):

    redacted = redactor.redact(
        state["document_text"],
        state["detected_entities"]
    )

    return {
        "sanitized_document": redacted
    }
from datetime import datetime

from secureshield_ai.storage.audit_store import (
    AuditStore
)

store = AuditStore()


def save_audit(state):

    entities = state.get(
        "detected_entities",
        []
    )

    counts = {}

    for entity in entities:

        label = entity["label"]

        counts[label] = (
            counts.get(label, 0)
            + 1
        )

    for entity_type, count in counts.items():

        store.save({
            "timestamp":
                datetime.utcnow().isoformat(),

            "document_type":
                state.get(
                    "document_type",
                    "UNKNOWN"
                ),

            "business_unit":
                state.get(
                    "business_unit",
                    "UNKNOWN"
                ),

            "entity_type":
                entity_type,

            "entity_count":
                count,

            "risk_level":
                state["risk_level"],

            "review_status":
                state["review_status"]
        })

    return {}
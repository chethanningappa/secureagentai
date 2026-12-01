from secureshield_ai.storage.feedback_store import (
    FeedbackStore
)

store = FeedbackStore()


def record_feedback(state):

    if not state.get("reviewer_feedback"):

        return {}

    feedback = {
        "comments": state["reviewer_feedback"],
        "missed_entities": state.get(
            "missed_entities",
            []
        )
    }

    store.save(feedback)

    return {}
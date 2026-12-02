def review_document(state):

    if state["review_required"]:

        return {
            "review_status": "PENDING_HUMAN_REVIEW"
        }

    return {
        "review_status": "AUTO_APPROVED"
    }
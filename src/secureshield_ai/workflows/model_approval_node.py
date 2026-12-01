def approve_model(state):

    score = state[
        "evaluation_score"
    ]

    approved = score > 0.90

    return {
        "approved":
            approved
    }
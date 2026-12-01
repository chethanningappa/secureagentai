def train_gliner(state):

    examples = state[
        "training_examples"
    ]

    print(
        f"Training with "
        f"{len(examples)} examples"
    )

    return {
        "model_version":
            "gliner-v2"
    }
from secureshield_ai.storage.training_store import (
    TrainingStore
)

store = TrainingStore()


def create_training_data(state):

    annotations = state.get(
        "approved_annotations",
        []
    )

    for item in annotations:

        store.append(item)

    return {}
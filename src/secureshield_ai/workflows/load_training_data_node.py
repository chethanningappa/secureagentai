from secureshield_ai.services.training_service import (
    TrainingService
)

service = TrainingService()


def load_training_data(state):

    examples = service.load_examples()

    return {
        "training_examples":
            examples
    }
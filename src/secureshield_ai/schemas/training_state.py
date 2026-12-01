from typing import TypedDict


class TrainingState(TypedDict):

    training_examples: list

    model_version: str

    evaluation_score: float

    approved: bool
    
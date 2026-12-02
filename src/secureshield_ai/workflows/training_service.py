import json


class TrainingService:

    def load_examples(
        self,
        path="training_data.jsonl"
    ):

        dataset = []

        with open(
            path,
            "r",
            encoding="utf-8"
        ) as f:

            for line in f:

                dataset.append(
                    json.loads(line)
                )

        return dataset
import json
from pathlib import Path


class TrainingStore:

    FILE = "training_data.jsonl"

    def append(self, record):

        with open(
            self.FILE,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(
                json.dumps(record)
            )

            f.write("\n")
import json
from pathlib import Path


class FeedbackStore:

    FILE = "feedback.json"

    def save(self, feedback):

        path = Path(self.FILE)

        data = []

        if path.exists():

            with open(path, "r") as f:
                data = json.load(f)

        data.append(feedback)

        with open(path, "w") as f:
            json.dump(data, f, indent=2)
import json


class ModelRegistry:

    FILE = "models.json"

    def register(
        self,
        version,
        score
    ):

        payload = {
            "version":
                version,

            "score":
                score
        }

        with open(
            self.FILE,
            "a"
        ) as f:

            f.write(
                json.dumps(payload)
            )

            f.write("\n")
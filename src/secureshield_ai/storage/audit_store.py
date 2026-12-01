import json
from pathlib import Path


class AuditStore:

    FILE = "audit_events.json"

    def save(self, event):

        path = Path(self.FILE)

        data = []

        if path.exists():

            with open(path, "r") as f:
                data = json.load(f)

        data.append(event)

        with open(path, "w") as f:
            json.dump(
                data,
                f,
                indent=2
            )

    def load(self):

        path = Path(self.FILE)

        if not path.exists():
            return []

        with open(path, "r") as f:
            return json.load(f)
import json
from pathlib import Path


class RuleStore:

    FILE = "rules.json"

    def save_rule(self, rule):

        path = Path(self.FILE)

        rules = []

        if path.exists():

            with open(path, "r") as f:
                rules = json.load(f)

        rules.append(rule)

        with open(path, "w") as f:
            json.dump(
                rules,
                f,
                indent=2
            )
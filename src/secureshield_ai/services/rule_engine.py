import re

from secureshield_ai.storage.rule_store import (
    RuleStore
)

store = RuleStore()


class RuleEngine:

    def detect(self, text):

        entities = []

        rules = store.load_rules()

        for rule in rules:

            pattern = rule[
                "regex_pattern"
            ]

            for match in re.finditer(
                pattern,
                text
            ):

                entities.append({
                    "label":
                        rule["entity_type"],

                    "text":
                        match.group()
                })

        return entities
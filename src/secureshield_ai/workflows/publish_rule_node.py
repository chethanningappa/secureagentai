from secureshield_ai.storage.rule_store import (
    RuleStore
)

store = RuleStore()


def publish_rules(state):

    for rule in state[
        "approved_rules"
    ]:

        if rule.get("approved"):

            store.save_rule(rule)

    return {}
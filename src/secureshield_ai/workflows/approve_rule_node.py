def approve_rule(state):

    approved_rules = []

    candidate_rules = state[
        "generated_rules"
    ]

    for rule in candidate_rules:

        rule["approved"] = False

        approved_rules.append(rule)

    return {
        "approved_rules": approved_rules
    }
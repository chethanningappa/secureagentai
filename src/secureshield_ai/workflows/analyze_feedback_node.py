def analyze_feedback(state):

    missed = state.get(
        "missed_entities",
        []
    )

    entity_groups = {}

    for entity in missed:

        entity_type = entity["entity_type"]

        entity_groups.setdefault(
            entity_type,
            []
        ).append(
            entity["text"]
        )

    return {
        "entity_groups": entity_groups
    }
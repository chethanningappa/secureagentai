from secureshield_ai.services.gemini_service import (
    GeminiService
)

gemini = GeminiService(
    api_key="YOUR_API_KEY"
)


def generate_rule(state):

    generated_rules = []

    groups = state["entity_groups"]

    for entity_type, examples in groups.items():

        suggestion = gemini.generate_rule(
            entity_type,
            examples
        )

        generated_rules.append({
            "entity": entity_type,
            "suggestion": suggestion
        })

    return {
        "generated_rules": generated_rules
    }
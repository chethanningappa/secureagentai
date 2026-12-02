from secureshield_ai.services.gliner_service import GLiNERService

gliner = GLiNERService()


def detect_entities(state):

    text = state["document_text"]

    entities = gliner.detect(text)

    return {
        "detected_entities": entities
    }
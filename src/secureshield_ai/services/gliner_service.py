from gliner import GLiNER


class GLiNERService:

    def __init__(self):

        self.model = GLiNER.from_pretrained(
            "urchade/gliner_multi-v2.1"
        )

        self.labels = [
            "person name",
            "email address",
            "phone number",
            "PAN number",
            "policy number",
            "claim number"
        ]

    def detect(self, text):

        return self.model.predict_entities(
            text,
            self.labels,
            threshold=0.5
        )
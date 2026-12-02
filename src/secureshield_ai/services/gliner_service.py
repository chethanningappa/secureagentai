import os

from gliner import GLiNER

from secureshield_ai.config import PROJECT_DIR
from secureshield_ai.services.model_path import resolve_gliner_model_path


class GLiNERService:

    def __init__(self):
        model_path = resolve_gliner_model_path(PROJECT_DIR, os.getenv("GLINER_MODEL_PATH"))
        self.model = GLiNER.from_pretrained(str(model_path))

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
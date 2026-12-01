class RedactionService:

    def redact(self, text, entities):

        redacted = text

        for entity in entities:

            value = entity["text"]

            redacted = redacted.replace(
                value,
                "[REDACTED]"
            )

        return redacted

class RiskService:

    HIGH_RISK = [
        "PAN number",
        "bank account number",
        "claim number",
        "policy number"
    ]

    def assess(self, entities):

        for entity in entities:

            if entity["label"] in self.HIGH_RISK:

                return {
                    "risk_level": "HIGH",
                    "review_required": True
                }

        return {
            "risk_level": "LOW",
            "review_required": False
        }
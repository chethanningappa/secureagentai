from secureshield_ai.services.dashboard_service import (
    DashboardService
)

from secureshield_ai.services.gemini_service import (
    GeminiService
)


class SecurityInsightService:

    def __init__(self):

        self.dashboard = DashboardService()

        self.gemini = GeminiService(
            api_key="YOUR_GEMINI_KEY"
        )

    def generate_ciso_summary(self):

        entities = (
            self.dashboard.top_entities()
        )

        prompt = f"""
You are a CISO advisor.

Analyze security leakage patterns.

Data:

{entities}

Provide:

1. Top Risks
2. Root Cause Hypothesis
3. Control Improvements
4. Executive Summary
"""

        result = self.gemini.client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        return result.text
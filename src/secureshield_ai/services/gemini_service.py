from google import genai


class GeminiService:

    def __init__(self, api_key: str):

        self.client = genai.Client(
            api_key=api_key
        )

    def generate_rule(
        self,
        entity_type,
        examples
    ):

        prompt = f"""
You are a data privacy engineer.

Entity Type:
{entity_type}

Missed Examples:
{examples}

Suggest:

1. Regex Pattern
2. Detection Reasoning
3. Expected Confidence

Return JSON.
"""

        response = self.client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        return response.text
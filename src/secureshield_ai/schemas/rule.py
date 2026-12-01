from pydantic import BaseModel


class RuleSuggestion(BaseModel):

    entity_type: str

    regex_pattern: str

    reasoning: str

    confidence: float

    approved: bool = False
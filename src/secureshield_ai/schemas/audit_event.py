from pydantic import BaseModel
from datetime import datetime


class AuditEvent(BaseModel):

    timestamp: str

    document_type: str

    business_unit: str

    risk_level: str

    review_status: str

    entity_type: str

    entity_count: int
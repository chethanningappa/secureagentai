from fastapi import APIRouter

from secureshield_ai.services.security_insight_service import (
    SecurityInsightService
)

router = APIRouter()

service = SecurityInsightService()


@router.get("/ciso-summary")

def ciso_summary():

    return {
        "recommendation":
            service.generate_ciso_summary()
    }
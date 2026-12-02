from fastapi import APIRouter

from secureshield_ai.services.dashboard_service import (
    DashboardService
)

router = APIRouter()

dashboard = DashboardService()


@router.get("/dashboard")

def dashboard_summary():

    return {
        "top_entities":
            dashboard.top_entities(),

        "top_business_units":
            dashboard.top_business_units()
    }
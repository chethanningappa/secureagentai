from secureshield_ai.services.risk_service import RiskService

risk_service = RiskService()


def assess_risk(state):

    result = risk_service.assess(
        state["detected_entities"]
    )

    return result
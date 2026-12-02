from langgraph.graph import (
    StateGraph,
    START,
    END
)

from secureshield_ai.schemas.training_state import (
    TrainingState
)

graph = StateGraph(
    TrainingState
)
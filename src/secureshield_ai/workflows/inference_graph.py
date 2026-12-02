from langgraph.graph import (
    StateGraph,
    START,
    END
)
from secureshield_ai.workflows.review_node import (
    review_document
)

from secureshield_ai.workflows.feedback_node import (
    record_feedback
)
from secureshield_ai.schemas.document import (
    SecureShieldState
)

from secureshield_ai.workflows.detect_node import (
    detect_entities
)

from secureshield_ai.workflows.risk_node import (
    assess_risk
)

from secureshield_ai.workflows.redaction_node import (
    redact_document
)

graph = StateGraph(
    SecureShieldState
)

graph.add_node(
    "detect_entities",
    detect_entities
)

graph.add_node(
    "assess_risk",
    assess_risk
)

graph.add_node(
    "redact_document",
    redact_document
)

graph.add_edge(
    START,
    "detect_entities"
)

graph.add_edge(
    "detect_entities",
    "assess_risk"
)

# graph.add_edge(
#     "assess_risk",
#     "redact_document"
# )

graph.add_edge(
    "assess_risk",
    "review_document"
)

graph.add_edge(
    "review_document",
    "redact_document"
)

graph.add_edge(
    "redact_document",
    "record_feedback"
)

graph.add_edge(
    "record_feedback",
    END
)

graph.add_edge(
    "redact_document",
    END
)

graph.add_node(
    "review_document",
    review_document
)

graph.add_node(
    "record_feedback",
    record_feedback
)

app = graph.compile()
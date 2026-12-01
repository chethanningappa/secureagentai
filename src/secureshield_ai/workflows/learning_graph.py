from langgraph.graph import (
    StateGraph,
    START,
    END
)

from secureshield_ai.workflows.analyze_feedback_node import (
    analyze_feedback
)

from secureshield_ai.workflows.generate_rule_node import (
    generate_rule
)

from secureshield_ai.workflows.approve_rule_node import (
    approve_rule
)

from secureshield_ai.workflows.publish_rule_node import (
    publish_rules
)

graph = StateGraph(dict)

graph.add_node(
    "analyze_feedback",
    analyze_feedback
)

graph.add_node(
    "generate_rule",
    generate_rule
)

graph.add_node(
    "approve_rule",
    approve_rule
)

graph.add_node(
    "publish_rules",
    publish_rules
)

graph.add_edge(
    START,
    "analyze_feedback"
)

graph.add_edge(
    "analyze_feedback",
    "generate_rule"
)

graph.add_edge(
    "generate_rule",
    "approve_rule"
)

graph.add_edge(
    "approve_rule",
    "publish_rules"
)

graph.add_edge(
    "publish_rules",
    END
)

learning_app = graph.compile()
"""LangGraph inference pipeline with privacy-safe per-node progress events."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .config import settings
from .detector import EntityDetector, detector
from .schemas import ProtectRequest, ProtectResponse

_CRITICAL = {"aadhaar", "pan", "bank_account_number", "policy_number", "claim_number", "ifsc_code", "upi_id"}

_POLICY_IDENTIFIER_RE = re.compile(
    r"""
    (?<![\w])
    (?:
        policy(?:\s+(?:number|no\.?|\#|id))?
        |(?:reference|ref)\s+(?:number|no\.?|\#|id)?
        |client(?:\s+customer)?\s+policy(?:\s+(?:number|no\.?|\#|id))?
        |customer(?:\s+(?:policy|number|no\.?|\#|id))
    )
    (?:
        \s*(?:is|=|:|\#|-)?\s*
    )
    (?P<value>[A-Z0-9][A-Z0-9./_-]{3,34})
    (?![A-Z0-9./_-])
    """,
    re.IGNORECASE | re.VERBOSE,
)


def detect_policy_identifiers(text: str) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    for match in _POLICY_IDENTIFIER_RE.finditer(text):
        value = match.group("value")
        if not any(character.isdigit() for character in value):
            continue
        start = match.start("value")
        end = match.end("value")
        spans.append(
            {
                "label": "policy_number",
                "start": start,
                "end": end,
                "confidence": 0.99,
            }
        )
    return spans


class FlowState(TypedDict, total=False):
    tenant: str
    text: str
    policy: str
    include_values: bool
    entities: list[dict[str, Any]]
    model_version: str
    risk_score: float
    decision: str
    sanitized_text: str | None


def _graph(detector_impl: EntityDetector):
    def detect_node(state: FlowState) -> dict[str, Any]:
        entities, version = detector_impl.detect(state["tenant"], state["text"])
        regex_entities = [
            regex_entity
            for regex_entity in detect_policy_identifiers(state["text"])
            if not any(
                regex_entity["start"] < model_entity["end"] and model_entity["start"] < regex_entity["end"]
                for model_entity in entities
            )
        ]
        entities = [*entities, *regex_entities]
        return {"entities": entities, "model_version": version}

    def reconcile_node(state: FlowState) -> dict[str, Any]:
        text = state["text"]
        candidates = [
            item
            for item in state.get("entities", [])
            if 0 <= item["start"] < item["end"] <= len(text)
        ]
        candidates.sort(key=lambda item: (-item["confidence"], item["start"], -(item["end"] - item["start"])))
        accepted: list[dict[str, Any]] = []
        for item in candidates:
            if text[item["start"] : item["end"]] and not any(
                item["start"] < current["end"] and current["start"] < item["end"] for current in accepted
            ):
                accepted.append(item)
        return {"entities": sorted(accepted, key=lambda item: item["start"])}

    def risk_node(state: FlowState) -> dict[str, Any]:
        entities = state.get("entities", [])
        if not entities:
            score = 0.0
        else:
            critical_count = sum(item["label"] in _CRITICAL for item in entities)
            low_confidence = any(item["confidence"] < settings.review_threshold for item in entities)
            score = min(1.0, 0.25 + 0.12 * len(entities) + 0.2 * critical_count + (0.25 if low_confidence else 0))
        return {"risk_score": round(score, 4)}

    def decision_node(state: FlowState) -> dict[str, Any]:
        entities = state.get("entities", [])
        policy = state.get("policy", "mask")
        if policy == "block":
            return {"decision": "BLOCK", "sanitized_text": None}
        if policy == "review" or any(item["confidence"] < settings.review_threshold for item in entities):
            return {"decision": "REVIEW" if entities else "ALLOW", "sanitized_text": None if entities else state["text"]}
        if not entities:
            return {"decision": "ALLOW", "sanitized_text": state["text"]}
        sanitized = state["text"]
        for item in reversed(entities):
            sanitized = sanitized[: item["start"]] + f"<{item['label'].upper()}>" + sanitized[item["end"] :]
        return {"decision": "MASK", "sanitized_text": sanitized}

    builder = StateGraph(FlowState)
    builder.add_node("detect", detect_node)
    builder.add_node("reconcile", reconcile_node)
    builder.add_node("risk", risk_node)
    builder.add_node("decision", decision_node)
    builder.add_edge(START, "detect")
    builder.add_edge("detect", "reconcile")
    builder.add_edge("reconcile", "risk")
    builder.add_edge("risk", "decision")
    builder.add_edge("decision", END)
    return builder.compile()


def _response(state: FlowState, request: ProtectRequest) -> ProtectResponse:
    spans = []
    for item in state.get("entities", []):
        span = {**item}
        if request.include_values:
            span["text"] = request.text[item["start"] : item["end"]]
        spans.append(span)
    return ProtectResponse(
        decision=state["decision"],
        sanitized_text=state.get("sanitized_text"),
        entities=spans,
        risk_score=state.get("risk_score", 0.0),
        model_version=state.get("model_version", "base"),
        source_text=request.text if request.return_source else None,
    )


async def protect(request: ProtectRequest, detector_impl: EntityDetector = detector) -> ProtectResponse:
    state: FlowState = {
        "tenant": request.tenant_id,
        "text": request.text,
        "policy": request.policy,
        "include_values": request.include_values,
    }
    result = await _graph(detector_impl).ainvoke(state)
    return _response(result, request)


async def protect_events(
    request: ProtectRequest, detector_impl: EntityDetector = detector
) -> AsyncIterator[dict[str, Any]]:
    state: FlowState = {
        "tenant": request.tenant_id,
        "text": request.text,
        "policy": request.policy,
        "include_values": request.include_values,
    }
    graph = _graph(detector_impl)
    final_state = state.copy()
    async for update in graph.astream(state, stream_mode="updates"):
        name, result = next(iter(update.items()))
        final_state.update(result)
        event: dict[str, Any] = {"node": name, "status": "complete"}
        if name == "detect":
            event["entity_count"] = len(result.get("entities", []))
            event["model_version"] = result.get("model_version", "base")
        elif name == "reconcile":
            event["entity_count"] = len(result.get("entities", []))
        elif name == "risk":
            event["risk_score"] = result["risk_score"]
        elif name == "decision":
            event["decision"] = result["decision"]
        yield event
    yield {"node": "complete", "status": "complete", "result": _response(final_state, request).model_dump()}
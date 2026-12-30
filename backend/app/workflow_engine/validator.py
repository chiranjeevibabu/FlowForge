from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Dict, List
from urllib.parse import urlparse

from croniter import croniter

from app.schemas.workflow import ValidationIssue, ValidationResult
from app.workflow_engine.registry import NODE_REGISTRY, TRIGGER_NODE_TYPES


def validate_workflow_definition(definition: Dict[str, Any]) -> ValidationResult:
    """Validate workflow graph structure, node configs, and compute topological execution order."""
    issues: List[ValidationIssue] = []
    nodes = definition.get("nodes") or []
    edges = definition.get("edges") or []

    if not isinstance(nodes, list) or not isinstance(edges, list):
        return ValidationResult(
            valid=False,
            issues=[
                ValidationIssue(
                    level="error",
                    code="INVALID_DEFINITION",
                    message="Workflow definition must contain 'nodes' and 'edges' arrays.",
                )
            ],
            execution_order=[],
        )

    if len(nodes) == 0:
        issues.append(
            ValidationIssue(
                level="error",
                code="EMPTY_WORKFLOW",
                message="Workflow must contain at least one node.",
            )
        )
        return ValidationResult(valid=False, issues=issues, execution_order=[])

    node_map: Dict[str, Dict[str, Any]] = {}
    trigger_count = 0

    for node in nodes:
        node_id = str(node.get("id", "")).strip()
        if not node_id:
            issues.append(ValidationIssue(level="error", code="MISSING_NODE_ID", message="A node is missing an ID."))
            continue
        if node_id in node_map:
            issues.append(
                ValidationIssue(
                    level="error",
                    code="DUPLICATE_NODE_ID",
                    message=f"Duplicate node ID '{node_id}'.",
                    node_id=node_id,
                )
            )
            continue
        node_map[node_id] = node

        data = node.get("data") or {}
        node_type = str(data.get("nodeType") or node.get("type") or "").strip()
        if node_type not in NODE_REGISTRY:
            issues.append(
                ValidationIssue(
                    level="error",
                    code="UNKNOWN_NODE_TYPE",
                    message=f"Unsupported node type '{node_type}'.",
                    node_id=node_id,
                )
            )
            continue

        if node_type in TRIGGER_NODE_TYPES:
            trigger_count += 1

        config = data.get("config") or {}
        label = str(data.get("label") or NODE_REGISTRY[node_type]["name"])

        if node_type == "scheduled_trigger":
            cron_expr = str(config.get("cron", "")).strip()
            if not cron_expr:
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="MISSING_CRON",
                        message=f"'{label}' requires a cron expression.",
                        node_id=node_id,
                    )
                )
            elif not croniter.is_valid(cron_expr):
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="INVALID_CRON",
                        message=f"'{label}' has an invalid cron expression: '{cron_expr}'.",
                        node_id=node_id,
                    )
                )

        elif node_type == "http_request":
            url = str(config.get("url", "")).strip()
            if not url:
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="MISSING_URL",
                        message=f"'{label}' requires a target URL.",
                        node_id=node_id,
                    )
                )
            elif "{{" not in url:
                parsed = urlparse(url)
                if parsed.scheme not in ("http", "https") or not parsed.hostname:
                    issues.append(
                        ValidationIssue(
                            level="error",
                            code="INVALID_URL",
                            message=f"'{label}' URL must start with http:// or https://.",
                            node_id=node_id,
                        )
                    )

        elif node_type == "email":
            to_addr = str(config.get("to", "")).strip()
            subject = str(config.get("subject", "")).strip()
            if not to_addr:
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="MISSING_RECIPIENT",
                        message=f"'{label}' requires a recipient email address.",
                        node_id=node_id,
                    )
                )
            if not subject:
                issues.append(
                    ValidationIssue(
                        level="warning",
                        code="MISSING_SUBJECT",
                        message=f"'{label}' has an empty email subject.",
                        node_id=node_id,
                    )
                )

        elif node_type == "notification":
            if not str(config.get("title", "")).strip() or not str(config.get("message", "")).strip():
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="MISSING_NOTIFICATION_CONTENT",
                        message=f"'{label}' requires both a title and a message.",
                        node_id=node_id,
                    )
                )

        elif node_type == "delay":
            try:
                sec = float(config.get("seconds", 0))
                if sec < 0 or sec > 60:
                    issues.append(
                        ValidationIssue(
                            level="error",
                            code="INVALID_DELAY",
                            message=f"'{label}' delay must be between 0 and 60 seconds.",
                            node_id=node_id,
                        )
                    )
            except (TypeError, ValueError):
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="INVALID_DELAY",
                        message=f"'{label}' delay must be a number.",
                        node_id=node_id,
                    )
                )

        elif node_type == "if_else":
            if not str(config.get("left", "")).strip():
                issues.append(
                    ValidationIssue(
                        level="error",
                        code="MISSING_CONDITION",
                        message=f"'{label}' requires a field or expression to evaluate.",
                        node_id=node_id,
                    )
                )

    if trigger_count == 0:
        issues.append(
            ValidationIssue(
                level="error",
                code="MISSING_TRIGGER",
                message="Workflow must include at least one trigger node (Manual, Webhook, or Scheduled).",
            )
        )
    elif trigger_count > 1:
        issues.append(
            ValidationIssue(
                level="warning",
                code="MULTIPLE_TRIGGERS",
                message="Workflow has multiple trigger nodes. Execution starts from the matching trigger.",
            )
        )

    # Validate edges & build adjacency graph
    adj: Dict[str, List[str]] = defaultdict(list)
    indegree: Dict[str, int] = {nid: 0 for nid in node_map}
    has_incoming = set()
    has_outgoing = set()

    for edge in edges:
        src = str(edge.get("source", "")).strip()
        tgt = str(edge.get("target", "")).strip()
        if src not in node_map or tgt not in node_map:
            issues.append(
                ValidationIssue(
                    level="error",
                    code="DANGLING_EDGE",
                    message=f"Connection references a missing node ('{src}' -> '{tgt}').",
                )
            )
            continue
        if src == tgt:
            issues.append(
                ValidationIssue(
                    level="error",
                    code="SELF_LOOP",
                    message=f"Node '{src}' cannot connect to itself.",
                    node_id=src,
                )
            )
            continue
        adj[src].append(tgt)
        indegree[tgt] += 1
        has_outgoing.add(src)
        has_incoming.add(tgt)

    # Disconnected node warnings
    if len(node_map) > 1:
        for nid, node in node_map.items():
            if nid not in has_incoming and nid not in has_outgoing:
                label = str((node.get("data") or {}).get("label") or nid)
                issues.append(
                    ValidationIssue(
                        level="warning",
                        code="DISCONNECTED_NODE",
                        message=f"Node '{label}' is not connected to any other node.",
                        node_id=nid,
                    )
                )

    # Topological sort (Kahn's algorithm) for cycle detection + execution order
    queue = deque(sorted([nid for nid, deg in indegree.items() if deg == 0]))
    execution_order: List[str] = []
    while queue:
        current = queue.popleft()
        execution_order.append(current)
        for nxt in adj.get(current, []):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    if len(execution_order) != len(node_map):
        cycle_nodes = [nid for nid, deg in indegree.items() if deg > 0]
        issues.append(
            ValidationIssue(
                level="error",
                code="CYCLE_DETECTED",
                message=f"Workflow contains a cycle involving nodes: {', '.join(cycle_nodes[:5])}. Cycles are not supported.",
                node_id=cycle_nodes[0] if cycle_nodes else None,
            )
        )

    valid = not any(issue.level == "error" for issue in issues)
    return ValidationResult(valid=valid, issues=issues, execution_order=execution_order)

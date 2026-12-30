from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.redaction import redact_data, redact_text
from app.models.execution import ExecutionLog, NodeExecutionResult, WorkflowExecution
from app.models.workflow import Workflow
from app.models.workspace import Workspace
from app.websocket.manager import ws_manager
from app.workflow_engine.executors import NODE_EXECUTORS, NodeExecContext, NodeExecutionError
from app.workflow_engine.registry import NODE_REGISTRY, TRIGGER_NODE_TYPES
from app.workflow_engine.validator import validate_workflow_definition


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _add_log(
    db: Session,
    execution_id: str,
    level: str,
    message: str,
    *,
    node_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    known_secrets: Optional[List[str]] = None,
) -> ExecutionLog:
    log = ExecutionLog(
        execution_id=execution_id,
        node_id=node_id,
        level=level,
        message=redact_text(message, known_secrets),
        metadata_json=redact_data(metadata, known_secrets=known_secrets) if metadata else None,
    )
    db.add(log)
    db.flush()
    return log


async def _emit(workspace_id: str, event: str, payload: Dict[str, Any]) -> None:
    await ws_manager.broadcast_to_workspace(
        workspace_id,
        {
            "event": event,
            "timestamp": _utcnow().isoformat(),
            **payload,
        },
    )


def _select_trigger_nodes(
    node_map: Dict[str, Dict[str, Any]],
    trigger_type: str,
) -> Set[str]:
    desired_node_type = {
        "manual": "manual_trigger",
        "webhook": "webhook_trigger",
        "schedule": "scheduled_trigger",
        "retry": None,
    }.get(trigger_type)

    all_triggers = [
        nid
        for nid, n in node_map.items()
        if str((n.get("data") or {}).get("nodeType") or n.get("type") or "") in TRIGGER_NODE_TYPES
    ]
    if desired_node_type:
        matching = [
            nid
            for nid in all_triggers
            if str((node_map[nid].get("data") or {}).get("nodeType") or node_map[nid].get("type") or "")
            == desired_node_type
        ]
        if matching:
            return set(matching)
    # Fallback: start from all trigger nodes (allows manual test run of webhook/scheduled workflows)
    return set(all_triggers)


async def run_workflow_execution(
    execution_id: str,
    *,
    db_session: Optional[Session] = None,
) -> WorkflowExecution:
    """Execute a persisted WorkflowExecution end-to-end with live WebSocket telemetry."""
    owns_db = db_session is None
    db = db_session or SessionLocal()
    settings = get_settings()

    try:
        execution = db.query(WorkflowExecution).filter(WorkflowExecution.id == execution_id).first()
        if not execution:
            raise ValueError(f"Execution '{execution_id}' not found.")

        workflow = db.query(Workflow).filter(Workflow.id == execution.workflow_id).first()
        if not workflow:
            execution.status = "failed"
            execution.error_message = "Associated workflow no longer exists."
            execution.completed_at = _utcnow()
            db.commit()
            return execution

        workspace = db.query(Workspace).filter(Workspace.id == execution.workspace_id).first()
        timeout_seconds = (
            workspace.default_timeout_seconds if workspace else settings.default_execution_timeout_seconds
        )

        definition = workflow.definition or {"nodes": [], "edges": []}
        validation = validate_workflow_definition(definition)
        if not validation.valid:
            err_msg = "; ".join(i.message for i in validation.issues if i.level == "error")
            execution.status = "failed"
            execution.started_at = _utcnow()
            execution.completed_at = _utcnow()
            execution.duration_ms = 0
            execution.error_message = f"Validation failed: {err_msg}"
            _add_log(db, execution.id, "error", execution.error_message)
            db.commit()
            await _emit(
                execution.workspace_id,
                "execution_failed",
                {
                    "execution_id": execution.id,
                    "workflow_id": workflow.id,
                    "status": "failed",
                    "error": execution.error_message,
                },
            )
            return execution

        start_perf = time.perf_counter()
        execution.status = "running"
        execution.started_at = _utcnow()
        workflow.last_executed_at = execution.started_at
        _add_log(
            db,
            execution.id,
            "info",
            f"Started '{workflow.name}' execution via {execution.trigger_type} trigger.",
        )
        db.commit()

        await _emit(
            execution.workspace_id,
            "execution_started",
            {
                "execution_id": execution.id,
                "workflow_id": workflow.id,
                "workflow_name": workflow.name,
                "trigger_type": execution.trigger_type,
                "status": "running",
            },
        )

        nodes = definition.get("nodes") or []
        edges = definition.get("edges") or []
        node_map: Dict[str, Dict[str, Any]] = {str(n["id"]): n for n in nodes}

        outgoing_edges: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        incoming_edges: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for edge in edges:
            src = str(edge.get("source"))
            tgt = str(edge.get("target"))
            outgoing_edges[src].append(edge)
            incoming_edges[tgt].append(edge)

        active_nodes: Set[str] = _select_trigger_nodes(node_map, execution.trigger_type)
        # If there are no edges and single trigger, active_nodes already contains it.
        node_outputs: Dict[str, Dict[str, Any]] = {}
        variables: Dict[str, Any] = {}
        known_secrets: List[str] = []
        last_output: Dict[str, Any] = {}
        failed_error: Optional[str] = None
        execution_status = "completed"

        async def _execute_dag() -> None:
            nonlocal last_output, failed_error, execution_status

            for order_idx, node_id in enumerate(validation.execution_order):
                node = node_map[node_id]
                data = node.get("data") or {}
                node_type = str(data.get("nodeType") or node.get("type") or "")
                node_meta = NODE_REGISTRY.get(node_type, {})
                node_label = str(data.get("label") or node_meta.get("name") or node_id)
                config = data.get("config") or {}

                # Check if node is reachable along active execution paths
                is_active = node_id in active_nodes
                if not is_active:
                    skipped_res = NodeExecutionResult(
                        execution_id=execution.id,
                        node_id=node_id,
                        node_type=node_type,
                        node_label=node_label,
                        status="skipped",
                        started_at=_utcnow(),
                        completed_at=_utcnow(),
                        duration_ms=0,
                        execution_order=order_idx,
                    )
                    db.add(skipped_res)
                    _add_log(
                        db,
                        execution.id,
                        "info",
                        f"Skipped '{node_label}' (branch not taken or unreachable).",
                        node_id=node_id,
                    )
                    db.commit()
                    await _emit(
                        execution.workspace_id,
                        "node_skipped",
                        {
                            "execution_id": execution.id,
                            "workflow_id": workflow.id,
                            "node_id": node_id,
                            "node_label": node_label,
                            "status": "skipped",
                        },
                    )
                    continue

                # Gather upstream inputs from executed predecessors
                upstream_outputs: List[Dict[str, Any]] = []
                for edge in incoming_edges.get(node_id, []):
                    src_id = str(edge.get("source"))
                    if src_id in node_outputs:
                        upstream_outputs.append(node_outputs[src_id])

                node_input: Dict[str, Any]
                if node_type in TRIGGER_NODE_TYPES:
                    node_input = execution.input_data or {}
                elif len(upstream_outputs) == 1:
                    node_input = upstream_outputs[0]
                elif len(upstream_outputs) > 1:
                    combined: Dict[str, Any] = {}
                    for up in upstream_outputs:
                        if isinstance(up, dict):
                            combined.update(up)
                    node_input = combined
                else:
                    node_input = execution.input_data or {}

                node_res = NodeExecutionResult(
                    execution_id=execution.id,
                    node_id=node_id,
                    node_type=node_type,
                    node_label=node_label,
                    status="running",
                    input_data=redact_data(node_input, known_secrets=known_secrets),
                    started_at=_utcnow(),
                    execution_order=order_idx,
                )
                db.add(node_res)
                db.commit()

                await _emit(
                    execution.workspace_id,
                    "node_running",
                    {
                        "execution_id": execution.id,
                        "workflow_id": workflow.id,
                        "node_id": node_id,
                        "node_label": node_label,
                        "status": "running",
                    },
                )

                node_start_perf = time.perf_counter()
                workflow_context: Dict[str, Any] = {
                    "input": execution.input_data or {},
                    "json": node_input,
                    "prev": node_input,
                    "vars": variables,
                    "nodes": node_outputs,
                }
                executor_fn = NODE_EXECUTORS.get(node_type)
                if not executor_fn:
                    raise NodeExecutionError(f"No executor registered for node type '{node_type}'.")

                ctx = NodeExecContext(
                    db=db,
                    workspace_id=execution.workspace_id,
                    workflow_id=workflow.id,
                    execution_id=execution.id,
                    node_id=node_id,
                    node_type=node_type,
                    node_label=node_label,
                    config=config,
                    input_data=node_input,
                    upstream_outputs=upstream_outputs,
                    workflow_context=workflow_context,
                    variables=variables,
                    known_secrets=known_secrets,
                )

                try:
                    result = await asyncio.wait_for(
                        executor_fn(ctx),
                        timeout=settings.default_node_timeout_seconds,
                    )
                except asyncio.TimeoutError:
                    msg = f"Node '{node_label}' timed out after {settings.default_node_timeout_seconds}s."
                    node_res.status = "failed"
                    node_res.error_message = msg
                    node_res.completed_at = _utcnow()
                    node_res.duration_ms = int((time.perf_counter() - node_start_perf) * 1000)
                    _add_log(db, execution.id, "error", msg, node_id=node_id, known_secrets=known_secrets)
                    db.commit()
                    await _emit(
                        execution.workspace_id,
                        "node_failed",
                        {
                            "execution_id": execution.id,
                            "workflow_id": workflow.id,
                            "node_id": node_id,
                            "node_label": node_label,
                            "status": "failed",
                            "error": msg,
                            "duration_ms": node_res.duration_ms,
                        },
                    )
                    failed_error = msg
                    execution_status = "timed_out"
                    return
                except Exception as exc:
                    safe_err = redact_text(str(exc), known_secrets)
                    node_res.status = "failed"
                    node_res.error_message = safe_err
                    node_res.completed_at = _utcnow()
                    node_res.duration_ms = int((time.perf_counter() - node_start_perf) * 1000)
                    _add_log(
                        db,
                        execution.id,
                        "error",
                        f"Node '{node_label}' failed: {safe_err}",
                        node_id=node_id,
                        known_secrets=known_secrets,
                    )
                    db.commit()
                    await _emit(
                        execution.workspace_id,
                        "node_failed",
                        {
                            "execution_id": execution.id,
                            "workflow_id": workflow.id,
                            "node_id": node_id,
                            "node_label": node_label,
                            "status": "failed",
                            "error": safe_err,
                            "duration_ms": node_res.duration_ms,
                        },
                    )
                    failed_error = f"Node '{node_label}': {safe_err}"
                    execution_status = "failed"
                    return

                safe_output = redact_data(result.data, known_secrets=known_secrets)
                node_outputs[node_id] = safe_output
                last_output = safe_output

                node_res.status = "completed"
                node_res.output_data = safe_output
                node_res.completed_at = _utcnow()
                node_res.duration_ms = int((time.perf_counter() - node_start_perf) * 1000)
                log_entry = _add_log(
                    db,
                    execution.id,
                    "info",
                    result.log_message or f"Completed '{node_label}'.",
                    node_id=node_id,
                    known_secrets=known_secrets,
                )
                db.commit()

                await _emit(
                    execution.workspace_id,
                    "node_completed",
                    {
                        "execution_id": execution.id,
                        "workflow_id": workflow.id,
                        "node_id": node_id,
                        "node_label": node_label,
                        "status": "completed",
                        "duration_ms": node_res.duration_ms,
                        "output": safe_output,
                        "log": log_entry.message,
                    },
                )

                if result.created_notification is not None:
                    n = result.created_notification
                    await _emit(
                        execution.workspace_id,
                        "notification_created",
                        {
                            "notification": {
                                "id": n.id,
                                "title": n.title,
                                "message": n.message,
                                "severity": n.severity,
                                "workflow_id": n.workflow_id,
                                "execution_id": n.execution_id,
                                "created_at": n.created_at.isoformat() if n.created_at else _utcnow().isoformat(),
                            }
                        },
                    )

                # Activate downstream edges based on next_handles
                for edge in outgoing_edges.get(node_id, []):
                    src_handle = edge.get("sourceHandle") or "default"
                    if result.next_handles is None or src_handle in result.next_handles:
                        active_nodes.add(str(edge.get("target")))

        try:
            await asyncio.wait_for(_execute_dag(), timeout=float(timeout_seconds))
        except asyncio.TimeoutError:
            execution_status = "timed_out"
            failed_error = f"Workflow execution exceeded timeout of {timeout_seconds}s."
            _add_log(db, execution.id, "error", failed_error, known_secrets=known_secrets)

        total_ms = int((time.perf_counter() - start_perf) * 1000)
        execution.status = execution_status
        execution.output_data = redact_data(last_output, known_secrets=known_secrets)
        execution.error_message = failed_error
        execution.completed_at = _utcnow()
        execution.duration_ms = total_ms

        _add_log(
            db,
            execution.id,
            "info" if execution_status == "completed" else "error",
            (
                f"Execution completed successfully in {total_ms}ms."
                if execution_status == "completed"
                else f"Execution ended with status '{execution_status}': {failed_error}"
            ),
            known_secrets=known_secrets,
        )
        db.commit()
        db.refresh(execution)

        event_name = "execution_completed" if execution_status == "completed" else "execution_failed"
        await _emit(
            execution.workspace_id,
            event_name,
            {
                "execution_id": execution.id,
                "workflow_id": workflow.id,
                "workflow_name": workflow.name,
                "status": execution_status,
                "duration_ms": total_ms,
                "error": failed_error,
            },
        )
        return execution
    finally:
        if owns_db:
            db.close()

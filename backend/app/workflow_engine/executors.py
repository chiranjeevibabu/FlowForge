from __future__ import annotations

import asyncio
import json
import re
import smtplib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Callable, Coroutine, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.encryption import decrypt_secret_payload
from app.core.redaction import redact_data, redact_text
from app.models.credential import Credential
from app.models.notification import Notification
from app.workflow_engine.expressions import lookup_path, resolve_value
from app.workflow_engine.security_http import safe_http_request


class NodeExecutionError(RuntimeError):
    """Structured error raised when a workflow node fails during execution."""


@dataclass
class NodeExecContext:
    db: Session
    workspace_id: str
    workflow_id: str
    execution_id: str
    node_id: str
    node_type: str
    node_label: str
    config: Dict[str, Any]
    input_data: Dict[str, Any]
    upstream_outputs: List[Dict[str, Any]]
    workflow_context: Dict[str, Any]
    variables: Dict[str, Any]
    known_secrets: List[str] = field(default_factory=list)


@dataclass
class NodeExecOutput:
    data: Dict[str, Any]
    next_handles: Optional[List[str]] = None  # None means all outgoing edges activate
    log_message: str = ""
    created_notification: Optional[Notification] = None


def _compare_values(left: Any, operator: str, right: Any) -> bool:
    if operator == "exists":
        return left is not None
    if operator == "is_empty":
        return left is None or left == "" or left == [] or left == {}
    if operator == "equals":
        return str(left).strip().lower() == str(right).strip().lower() if isinstance(left, str) and isinstance(right, str) else left == right or str(left) == str(right)
    if operator == "not_equals":
        return not _compare_values(left, "equals", right)
    if operator == "contains":
        return str(right) in str(left) if left is not None else False
    if operator == "not_contains":
        return not _compare_values(left, "contains", right)
    if operator in ("gt", "gte", "lt", "lte"):
        try:
            lf = float(left)
            rf = float(right)
        except (TypeError, ValueError):
            return False
        if operator == "gt":
            return lf > rf
        if operator == "gte":
            return lf >= rf
        if operator == "lt":
            return lf < rf
        return lf <= rf
    if operator == "regex_match":
        if left is None or right is None:
            return False
        try:
            return re.search(str(right), str(left)) is not None
        except re.error as exc:
            raise NodeExecutionError(f"Invalid regex pattern '{right}': {exc}") from exc
    raise NodeExecutionError(f"Unsupported condition operator '{operator}'.")


def _load_credential(ctx: NodeExecContext, credential_id: str) -> tuple[Credential, Dict[str, Any]]:
    cred = (
        ctx.db.query(Credential)
        .filter(Credential.id == credential_id, Credential.workspace_id == ctx.workspace_id)
        .first()
    )
    if not cred:
        raise NodeExecutionError("Referenced credential was not found in this workspace.")
    payload = decrypt_secret_payload(cred.encrypted_payload)
    for v in payload.values():
        if isinstance(v, str) and len(v) >= 4:
            ctx.known_secrets.append(v)
    return cred, payload


async def _exec_trigger(ctx: NodeExecContext) -> NodeExecOutput:
    payload = ctx.workflow_context.get("input") or ctx.config.get("sample_payload") or ctx.config.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {"value": payload}
    return NodeExecOutput(
        data={
            **payload,
            "_trigger": {
                "type": ctx.node_type,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        },
        log_message=f"Trigger fired with {len(payload)} input field(s).",
    )


async def _exec_if_else(ctx: NodeExecContext) -> NodeExecOutput:
    left_raw = ctx.config.get("left", "")
    operator = str(ctx.config.get("operator", "equals"))
    right_raw = ctx.config.get("right", "")

    left_val = resolve_value(left_raw, ctx.workflow_context)
    right_val = resolve_value(right_raw, ctx.workflow_context)
    matched = _compare_values(left_val, operator, right_val)
    branch = "true" if matched else "false"

    return NodeExecOutput(
        data={
            "result": matched,
            "branch": branch,
            "left": left_val,
            "operator": operator,
            "right": right_val,
            "payload": ctx.input_data,
        },
        next_handles=[branch],
        log_message=f"Condition evaluated to {str(matched).upper()} ({left_val!r} {operator} {right_val!r}). Routing to '{branch}'.",
    )


async def _exec_switch(ctx: NodeExecContext) -> NodeExecOutput:
    field_expr = ctx.config.get("field", "")
    field_val = resolve_value(field_expr, ctx.workflow_context)
    cases = ctx.config.get("cases") or []
    matched_handle = "default"
    matched_label = "Default"

    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            continue
        handle = str(case.get("handle") or f"case_{idx}")
        op = str(case.get("operator") or "equals")
        target = resolve_value(case.get("value", ""), ctx.workflow_context)
        if _compare_values(field_val, op, target):
            matched_handle = handle
            matched_label = str(case.get("label") or handle)
            break

    return NodeExecOutput(
        data={
            "value": field_val,
            "matched_handle": matched_handle,
            "matched_label": matched_label,
            "payload": ctx.input_data,
        },
        next_handles=[matched_handle],
        log_message=f"Switch routed value {field_val!r} to '{matched_label}' ({matched_handle}).",
    )


async def _exec_merge(ctx: NodeExecContext) -> NodeExecOutput:
    mode = str(ctx.config.get("mode", "combine_objects"))
    outputs = ctx.upstream_outputs or []

    if mode == "append":
        result_data: Dict[str, Any] = {"items": outputs, "count": len(outputs)}
    elif mode == "first_available":
        first = outputs[0] if outputs else {}
        result_data = first if isinstance(first, dict) else {"value": first}
    else:
        merged: Dict[str, Any] = {}
        for out in outputs:
            if isinstance(out, dict):
                merged.update(out)
        result_data = merged

    return NodeExecOutput(
        data=result_data,
        log_message=f"Merged {len(outputs)} upstream output(s) using '{mode}' mode.",
    )


async def _exec_http_request(ctx: NodeExecContext) -> NodeExecOutput:
    method = str(ctx.config.get("method", "GET")).upper()
    url = str(resolve_value(ctx.config.get("url", ""), ctx.workflow_context) or "").strip()
    if not url:
        raise NodeExecutionError("HTTP Request URL is empty after resolving expressions.")

    raw_headers = ctx.config.get("headers") or {}
    if isinstance(raw_headers, str) and raw_headers.strip():
        try:
            raw_headers = json.loads(raw_headers)
        except json.JSONDecodeError as exc:
            raise NodeExecutionError(f"Headers must be valid JSON: {exc}") from exc
    headers: Dict[str, str] = {
        str(k): str(v) for k, v in (resolve_value(raw_headers, ctx.workflow_context) or {}).items()
    }

    raw_params = ctx.config.get("query_params") or {}
    if isinstance(raw_params, str) and raw_params.strip():
        try:
            raw_params = json.loads(raw_params)
        except json.JSONDecodeError as exc:
            raise NodeExecutionError(f"Query params must be valid JSON: {exc}") from exc
    params: Dict[str, str] = {
        str(k): str(v) for k, v in (resolve_value(raw_params, ctx.workflow_context) or {}).items()
    }

    raw_body = ctx.config.get("body")
    json_body: Any = None
    content_body: Optional[str] = None
    if raw_body is not None and raw_body != "":
        resolved_body = resolve_value(raw_body, ctx.workflow_context)
        if isinstance(resolved_body, (dict, list)):
            json_body = resolved_body
        elif isinstance(resolved_body, str):
            try:
                json_body = json.loads(resolved_body)
            except json.JSONDecodeError:
                content_body = resolved_body

    # Inject credential securely on backend only
    credential_id = str(ctx.config.get("credential_id") or "").strip()
    if credential_id:
        cred, payload = _load_credential(ctx, credential_id)
        if cred.credential_type == "bearer_token":
            headers["Authorization"] = f"Bearer {payload.get('token', '')}"
        elif cred.credential_type == "api_key":
            header_name = str(payload.get("header_name") or "X-API-Key")
            headers[header_name] = str(payload.get("api_key", ""))
        elif cred.credential_type == "custom_header":
            header_name = str(payload.get("header_name") or "")
            if header_name:
                headers[header_name] = str(payload.get("header_value", ""))
        elif cred.credential_type == "basic_auth":
            import base64
            user = str(payload.get("username", ""))
            pw = str(payload.get("password", ""))
            encoded = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {encoded}"

    settings = get_settings()
    timeout = min(
        max(float(ctx.config.get("timeout_seconds") or settings.default_node_timeout_seconds), 1.0),
        float(settings.default_node_timeout_seconds),
    )

    try:
        response = await safe_http_request(
            method=method,
            url=url,
            headers=headers,
            params=params or None,
            json_body=json_body,
            content_body=content_body,
            timeout_seconds=timeout,
        )
    except Exception as exc:
        raise NodeExecutionError(redact_text(str(exc), ctx.known_secrets)) from exc

    content_type = response.headers.get("content-type", "")
    parsed_body: Any
    if "application/json" in content_type.lower():
        try:
            parsed_body = response.json()
        except Exception:
            parsed_body = response.text[:8000]
    else:
        parsed_body = response.text[:8000]

    safe_headers = redact_data(dict(response.headers), known_secrets=ctx.known_secrets)
    output_data = {
        "status_code": response.status_code,
        "ok": response.is_success,
        "url": str(response.url),
        "headers": safe_headers,
        "body": redact_data(parsed_body, known_secrets=ctx.known_secrets),
    }

    if response.status_code >= 400:
        raise NodeExecutionError(
            f"HTTP {method} returned status {response.status_code}: {redact_text(response.text[:300], ctx.known_secrets)}"
        )

    return NodeExecOutput(
        data=output_data,
        log_message=f"HTTP {method} {url} succeeded with status {response.status_code}.",
    )


def _send_smtp_sync(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    use_tls: bool,
    from_email: str,
    to_email: str,
    subject: str,
    body: str,
) -> None:
    msg = EmailMessage()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=15) as server:
        if use_tls:
            server.starttls()
        if username and password:
            server.login(username, password)
        server.send_message(msg)


async def _exec_email(ctx: NodeExecContext) -> NodeExecOutput:
    to_email = str(resolve_value(ctx.config.get("to", ""), ctx.workflow_context) or "").strip()
    subject = str(resolve_value(ctx.config.get("subject", ""), ctx.workflow_context) or "").strip()
    body = str(resolve_value(ctx.config.get("body", ""), ctx.workflow_context) or "")

    if not to_email or "@" not in to_email:
        raise NodeExecutionError("Email node requires a valid recipient email address.")

    settings = get_settings()
    smtp_host = settings.smtp_host
    smtp_port = settings.smtp_port
    smtp_user = settings.smtp_username
    smtp_pass = settings.smtp_password
    smtp_from = settings.smtp_from_email or smtp_user
    smtp_tls = settings.smtp_use_tls

    credential_id = str(ctx.config.get("credential_id") or "").strip()
    if credential_id:
        cred, payload = _load_credential(ctx, credential_id)
        if cred.credential_type != "smtp":
            raise NodeExecutionError("Selected credential must be of type 'smtp'.")
        smtp_host = str(payload.get("host", "")).strip()
        smtp_port = int(payload.get("port", 587))
        smtp_user = str(payload.get("username", "")).strip()
        smtp_pass = str(payload.get("password", ""))
        smtp_from = str(payload.get("from_email") or smtp_user).strip()
        smtp_tls = bool(payload.get("use_tls", True))

    if not smtp_host or not smtp_from:
        raise NodeExecutionError(
            "SMTP is not configured. Add an SMTP credential in Credentials and select it on this node, "
            "or configure SMTP_HOST and SMTP_FROM_EMAIL environment variables."
        )

    await asyncio.to_thread(
        _send_smtp_sync,
        host=smtp_host,
        port=smtp_port,
        username=smtp_user,
        password=smtp_pass,
        use_tls=smtp_tls,
        from_email=smtp_from,
        to_email=to_email,
        subject=subject,
        body=body,
    )

    return NodeExecOutput(
        data={
            "sent": True,
            "to": to_email,
            "subject": subject,
            "from": smtp_from,
            "smtp_host": smtp_host,
        },
        log_message=f"Email sent to {to_email} via {smtp_host}.",
    )


async def _exec_notification(ctx: NodeExecContext) -> NodeExecOutput:
    title = str(resolve_value(ctx.config.get("title", "Workflow Notification"), ctx.workflow_context) or "Workflow Notification")[:160]
    message = str(resolve_value(ctx.config.get("message", ""), ctx.workflow_context) or "")
    severity = str(ctx.config.get("severity", "info"))
    if severity not in ("info", "success", "warning", "error"):
        severity = "info"

    notif = Notification(
        workspace_id=ctx.workspace_id,
        workflow_id=ctx.workflow_id,
        execution_id=ctx.execution_id,
        title=redact_text(title, ctx.known_secrets),
        message=redact_text(message, ctx.known_secrets),
        severity=severity,
        is_read=False,
    )
    ctx.db.add(notif)
    ctx.db.flush()

    return NodeExecOutput(
        data={
            "notification_id": notif.id,
            "title": notif.title,
            "message": notif.message,
            "severity": notif.severity,
        },
        log_message=f"Created {severity} notification: '{notif.title}'.",
        created_notification=notif,
    )


async def _exec_delay(ctx: NodeExecContext) -> NodeExecOutput:
    settings = get_settings()
    try:
        seconds = float(ctx.config.get("seconds", 1))
    except (TypeError, ValueError) as exc:
        raise NodeExecutionError("Delay seconds must be a valid number.") from exc
    if seconds < 0:
        raise NodeExecutionError("Delay seconds cannot be negative.")
    capped = min(seconds, float(settings.max_delay_seconds))
    if capped > 0:
        await asyncio.sleep(capped)
    return NodeExecOutput(
        data={"delayed_seconds": capped, "payload": ctx.input_data},
        log_message=f"Delayed execution for {capped:.2f}s.",
    )


async def _exec_set_variable(ctx: NodeExecContext) -> NodeExecOutput:
    items = ctx.config.get("variables") or []
    assigned: Dict[str, Any] = {}
    if isinstance(items, list):
        for entry in items:
            if not isinstance(entry, dict):
                continue
            key = str(entry.get("key", "")).strip()
            if not key:
                continue
            val = resolve_value(entry.get("value"), ctx.workflow_context)
            ctx.variables[key] = val
            assigned[key] = val
    elif isinstance(items, dict):
        for key, raw_val in items.items():
            val = resolve_value(raw_val, ctx.workflow_context)
            ctx.variables[str(key)] = val
            assigned[str(key)] = val

    return NodeExecOutput(
        data={"variables": assigned, "all_variables": dict(ctx.variables)},
        log_message=f"Set {len(assigned)} variable(s): {', '.join(assigned.keys()) or 'none'}.",
    )


def _apply_transform_op(value: Any, op: str, op_cfg: Dict[str, Any]) -> Any:
    if op == "uppercase":
        return str(value).upper() if value is not None else value
    if op == "lowercase":
        return str(value).lower() if value is not None else value
    if op == "trim":
        return str(value).strip() if value is not None else value
    if op == "to_number":
        try:
            return int(value) if isinstance(value, str) and value.strip().isdigit() else float(value)
        except (TypeError, ValueError):
            return value
    if op == "to_string":
        return "" if value is None else str(value)
    if op == "json_parse":
        return json.loads(value) if isinstance(value, str) else value
    if op == "split":
        sep = str(op_cfg.get("separator", ","))
        return str(value).split(sep) if isinstance(value, str) else value
    if op == "join":
        sep = str(op_cfg.get("separator", ", "))
        return sep.join(str(x) for x in value) if isinstance(value, list) else value
    if op == "pick" and isinstance(value, dict):
        fields = [f.strip() for f in str(op_cfg.get("fields", "")).split(",") if f.strip()]
        return {k: value[k] for k in fields if k in value}
    if op == "omit" and isinstance(value, dict):
        fields = {f.strip() for f in str(op_cfg.get("fields", "")).split(",") if f.strip()}
        return {k: v for k, v in value.items() if k not in fields}
    if op == "rename" and isinstance(value, dict):
        src = str(op_cfg.get("from_key", "")).strip()
        dst = str(op_cfg.get("to_key", "")).strip()
        if src and dst and src in value:
            copied = dict(value)
            copied[dst] = copied.pop(src)
            return copied
        return value
    if op == "flatten" and isinstance(value, list):
        out: list[Any] = []
        for item in value:
            if isinstance(item, list):
                out.extend(item)
            else:
                out.append(item)
        return out
    return value


async def _exec_transform_data(ctx: NodeExecContext) -> NodeExecOutput:
    source_path = str(ctx.config.get("source_field") or "").strip()
    output_key = str(ctx.config.get("output_key") or "transformed").strip() or "transformed"
    operations = ctx.config.get("operations") or []

    if source_path:
        current = lookup_path(ctx.workflow_context, source_path)
    else:
        current = ctx.input_data

    applied: list[str] = []
    for step in operations:
        if not isinstance(step, dict):
            continue
        op = str(step.get("op", "")).strip()
        if not op:
            continue
        field_name = str(step.get("field") or "").strip()
        if field_name and isinstance(current, dict) and field_name in current:
            current = dict(current)
            current[field_name] = _apply_transform_op(current[field_name], op, step)
        else:
            current = _apply_transform_op(current, op, step)
        applied.append(op)

    return NodeExecOutput(
        data={
            output_key: current,
            "operations_applied": applied,
        },
        log_message=f"Applied {len(applied)} transform operation(s) ({', '.join(applied) or 'none'}).",
    )


NODE_EXECUTORS: Dict[str, Callable[[NodeExecContext], Coroutine[Any, Any, NodeExecOutput]]] = {
    "manual_trigger": _exec_trigger,
    "webhook_trigger": _exec_trigger,
    "scheduled_trigger": _exec_trigger,
    "if_else": _exec_if_else,
    "switch": _exec_switch,
    "merge": _exec_merge,
    "http_request": _exec_http_request,
    "email": _exec_email,
    "notification": _exec_notification,
    "delay": _exec_delay,
    "set_variable": _exec_set_variable,
    "transform_data": _exec_transform_data,
}

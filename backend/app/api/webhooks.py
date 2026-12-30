from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict, deque
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.encryption import decrypt_secret_payload
from app.models.execution import WorkflowExecution
from app.models.workflow import Workflow
from app.workflow_engine.engine import run_workflow_execution

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])

MAX_WEBHOOK_BODY_BYTES = 1_048_576  # 1 MiB
MAX_WEBHOOK_TIMESTAMP_SKEW_SECONDS = 300  # 5 minutes replay window

# Simple sliding-window in-memory rate limiter per webhook path
_rate_buckets: Dict[str, deque[float]] = defaultdict(deque)


def _check_rate_limit(webhook_path: str) -> None:
    limit = get_settings().webhook_rate_limit_per_minute
    now = time.monotonic()
    bucket = _rate_buckets[webhook_path]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Webhook rate limit exceeded. Please retry later.",
        )
    bucket.append(now)


@router.api_route("/{webhook_path}", methods=["POST", "GET", "PUT"])
async def trigger_webhook(
    webhook_path: str,
    request: Request,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _check_rate_limit(webhook_path)

    wf = db.query(Workflow).filter(Workflow.webhook_path == webhook_path).first()
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook endpoint not found.")
    if not wf.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workflow is inactive.")

    raw_body = await request.body()
    if len(raw_body) > MAX_WEBHOOK_BODY_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Webhook payload exceeds maximum allowed size ({MAX_WEBHOOK_BODY_BYTES} bytes).",
        )

    # Optional HMAC-SHA256 signature verification (supports optional X-FlowForge-Timestamp replay protection)
    if wf.webhook_secret_encrypted:
        secret_payload = decrypt_secret_payload(wf.webhook_secret_encrypted)
        secret = str(secret_payload.get("secret", ""))
        provided = request.headers.get("X-FlowForge-Signature") or request.headers.get("X-Hub-Signature-256") or ""
        ts_header = request.headers.get("X-FlowForge-Timestamp", "").strip()
        if ts_header:
            try:
                ts_val = int(ts_header)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid webhook timestamp header.",
                )
            if abs(time.time() - ts_val) > MAX_WEBHOOK_TIMESTAMP_SKEW_SECONDS:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Webhook timestamp is expired or outside allowed skew window.",
                )
            signed_payload = f"{ts_header}.".encode("utf-8") + raw_body
        else:
            signed_payload = raw_body
        expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        cleaned_provided = provided.removeprefix("sha256=").strip()
        if not hmac.compare_digest(expected, cleaned_provided):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature.",
            )

    payload: Dict[str, Any] = {}
    if request.method in ("POST", "PUT") and raw_body:
        try:
            parsed = await request.json()
            payload = parsed if isinstance(parsed, dict) else {"body": parsed}
        except Exception:
            payload = {"raw_body": raw_body.decode("utf-8", errors="replace")[:4000]}
    elif request.query_params:
        payload = dict(request.query_params)

    execution = WorkflowExecution(
        workflow_id=wf.id,
        workspace_id=wf.workspace_id,
        workflow_name_snapshot=wf.name,
        trigger_type="webhook",
        status="pending",
        input_data=payload,
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)

    result = await run_workflow_execution(execution.id, db_session=db)
    return {
        "execution_id": result.id,
        "workflow_id": wf.id,
        "status": result.status,
        "duration_ms": result.duration_ms,
        "error": result.error_message,
    }

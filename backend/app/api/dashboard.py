from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.credential import Credential
from app.models.execution import WorkflowExecution
from app.models.notification import Notification
from app.models.workflow import Workflow
from app.schemas.common import (
    DashboardActivityItem,
    DashboardStatsOut,
    DashboardTimePoint,
    NotificationOut,
    TemplateOut,
)
from app.schemas.workflow import WorkflowOut
from app.services.templates import get_template_by_id, list_templates

router = APIRouter(tags=["Dashboard & Workspace"])


@router.get("/dashboard/stats", response_model=DashboardStatsOut)
def get_dashboard_stats(
    days: int = Query(default=14, ge=7, le=30),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> DashboardStatsOut:
    ws_id = ctx.workspace.id
    total_workflows = db.query(Workflow).filter(Workflow.workspace_id == ws_id).count()
    active_workflows = (
        db.query(Workflow)
        .filter(Workflow.workspace_id == ws_id, Workflow.is_active.is_(True))
        .count()
    )
    executions = db.query(WorkflowExecution).filter(WorkflowExecution.workspace_id == ws_id).all()
    total_executions = len(executions)
    successful = sum(1 for e in executions if e.status == "completed")
    failed = sum(1 for e in executions if e.status in ("failed", "timed_out"))
    running = sum(1 for e in executions if e.status in ("pending", "running"))
    durations = [e.duration_ms for e in executions if e.duration_ms is not None]
    avg_duration_ms = int(sum(durations) / len(durations)) if durations else 0
    success_rate = round((successful / total_executions) * 100.0, 1) if total_executions > 0 else 0.0

    total_credentials = db.query(Credential).filter(Credential.workspace_id == ws_id).count()
    unread_notifications = (
        db.query(Notification)
        .filter(Notification.workspace_id == ws_id, Notification.is_read.is_(False))
        .count()
    )

    today = datetime.now(timezone.utc).date()
    day_buckets: dict[str, dict[str, int]] = {}
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        day_buckets[d.isoformat()] = {"completed": 0, "failed": 0, "total": 0}

    for ex in executions:
        dt = ex.created_at
        if dt is None:
            continue
        key = dt.date().isoformat()
        if key in day_buckets:
            day_buckets[key]["total"] += 1
            if ex.status == "completed":
                day_buckets[key]["completed"] += 1
            elif ex.status in ("failed", "timed_out"):
                day_buckets[key]["failed"] += 1

    series = [
        DashboardTimePoint(
            date=k,
            completed=v["completed"],
            failed=v["failed"],
            total=v["total"],
        )
        for k, v in day_buckets.items()
    ]

    return DashboardStatsOut(
        total_workflows=total_workflows,
        active_workflows=active_workflows,
        total_executions=total_executions,
        successful_executions=successful,
        failed_executions=failed,
        running_executions=running,
        success_rate=success_rate,
        avg_duration_ms=avg_duration_ms,
        total_credentials=total_credentials,
        unread_notifications=unread_notifications,
        executions_by_day=series,
    )


@router.get("/dashboard/activity", response_model=List[DashboardActivityItem])
def get_dashboard_activity(
    limit: int = Query(default=15, ge=5, le=50),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> List[DashboardActivityItem]:
    ws_id = ctx.workspace.id
    items: List[DashboardActivityItem] = []

    recent_execs = (
        db.query(WorkflowExecution)
        .filter(WorkflowExecution.workspace_id == ws_id)
        .order_by(WorkflowExecution.created_at.desc())
        .limit(limit)
        .all()
    )
    for ex in recent_execs:
        dur = f" in {ex.duration_ms}ms" if ex.duration_ms is not None else ""
        items.append(
            DashboardActivityItem(
                id=f"exec-{ex.id}",
                kind="execution",
                title=ex.workflow_name_snapshot,
                subtitle=f"Executed via {ex.trigger_type}{dur}",
                status=ex.status,
                workflow_id=ex.workflow_id,
                execution_id=ex.id,
                timestamp=ex.created_at,
            )
        )

    recent_wfs = (
        db.query(Workflow)
        .filter(Workflow.workspace_id == ws_id)
        .order_by(Workflow.updated_at.desc())
        .limit(8)
        .all()
    )
    for wf in recent_wfs:
        items.append(
            DashboardActivityItem(
                id=f"wf-{wf.id}",
                kind="workflow",
                title=wf.name,
                subtitle=f"Updated to v{wf.version_number}",
                status=wf.status,
                workflow_id=wf.id,
                timestamp=wf.updated_at,
            )
        )

    recent_notifs = (
        db.query(Notification)
        .filter(Notification.workspace_id == ws_id)
        .order_by(Notification.created_at.desc())
        .limit(8)
        .all()
    )
    for n in recent_notifs:
        items.append(
            DashboardActivityItem(
                id=f"notif-{n.id}",
                kind="notification",
                title=n.title,
                subtitle=n.message,
                status=n.severity,
                workflow_id=n.workflow_id,
                execution_id=n.execution_id,
                timestamp=n.created_at,
            )
        )

    def _ts_key(item: DashboardActivityItem) -> datetime:
        ts = item.timestamp
        if ts.tzinfo is None:
            return ts.replace(tzinfo=timezone.utc)
        return ts

    items.sort(key=_ts_key, reverse=True)
    return items[:limit]


@router.get("/notifications", response_model=List[NotificationOut])
def list_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> List[NotificationOut]:
    notifs = (
        db.query(Notification)
        .filter(Notification.workspace_id == ctx.workspace.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .all()
    )
    return [NotificationOut.model_validate(n) for n in notifs]


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> NotificationOut:
    n = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.workspace_id == ctx.workspace.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return NotificationOut.model_validate(n)


@router.post("/notifications/read-all", status_code=status.HTTP_200_OK)
def mark_all_notifications_read(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    count = (
        db.query(Notification)
        .filter(Notification.workspace_id == ctx.workspace.id, Notification.is_read.is_(False))
        .update({"is_read": True})
    )
    db.commit()
    return {"marked_read": count}


@router.get("/templates", response_model=List[TemplateOut])
def get_templates(_: AuthContext = Depends(get_auth_context)) -> List[TemplateOut]:
    return [TemplateOut(**tpl) for tpl in list_templates()]


@router.post("/templates/{template_id}/use", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
def use_template(
    template_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    from app.api.workflows import _sync_trigger_metadata, _to_detail
    from app.models.workflow import WorkflowVersion

    tpl = get_template_by_id(template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")

    wf = Workflow(
        workspace_id=ctx.workspace.id,
        name=tpl["name"],
        description=tpl["description"],
        status="draft",
        is_active=False,
        tags=list(tpl["tags"]),
        definition=tpl["definition"],
        version_number=1,
        created_by=ctx.user.id,
    )
    _sync_trigger_metadata(wf)
    db.add(wf)
    db.flush()
    db.add(
        WorkflowVersion(
            workflow_id=wf.id,
            version_number=1,
            definition=tpl["definition"],
            change_note=f"Created from template '{tpl['name']}'",
            created_by=ctx.user.id,
        )
    )
    db.commit()
    db.refresh(wf)
    return _to_detail(wf)

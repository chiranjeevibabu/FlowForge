from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.encryption import encrypt_secret_payload
from app.core.security import generate_webhook_path
from app.models.execution import WorkflowExecution
from app.models.workflow import Workflow, WorkflowVersion
from app.schemas.execution import ExecutionDetailOut
from app.schemas.workflow import (
    NodeMetadataOut,
    ValidationResult,
    WorkflowCreateRequest,
    WorkflowExecuteRequest,
    WorkflowListResponse,
    WorkflowOut,
    WorkflowSummaryOut,
    WorkflowUpdateRequest,
)
from app.workflow_engine.engine import run_workflow_execution
from app.workflow_engine.registry import TRIGGER_NODE_TYPES, get_node_metadata_list
from app.workflow_engine.validator import validate_workflow_definition

router = APIRouter(tags=["Workflows"])


def _sync_trigger_metadata(wf: Workflow) -> None:
    definition = wf.definition or {"nodes": [], "edges": []}
    nodes = definition.get("nodes") or []
    has_webhook = False
    schedule_cron: Optional[str] = None

    for node in nodes:
        data = node.get("data") or {}
        ntype = str(data.get("nodeType") or node.get("type") or "")
        cfg = data.get("config") or {}
        if ntype == "webhook_trigger":
            has_webhook = True
        elif ntype == "scheduled_trigger":
            cron_expr = str(cfg.get("cron") or "").strip()
            if cron_expr:
                schedule_cron = cron_expr

    if has_webhook and not wf.webhook_path:
        wf.webhook_path = generate_webhook_path()
    if schedule_cron:
        wf.schedule_cron = schedule_cron
        wf.schedule_enabled = wf.is_active
    else:
        wf.schedule_cron = None
        wf.schedule_enabled = False


def _detect_trigger_type(definition: Dict[str, Any]) -> Optional[str]:
    for node in definition.get("nodes") or []:
        ntype = str((node.get("data") or {}).get("nodeType") or node.get("type") or "")
        if ntype in TRIGGER_NODE_TYPES:
            return ntype
    return None


def _to_summary(wf: Workflow) -> WorkflowSummaryOut:
    definition = wf.definition or {"nodes": [], "edges": []}
    return WorkflowSummaryOut(
        id=wf.id,
        workspace_id=wf.workspace_id,
        name=wf.name,
        description=wf.description,
        status=wf.status,
        is_active=wf.is_active,
        tags=wf.tags or [],
        version_number=wf.version_number,
        node_count=len(definition.get("nodes") or []),
        edge_count=len(definition.get("edges") or []),
        trigger_type=_detect_trigger_type(definition),
        webhook_path=wf.webhook_path,
        schedule_cron=wf.schedule_cron,
        schedule_enabled=wf.schedule_enabled,
        last_executed_at=wf.last_executed_at,
        created_at=wf.created_at,
        updated_at=wf.updated_at,
    )


def _to_detail(wf: Workflow) -> WorkflowOut:
    settings = get_settings()
    definition = wf.definition or {"nodes": [], "edges": []}
    webhook_url = (
        f"{settings.public_backend_url.rstrip('/')}{settings.api_v1_prefix}/webhooks/{wf.webhook_path}"
        if wf.webhook_path
        else None
    )
    validation = validate_workflow_definition(definition)
    base = _to_summary(wf)
    return WorkflowOut(
        **base.model_dump(),
        definition=definition,
        webhook_url=webhook_url,
        has_webhook_secret=bool(wf.webhook_secret_encrypted),
        validation=validation,
    )


def _get_workspace_workflow(db: Session, workspace_id: str, workflow_id: str) -> Workflow:
    wf = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.workspace_id == workspace_id)
        .first()
    )
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    return wf


@router.get("/nodes/catalog", response_model=List[NodeMetadataOut])
def get_node_catalog(_: AuthContext = Depends(get_auth_context)) -> List[NodeMetadataOut]:
    return [NodeMetadataOut(**meta) for meta in get_node_metadata_list()]


@router.get("/workflows", response_model=WorkflowListResponse)
def list_workflows(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowListResponse:
    query = db.query(Workflow).filter(Workflow.workspace_id == ctx.workspace.id)
    if status_filter and status_filter in ("draft", "active", "inactive"):
        query = query.filter(Workflow.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(or_(Workflow.name.ilike(pattern), Workflow.description.ilike(pattern)))

    items = query.order_by(Workflow.updated_at.desc()).all()
    return WorkflowListResponse(items=[_to_summary(wf) for wf in items], total=len(items))


@router.post("/workflows", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    definition = (
        payload.definition.model_dump()
        if payload.definition
        else {
            "nodes": [
                {
                    "id": "node_trigger_1",
                    "type": "flowNode",
                    "position": {"x": 120, "y": 200},
                    "data": {
                        "nodeType": "manual_trigger",
                        "label": "Manual Trigger",
                        "config": {"sample_payload": {"event": "manual_test", "amount": 150}},
                    },
                }
            ],
            "edges": [],
            "viewport": {"x": 0, "y": 0, "zoom": 1},
        }
    )
    wf = Workflow(
        workspace_id=ctx.workspace.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        status="draft",
        is_active=False,
        tags=[t.strip() for t in payload.tags if t.strip()],
        definition=definition,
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
            definition=definition,
            change_note="Initial version",
            created_by=ctx.user.id,
        )
    )
    db.commit()
    db.refresh(wf)
    return _to_detail(wf)


@router.get("/workflows/{workflow_id}", response_model=WorkflowOut)
def get_workflow(
    workflow_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    return _to_detail(wf)


@router.put("/workflows/{workflow_id}", response_model=WorkflowOut)
def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)

    if payload.name is not None:
        wf.name = payload.name.strip()
    if payload.description is not None:
        wf.description = payload.description.strip() or None
    if payload.tags is not None:
        wf.tags = [t.strip() for t in payload.tags if t.strip()]
    if payload.clear_webhook_secret:
        wf.webhook_secret_encrypted = None
    elif payload.webhook_secret and payload.webhook_secret.strip():
        wf.webhook_secret_encrypted = encrypt_secret_payload({"secret": payload.webhook_secret.strip()})

    if payload.definition is not None:
        new_def = payload.definition.model_dump()
        wf.definition = new_def
        wf.version_number += 1
        db.add(
            WorkflowVersion(
                workflow_id=wf.id,
                version_number=wf.version_number,
                definition=new_def,
                change_note=payload.change_note or f"Updated to v{wf.version_number}",
                created_by=ctx.user.id,
            )
        )

    _sync_trigger_metadata(wf)
    db.commit()
    db.refresh(wf)
    return _to_detail(wf)


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(
    workflow_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> None:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    db.delete(wf)
    db.commit()


@router.post("/workflows/{workflow_id}/duplicate", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
def duplicate_workflow(
    workflow_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    source = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    copy_def = dict(source.definition or {"nodes": [], "edges": []})
    cloned = Workflow(
        workspace_id=ctx.workspace.id,
        name=f"{source.name} (Copy)",
        description=source.description,
        status="draft",
        is_active=False,
        tags=list(source.tags or []),
        definition=copy_def,
        version_number=1,
        created_by=ctx.user.id,
    )
    _sync_trigger_metadata(cloned)
    db.add(cloned)
    db.flush()
    db.add(
        WorkflowVersion(
            workflow_id=cloned.id,
            version_number=1,
            definition=copy_def,
            change_note=f"Duplicated from '{source.name}'",
            created_by=ctx.user.id,
        )
    )
    db.commit()
    db.refresh(cloned)
    return _to_detail(cloned)


@router.post("/workflows/{workflow_id}/validate", response_model=ValidationResult)
def validate_workflow(
    workflow_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ValidationResult:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    return validate_workflow_definition(wf.definition or {"nodes": [], "edges": []})


@router.post("/workflows/{workflow_id}/activate", response_model=WorkflowOut)
def activate_workflow(
    workflow_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    validation = validate_workflow_definition(wf.definition or {"nodes": [], "edges": []})
    if not validation.valid:
        errors = "; ".join(i.message for i in validation.issues if i.level == "error")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot activate invalid workflow: {errors}",
        )
    wf.is_active = True
    wf.status = "active"
    _sync_trigger_metadata(wf)
    db.commit()
    db.refresh(wf)
    return _to_detail(wf)


@router.post("/workflows/{workflow_id}/deactivate", response_model=WorkflowOut)
def deactivate_workflow(
    workflow_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkflowOut:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    wf.is_active = False
    wf.status = "inactive"
    wf.schedule_enabled = False
    db.commit()
    db.refresh(wf)
    return _to_detail(wf)


@router.post("/workflows/{workflow_id}/execute", response_model=ExecutionDetailOut, status_code=status.HTTP_201_CREATED)
async def execute_workflow(
    workflow_id: str,
    payload: WorkflowExecuteRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ExecutionDetailOut:
    wf = _get_workspace_workflow(db, ctx.workspace.id, workflow_id)
    input_data = payload.input_data or {}
    if not input_data:
        for node in (wf.definition or {}).get("nodes", []):
            data = node.get("data") or {}
            if data.get("nodeType") == "manual_trigger":
                sample = (data.get("config") or {}).get("sample_payload")
                if isinstance(sample, dict):
                    input_data = sample
                break

    execution = WorkflowExecution(
        workflow_id=wf.id,
        workspace_id=ctx.workspace.id,
        workflow_name_snapshot=wf.name,
        trigger_type=payload.trigger_type,
        status="pending",
        input_data=input_data,
        triggered_by=ctx.user.id,
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)

    # Execute synchronously in request so caller immediately receives full persisted result
    # while WebSockets broadcast each step in real time to open editor/monitor tabs.
    result = await run_workflow_execution(execution.id, db_session=db)
    db.refresh(result)
    return ExecutionDetailOut.model_validate(result)

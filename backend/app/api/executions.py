from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.execution import ExecutionLog, WorkflowExecution
from app.schemas.execution import (
    ExecutionDetailOut,
    ExecutionListResponse,
    ExecutionLogOut,
    ExecutionSummaryOut,
)
from app.workflow_engine.engine import run_workflow_execution

router = APIRouter(prefix="/executions", tags=["Executions"])


def _get_workspace_execution(db: Session, workspace_id: str, execution_id: str) -> WorkflowExecution:
    ex = (
        db.query(WorkflowExecution)
        .filter(
            WorkflowExecution.id == execution_id,
            WorkflowExecution.workspace_id == workspace_id,
        )
        .first()
    )
    if not ex:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found.")
    return ex


@router.get("", response_model=ExecutionListResponse)
def list_executions(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    workflow_id: Optional[str] = Query(default=None),
    trigger_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ExecutionListResponse:
    query = db.query(WorkflowExecution).filter(WorkflowExecution.workspace_id == ctx.workspace.id)
    if status_filter:
        query = query.filter(WorkflowExecution.status == status_filter)
    if workflow_id:
        query = query.filter(WorkflowExecution.workflow_id == workflow_id)
    if trigger_type:
        query = query.filter(WorkflowExecution.trigger_type == trigger_type)

    total = query.count()
    items = (
        query.order_by(WorkflowExecution.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return ExecutionListResponse(
        items=[ExecutionSummaryOut.model_validate(item) for item in items],
        total=total,
    )


@router.get("/{execution_id}", response_model=ExecutionDetailOut)
def get_execution(
    execution_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ExecutionDetailOut:
    ex = _get_workspace_execution(db, ctx.workspace.id, execution_id)
    return ExecutionDetailOut.model_validate(ex)


@router.get("/{execution_id}/logs", response_model=List[ExecutionLogOut])
def get_execution_logs(
    execution_id: str,
    level: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> List[ExecutionLogOut]:
    _get_workspace_execution(db, ctx.workspace.id, execution_id)
    query = db.query(ExecutionLog).filter(ExecutionLog.execution_id == execution_id)
    if level:
        query = query.filter(ExecutionLog.level == level)
    logs = query.order_by(ExecutionLog.created_at.asc()).all()
    return [ExecutionLogOut.model_validate(l) for l in logs]


@router.post("/{execution_id}/retry", response_model=ExecutionDetailOut, status_code=status.HTTP_201_CREATED)
async def retry_execution(
    execution_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ExecutionDetailOut:
    original = _get_workspace_execution(db, ctx.workspace.id, execution_id)
    if original.status not in ("failed", "timed_out"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only failed or timed-out executions can be retried.",
        )
    new_exec = WorkflowExecution(
        workflow_id=original.workflow_id,
        workspace_id=ctx.workspace.id,
        workflow_name_snapshot=original.workflow_name_snapshot,
        trigger_type="retry",
        status="pending",
        input_data=original.input_data or {},
        retry_of_id=original.id,
        triggered_by=ctx.user.id,
    )
    db.add(new_exec)
    db.commit()
    db.refresh(new_exec)

    result = await run_workflow_execution(new_exec.id, db_session=db)
    db.refresh(result)
    return ExecutionDetailOut.model_validate(result)

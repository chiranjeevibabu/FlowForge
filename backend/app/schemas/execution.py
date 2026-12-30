from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class NodeExecutionResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    execution_id: str
    node_id: str
    node_type: str
    node_label: str
    status: str
    input_data: Optional[Dict[str, Any]] = None
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    execution_order: int


class ExecutionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    execution_id: str
    node_id: Optional[str] = None
    level: str
    message: str
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime


class ExecutionSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workflow_id: str
    workspace_id: str
    workflow_name_snapshot: str
    trigger_type: str
    status: str
    error_message: Optional[str] = None
    retry_of_id: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    created_at: datetime


class ExecutionDetailOut(ExecutionSummaryOut):
    input_data: Dict[str, Any]
    output_data: Optional[Dict[str, Any]] = None
    node_results: List[NodeExecutionResultOut] = []
    logs: List[ExecutionLogOut] = []


class ExecutionListResponse(BaseModel):
    items: List[ExecutionSummaryOut]
    total: int

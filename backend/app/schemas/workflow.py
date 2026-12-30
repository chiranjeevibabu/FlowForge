from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class WorkflowNodeSchema(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    type: str = Field(min_length=1, max_length=64)
    position: Dict[str, float] = Field(default_factory=lambda: {"x": 0.0, "y": 0.0})
    data: Dict[str, Any] = Field(default_factory=dict)


class WorkflowEdgeSchema(BaseModel):
    id: str = Field(min_length=1, max_length=160)
    source: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)
    sourceHandle: Optional[str] = None
    targetHandle: Optional[str] = None
    label: Optional[str] = None
    type: Optional[str] = None


class WorkflowDefinitionSchema(BaseModel):
    nodes: List[WorkflowNodeSchema] = Field(default_factory=list)
    edges: List[WorkflowEdgeSchema] = Field(default_factory=list)
    viewport: Optional[Dict[str, float]] = None


class ValidationIssue(BaseModel):
    level: Literal["error", "warning"]
    code: str
    message: str
    node_id: Optional[str] = None


class ValidationResult(BaseModel):
    valid: bool
    issues: List[ValidationIssue] = Field(default_factory=list)
    execution_order: List[str] = Field(default_factory=list)


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    tags: List[str] = Field(default_factory=list)
    definition: Optional[WorkflowDefinitionSchema] = None


class WorkflowUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    tags: Optional[List[str]] = None
    definition: Optional[WorkflowDefinitionSchema] = None
    change_note: Optional[str] = Field(default=None, max_length=255)
    webhook_secret: Optional[str] = Field(default=None, max_length=255)
    clear_webhook_secret: bool = False


class WorkflowSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    name: str
    description: Optional[str] = None
    status: str
    is_active: bool
    tags: List[str]
    version_number: int
    node_count: int = 0
    edge_count: int = 0
    trigger_type: Optional[str] = None
    webhook_path: Optional[str] = None
    schedule_cron: Optional[str] = None
    schedule_enabled: bool = False
    last_executed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class WorkflowOut(WorkflowSummaryOut):
    definition: Dict[str, Any]
    webhook_url: Optional[str] = None
    has_webhook_secret: bool = False
    validation: Optional[ValidationResult] = None


class WorkflowListResponse(BaseModel):
    items: List[WorkflowSummaryOut]
    total: int


class WorkflowExecuteRequest(BaseModel):
    input_data: Dict[str, Any] = Field(default_factory=dict)
    trigger_type: Literal["manual", "webhook", "schedule", "retry"] = "manual"


class NodeMetadataOut(BaseModel):
    type: str
    name: str
    description: str
    category: Literal["trigger", "logic", "action", "transform"]
    icon: str
    color: str
    inputs: List[str]
    outputs: List[str]
    default_config: Dict[str, Any]
    config_fields: List[Dict[str, Any]]

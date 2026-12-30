from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

CredentialType = Literal[
    "api_key",
    "bearer_token",
    "basic_auth",
    "smtp",
    "webhook_secret",
    "custom_header",
]


class CredentialCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    credential_type: CredentialType
    description: Optional[str] = Field(default=None, max_length=500)
    data: Dict[str, Any] = Field(min_length=1)


class CredentialUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    data: Optional[Dict[str, Any]] = None


class CredentialOut(BaseModel):
    """Never exposes encrypted_payload or secret values."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    name: str
    credential_type: str
    description: Optional[str] = None
    masked_preview: str
    created_at: datetime
    updated_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    workflow_id: Optional[str] = None
    execution_id: Optional[str] = None
    title: str
    message: str
    severity: str
    is_read: bool
    created_at: datetime


class DashboardTimePoint(BaseModel):
    date: str
    completed: int
    failed: int
    total: int


class DashboardStatsOut(BaseModel):
    total_workflows: int
    active_workflows: int
    total_executions: int
    successful_executions: int
    failed_executions: int
    running_executions: int
    success_rate: float
    avg_duration_ms: int
    total_credentials: int
    unread_notifications: int
    executions_by_day: List[DashboardTimePoint]


class DashboardActivityItem(BaseModel):
    id: str
    kind: Literal["execution", "workflow", "notification"]
    title: str
    subtitle: str
    status: str
    workflow_id: Optional[str] = None
    execution_id: Optional[str] = None
    timestamp: datetime


class TemplateOut(BaseModel):
    id: str
    name: str
    description: str
    category: str
    tags: List[str]
    difficulty: Literal["Beginner", "Intermediate", "Advanced"]
    trigger_type: str
    node_count: int
    definition: Dict[str, Any]

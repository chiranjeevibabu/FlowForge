export type ThemeMode = "dark" | "light";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  avatar_color: string;
  theme_preference: string;
  compact_sidebar: boolean;
  email_notifications: boolean;
  created_at: string;
  updated_at: string;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  timezone: string;
  default_timeout_seconds: number;
  role: string;
  created_at: string;
  updated_at: string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  workspace: Workspace;
}

export type NodeCategory = "trigger" | "logic" | "action" | "transform";
export type NodeRunStatus = "idle" | "running" | "completed" | "failed" | "skipped";

export interface NodeMetadata {
  type: string;
  name: string;
  description: string;
  category: NodeCategory;
  icon: string;
  color: string;
  inputs: string[];
  outputs: string[];
  default_config: Record<string, unknown>;
  config_fields: Array<{
    name: string;
    label: string;
    type: string;
    placeholder?: string;
    required?: boolean;
    options?: string[];
  }>;
}

export interface FlowNodeData extends Record<string, unknown> {
  nodeType: string;
  label: string;
  config: Record<string, unknown>;
  runStatus?: NodeRunStatus;
  lastError?: string | null;
  lastDurationMs?: number | null;
  lastOutput?: Record<string, unknown> | null;
}

export interface ValidationIssue {
  level: "error" | "warning";
  code: string;
  message: string;
  node_id?: string | null;
}

export interface ValidationResult {
  valid: boolean;
  issues: ValidationIssue[];
  execution_order: string[];
}

export interface WorkflowDefinition {
  nodes: Array<{
    id: string;
    type: string;
    position: { x: number; y: number };
    data: FlowNodeData;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    sourceHandle?: string | null;
    targetHandle?: string | null;
    label?: string | null;
    type?: string | null;
  }>;
  viewport?: { x: number; y: number; zoom: number } | null;
}

export interface WorkflowSummary {
  id: string;
  workspace_id: string;
  name: string;
  description: string | null;
  status: "draft" | "active" | "inactive";
  is_active: boolean;
  tags: string[];
  version_number: number;
  node_count: number;
  edge_count: number;
  trigger_type: string | null;
  webhook_path: string | null;
  schedule_cron: string | null;
  schedule_enabled: boolean;
  last_executed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Workflow extends WorkflowSummary {
  definition: WorkflowDefinition;
  webhook_url: string | null;
  has_webhook_secret: boolean;
  validation: ValidationResult | null;
}

export interface NodeExecutionResult {
  id: string;
  execution_id: string;
  node_id: string;
  node_type: string;
  node_label: string;
  status: string;
  input_data: Record<string, unknown> | null;
  output_data: Record<string, unknown> | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  execution_order: number;
}

export interface ExecutionLog {
  id: string;
  execution_id: string;
  node_id: string | null;
  level: "info" | "warning" | "error" | "debug";
  message: string;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface ExecutionSummary {
  id: string;
  workflow_id: string;
  workspace_id: string;
  workflow_name_snapshot: string;
  trigger_type: string;
  status: "pending" | "running" | "completed" | "failed" | "timed_out" | "cancelled";
  error_message: string | null;
  retry_of_id: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface ExecutionDetail extends ExecutionSummary {
  input_data: Record<string, unknown>;
  output_data: Record<string, unknown> | null;
  node_results: NodeExecutionResult[];
  logs: ExecutionLog[];
}

export type CredentialType =
  | "api_key"
  | "bearer_token"
  | "basic_auth"
  | "smtp"
  | "webhook_secret"
  | "custom_header";

export interface Credential {
  id: string;
  workspace_id: string;
  name: string;
  credential_type: CredentialType;
  description: string | null;
  masked_preview: string;
  created_at: string;
  updated_at: string;
}

export interface NotificationItem {
  id: string;
  workspace_id: string;
  workflow_id: string | null;
  execution_id: string | null;
  title: string;
  message: string;
  severity: "info" | "success" | "warning" | "error";
  is_read: boolean;
  created_at: string;
}

export interface DashboardStats {
  total_workflows: number;
  active_workflows: number;
  total_executions: number;
  successful_executions: number;
  failed_executions: number;
  running_executions: number;
  success_rate: number;
  avg_duration_ms: number;
  total_credentials: number;
  unread_notifications: number;
  executions_by_day: Array<{
    date: string;
    completed: number;
    failed: number;
    total: number;
  }>;
}

export interface DashboardActivityItem {
  id: string;
  kind: "execution" | "workflow" | "notification";
  title: string;
  subtitle: string;
  status: string;
  workflow_id: string | null;
  execution_id: string | null;
  timestamp: string;
}

export interface WorkflowTemplate {
  id: string;
  name: string;
  description: string;
  category: string;
  tags: string[];
  difficulty: "Beginner" | "Intermediate" | "Advanced";
  trigger_type: string;
  node_count: number;
  definition: WorkflowDefinition;
}

export interface LiveExecutionEvent {
  event: string;
  timestamp?: string;
  execution_id?: string;
  workflow_id?: string;
  workflow_name?: string;
  node_id?: string;
  node_label?: string;
  status?: string;
  duration_ms?: number;
  error?: string;
  output?: Record<string, unknown>;
  log?: string;
  notification?: NotificationItem;
}

import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";
import { useAuthStore } from "@/stores/authStore";
import type {
  AuthResponse,
  Credential,
  CredentialType,
  DashboardActivityItem,
  DashboardStats,
  ExecutionDetail,
  ExecutionLog,
  ExecutionSummary,
  NodeMetadata,
  NotificationItem,
  User,
  ValidationResult,
  Workflow,
  WorkflowDefinition,
  WorkflowSummary,
  WorkflowTemplate,
  Workspace,
} from "@/types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = useAuthStore.getState().accessToken;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let refreshPromise: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const { refreshToken, setSession, clearSession } = useAuthStore.getState();
  if (!refreshToken) {
    clearSession();
    return null;
  }
  try {
    const resp = await axios.post<AuthResponse>(`${API_BASE_URL}/auth/refresh`, {
      refresh_token: refreshToken,
    });
    setSession(resp.data);
    return resp.data.access_token;
  } catch {
    clearSession();
    return null;
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    const isAuthRoute =
      original?.url?.includes("/auth/login") ||
      original?.url?.includes("/auth/register") ||
      original?.url?.includes("/auth/refresh");

    if (error.response?.status === 401 && original && !original._retry && !isAuthRoute) {
      original._retry = true;
      if (!refreshPromise) {
        refreshPromise = refreshAccessToken().finally(() => {
          refreshPromise = null;
        });
      }
      const newToken = await refreshPromise;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return apiClient(original);
      }
    }
    return Promise.reject(error);
  }
);

export const api = {
  // Auth
  register: (payload: { email: string; full_name: string; password: string; workspace_name?: string }) =>
    apiClient.post<AuthResponse>("/auth/register", payload).then((r) => r.data),
  login: (payload: { email: string; password: string }) =>
    apiClient.post<AuthResponse>("/auth/login", payload).then((r) => r.data),
  logout: (refresh_token: string | null) =>
    apiClient.post("/auth/logout", { refresh_token }).then(() => undefined),
  me: () => apiClient.get<{ user: User; workspace: Workspace }>("/auth/me").then((r) => r.data),
  updateProfile: (payload: Partial<Pick<User, "full_name" | "avatar_color" | "theme_preference" | "compact_sidebar" | "email_notifications">>) =>
    apiClient.put<User>("/auth/me", payload).then((r) => r.data),
  changePassword: (payload: { current_password: string; new_password: string }) =>
    apiClient.post<{ message: string }>("/auth/change-password", payload).then((r) => r.data),
  updateWorkspace: (payload: Partial<Pick<Workspace, "name" | "description" | "timezone" | "default_timeout_seconds">>) =>
    apiClient.put<Workspace>("/auth/workspace", payload).then((r) => r.data),

  // Dashboard
  getDashboardStats: (days = 14) =>
    apiClient.get<DashboardStats>("/dashboard/stats", { params: { days } }).then((r) => r.data),
  getDashboardActivity: (limit = 15) =>
    apiClient.get<DashboardActivityItem[]>("/dashboard/activity", { params: { limit } }).then((r) => r.data),

  // Nodes catalog
  getNodeCatalog: () => apiClient.get<NodeMetadata[]>("/nodes/catalog").then((r) => r.data),

  // Workflows
  listWorkflows: (params?: { search?: string; status?: string }) =>
    apiClient.get<{ items: WorkflowSummary[]; total: number }>("/workflows", { params }).then((r) => r.data),
  getWorkflow: (id: string) => apiClient.get<Workflow>(`/workflows/${id}`).then((r) => r.data),
  createWorkflow: (payload: { name: string; description?: string; tags?: string[]; definition?: WorkflowDefinition }) =>
    apiClient.post<Workflow>("/workflows", payload).then((r) => r.data),
  updateWorkflow: (
    id: string,
    payload: {
      name?: string;
      description?: string;
      tags?: string[];
      definition?: WorkflowDefinition;
      change_note?: string;
      webhook_secret?: string;
      clear_webhook_secret?: boolean;
    }
  ) => apiClient.put<Workflow>(`/workflows/${id}`, payload).then((r) => r.data),
  deleteWorkflow: (id: string) => apiClient.delete(`/workflows/${id}`).then(() => undefined),
  duplicateWorkflow: (id: string) => apiClient.post<Workflow>(`/workflows/${id}/duplicate`).then((r) => r.data),
  validateWorkflow: (id: string) => apiClient.post<ValidationResult>(`/workflows/${id}/validate`).then((r) => r.data),
  activateWorkflow: (id: string) => apiClient.post<Workflow>(`/workflows/${id}/activate`).then((r) => r.data),
  deactivateWorkflow: (id: string) => apiClient.post<Workflow>(`/workflows/${id}/deactivate`).then((r) => r.data),
  executeWorkflow: (id: string, input_data: Record<string, unknown> = {}) =>
    apiClient.post<ExecutionDetail>(`/workflows/${id}/execute`, { input_data, trigger_type: "manual" }).then((r) => r.data),

  // Executions
  listExecutions: (params?: { status?: string; workflow_id?: string; trigger_type?: string; limit?: number; offset?: number }) =>
    apiClient.get<{ items: ExecutionSummary[]; total: number }>("/executions", { params }).then((r) => r.data),
  getExecution: (id: string) => apiClient.get<ExecutionDetail>(`/executions/${id}`).then((r) => r.data),
  getExecutionLogs: (id: string, level?: string) =>
    apiClient.get<ExecutionLog[]>(`/executions/${id}/logs`, { params: level ? { level } : undefined }).then((r) => r.data),
  retryExecution: (id: string) => apiClient.post<ExecutionDetail>(`/executions/${id}/retry`).then((r) => r.data),

  // Credentials
  listCredentials: () => apiClient.get<Credential[]>("/credentials").then((r) => r.data),
  createCredential: (payload: { name: string; credential_type: CredentialType; description?: string; data: Record<string, unknown> }) =>
    apiClient.post<Credential>("/credentials", payload).then((r) => r.data),
  updateCredential: (id: string, payload: { name?: string; description?: string; data?: Record<string, unknown> }) =>
    apiClient.put<Credential>(`/credentials/${id}`, payload).then((r) => r.data),
  deleteCredential: (id: string) => apiClient.delete(`/credentials/${id}`).then(() => undefined),

  // Notifications
  listNotifications: () => apiClient.get<NotificationItem[]>("/notifications").then((r) => r.data),
  markNotificationRead: (id: string) => apiClient.post<NotificationItem>(`/notifications/${id}/read`).then((r) => r.data),
  markAllNotificationsRead: () => apiClient.post<{ marked_read: number }>("/notifications/read-all").then((r) => r.data),

  // Templates
  listTemplates: () => apiClient.get<WorkflowTemplate[]>("/templates").then((r) => r.data),
  useTemplate: (id: string) => apiClient.post<Workflow>(`/templates/${id}/use`).then((r) => r.data),

  // WebSocket short-lived one-time auth ticket
  createWsTicket: () =>
    apiClient.post<{ ticket: string; expires_in: number }>("/ws/ticket").then((r) => r.data),
};

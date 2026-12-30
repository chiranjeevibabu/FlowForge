import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Copy,
  Edit3,
  Play,
  Plus,
  Power,
  Search,
  Trash2,
  Workflow as WorkflowIcon,
} from "lucide-react";
import { toast } from "sonner";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Label,
  Modal,
  PageHeader,
  Select,
  Spinner,
  Textarea,
} from "@/components/ui";
import { api } from "@/services/api";
import type { WorkflowSummary } from "@/types";
import { cn, extractApiError, formatRelativeTime, statusColorClasses } from "@/utils";

export function WorkflowsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<WorkflowSummary | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<WorkflowSummary | null>(null);

  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newTags, setNewTags] = useState("");
  const [renameValue, setRenameValue] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["workflows", search, statusFilter],
    queryFn: () =>
      api.listWorkflows({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
      }),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["workflows"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
  };

  const createMut = useMutation({
    mutationFn: () =>
      api.createWorkflow({
        name: newName.trim(),
        description: newDesc.trim() || undefined,
        tags: newTags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      }),
    onSuccess: (wf) => {
      toast.success("Workflow created");
      setCreateOpen(false);
      setNewName("");
      setNewDesc("");
      setNewTags("");
      refresh();
      navigate(`/workflows/${wf.id}`);
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const renameMut = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => api.updateWorkflow(id, { name }),
    onSuccess: () => {
      toast.success("Workflow renamed");
      setRenameTarget(null);
      refresh();
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const duplicateMut = useMutation({
    mutationFn: (id: string) => api.duplicateWorkflow(id),
    onSuccess: () => {
      toast.success("Workflow duplicated");
      refresh();
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const toggleActiveMut = useMutation({
    mutationFn: (wf: WorkflowSummary) => (wf.is_active ? api.deactivateWorkflow(wf.id) : api.activateWorkflow(wf.id)),
    onSuccess: (wf) => {
      toast.success(wf.is_active ? "Workflow activated" : "Workflow deactivated");
      refresh();
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteWorkflow(id),
    onSuccess: () => {
      toast.success("Workflow deleted");
      setDeleteTarget(null);
      refresh();
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const runMut = useMutation({
    mutationFn: (id: string) => api.executeWorkflow(id, {}),
    onSuccess: (ex) => {
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      if (ex.status === "completed") {
        toast.success(`Execution completed in ${ex.duration_ms ?? 0}ms`);
      } else {
        toast.error(`Execution ${ex.status}: ${ex.error_message || "Check logs"}`);
      }
      navigate(`/executions/${ex.id}`);
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const workflows = data?.items || [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Workflows"
        description="Create, configure, activate, and execute automation workflows."
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            Create Workflow
          </Button>
        }
      />

      {/* Filter Bar */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search workflows by name or description..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-full sm:w-44">
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="draft">Draft</option>
          <option value="inactive">Inactive</option>
        </Select>
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center">
          <Spinner />
        </div>
      ) : workflows.length === 0 ? (
        <EmptyState
          icon={WorkflowIcon}
          title={search || statusFilter ? "No matching workflows" : "No workflows yet"}
          description={
            search || statusFilter
              ? "Try clearing your search or status filter."
              : "Create your first visual automation workflow or start from a template."
          }
          action={
            !search && !statusFilter ? (
              <div className="flex items-center gap-2">
                <Button onClick={() => setCreateOpen(true)}>
                  <Plus className="h-4 w-4" />
                  Create Workflow
                </Button>
                <Button variant="outline" onClick={() => navigate("/templates")}>
                  Use Template
                </Button>
              </div>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3">
          {workflows.map((wf) => (
            <Card
              key={wf.id}
              className="group flex flex-col justify-between p-4 hover:border-primary/40 transition-colors"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <button
                    onClick={() => navigate(`/workflows/${wf.id}`)}
                    className="text-left min-w-0"
                  >
                    <h3 className="truncate text-sm font-semibold group-hover:text-primary transition-colors">
                      {wf.name}
                    </h3>
                  </button>
                  <Badge className={statusColorClasses(wf.status)}>{wf.status}</Badge>
                </div>
                <p className="mt-1.5 line-clamp-2 min-h-[32px] text-xs text-muted-foreground">
                  {wf.description || "No description provided."}
                </p>

                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  <span className="rounded border border-border bg-muted/50 px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">
                    v{wf.version_number}
                  </span>
                  <span className="rounded border border-border bg-muted/50 px-1.5 py-0.5 text-[10px] text-muted-foreground">
                    {wf.node_count} node{wf.node_count === 1 ? "" : "s"}
                  </span>
                  {wf.tags.slice(0, 3).map((tag) => (
                    <span
                      key={tag}
                      className="rounded border border-primary/20 bg-primary/5 px-1.5 py-0.5 text-[10px] text-primary"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                <span className="text-[11px] text-muted-foreground">
                  Updated {formatRelativeTime(wf.updated_at)}
                </span>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => runMut.mutate(wf.id)}
                    className="rounded-md p-1.5 text-muted-foreground hover:bg-emerald-500/10 hover:text-emerald-500 transition-colors"
                    title="Run now"
                    aria-label="Run workflow"
                  >
                    <Play className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => toggleActiveMut.mutate(wf)}
                    className={cn(
                      "rounded-md p-1.5 transition-colors",
                      wf.is_active
                        ? "text-emerald-500 hover:bg-emerald-500/10"
                        : "text-muted-foreground hover:bg-muted hover:text-foreground"
                    )}
                    title={wf.is_active ? "Deactivate" : "Activate"}
                    aria-label="Toggle active"
                  >
                    <Power className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => {
                      setRenameTarget(wf);
                      setRenameValue(wf.name);
                    }}
                    className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
                    title="Rename"
                    aria-label="Rename workflow"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => duplicateMut.mutate(wf.id)}
                    className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
                    title="Duplicate"
                    aria-label="Duplicate workflow"
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => setDeleteTarget(wf)}
                    className="rounded-md p-1.5 text-muted-foreground hover:bg-rose-500/10 hover:text-rose-500 transition-colors"
                    title="Delete"
                    aria-label="Delete workflow"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Create Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Workflow"
        description="Start a new automation flow and open it in the visual editor."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!newName.trim()) {
              toast.error("Please enter a workflow name.");
              return;
            }
            createMut.mutate();
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="wf-name">Workflow Name</Label>
            <Input
              id="wf-name"
              placeholder="e.g. Order Alert Pipeline"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              autoFocus
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-desc">Description</Label>
            <Textarea
              id="wf-desc"
              placeholder="What does this workflow automate?"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-tags">Tags (comma-separated)</Label>
            <Input
              id="wf-tags"
              placeholder="orders, webhooks, alerts"
              value={newTags}
              onChange={(e) => setNewTags(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={createMut.isPending}>
              Create &amp; Open Editor
            </Button>
          </div>
        </form>
      </Modal>

      {/* Rename Modal */}
      <Modal open={!!renameTarget} onClose={() => setRenameTarget(null)} title="Rename Workflow">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!renameTarget || !renameValue.trim()) return;
            renameMut.mutate({ id: renameTarget.id, name: renameValue.trim() });
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="rename-input">New Name</Label>
            <Input
              id="rename-input"
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              autoFocus
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setRenameTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={renameMut.isPending}>
              Save Name
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirm Modal */}
      <Modal
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete Workflow"
        description={`Are you sure you want to delete "${deleteTarget?.name}"? All associated execution history will be removed.`}
      >
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            isLoading={deleteMut.isPending}
            onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
          >
            Delete Workflow
          </Button>
        </div>
      </Modal>
    </div>
  );
}

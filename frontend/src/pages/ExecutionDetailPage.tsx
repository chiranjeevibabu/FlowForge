import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  ExternalLink,
  MinusCircle,
  RotateCcw,
} from "lucide-react";
import { toast } from "sonner";
import { NodeIcon, getNodeIconName } from "@/components/NodeIcon";
import { Badge, Button, Card, EmptyState, Select, Spinner } from "@/components/ui";
import { api } from "@/services/api";
import { cn, extractApiError, formatDateTime, formatDuration, statusColorClasses } from "@/utils";

export function ExecutionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [logLevel, setLogLevel] = useState("");

  const { data: execution, isLoading, error } = useQuery({
    queryKey: ["execution", id],
    queryFn: () => api.getExecution(id!),
    enabled: Boolean(id),
  });

  const retryMut = useMutation({
    mutationFn: () => api.retryExecution(id!),
    onSuccess: (next) => {
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      toast.success(`Retried execution (${next.status})`);
      navigate(`/executions/${next.id}`);
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <Spinner />
      </div>
    );
  }

  if (error || !execution) {
    return (
      <EmptyState
        icon={AlertCircle}
        title="Execution not found"
        description={extractApiError(error, "Could not load this execution record.")}
        action={
          <Button variant="outline" onClick={() => navigate("/executions")}>
            Back to History
          </Button>
        }
      />
    );
  }

  const activeNodeResult =
    execution.node_results.find((n) => n.node_id === selectedNodeId) || execution.node_results[0] || null;

  const filteredLogs = execution.logs.filter((l) => !logLevel || l.level === logLevel);

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" onClick={() => navigate("/executions")} aria-label="Back">
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight">{execution.workflow_name_snapshot}</h1>
              <Badge className={statusColorClasses(execution.status)}>{execution.status}</Badge>
            </div>
            <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">Execution ID: {execution.id}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link to={`/workflows/${execution.workflow_id}`}>
            <Button variant="outline" size="sm">
              Open Workflow
              <ExternalLink className="h-3.5 w-3.5" />
            </Button>
          </Link>
          {(execution.status === "failed" || execution.status === "timed_out") && (
            <Button size="sm" onClick={() => retryMut.mutate()} isLoading={retryMut.isPending}>
              <RotateCcw className="h-3.5 w-3.5" />
              Retry Run
            </Button>
          )}
        </div>
      </div>

      {/* Summary metrics */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Card className="p-3.5">
          <p className="text-[11px] text-muted-foreground">Trigger</p>
          <p className="mt-1 text-sm font-semibold capitalize">{execution.trigger_type}</p>
        </Card>
        <Card className="p-3.5">
          <p className="text-[11px] text-muted-foreground">Duration</p>
          <p className="mt-1 text-sm font-semibold font-mono">{formatDuration(execution.duration_ms)}</p>
        </Card>
        <Card className="p-3.5">
          <p className="text-[11px] text-muted-foreground">Started</p>
          <p className="mt-1 text-xs font-medium">{formatDateTime(execution.started_at || execution.created_at)}</p>
        </Card>
        <Card className="p-3.5">
          <p className="text-[11px] text-muted-foreground">Completed</p>
          <p className="mt-1 text-xs font-medium">{formatDateTime(execution.completed_at)}</p>
        </Card>
      </div>

      {execution.error_message && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-600 dark:text-rose-400">
          <p className="font-semibold mb-1">Execution Error</p>
          <p className="font-mono break-all">{execution.error_message}</p>
        </div>
      )}

      {/* Node Results split */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="p-4">
          <h2 className="mb-3 text-sm font-semibold">Node Timeline ({execution.node_results.length})</h2>
          <div className="space-y-1.5">
            {execution.node_results.map((nr) => (
              <button
                key={nr.id}
                onClick={() => setSelectedNodeId(nr.node_id)}
                className={cn(
                  "flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-left transition-colors",
                  activeNodeResult?.id === nr.id
                    ? "border-primary bg-primary/5"
                    : "border-border hover:bg-muted/50"
                )}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <NodeIcon name={getNodeIconName(nr.node_type)} className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium">{nr.node_label}</p>
                    <p className="truncate text-[10px] font-mono text-muted-foreground">{nr.node_type}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="font-mono text-[10px] text-muted-foreground">{formatDuration(nr.duration_ms)}</span>
                  {nr.status === "completed" ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                  ) : nr.status === "failed" ? (
                    <AlertCircle className="h-3.5 w-3.5 text-rose-500" />
                  ) : nr.status === "skipped" ? (
                    <MinusCircle className="h-3.5 w-3.5 text-slate-400" />
                  ) : (
                    <Clock className="h-3.5 w-3.5 text-sky-500" />
                  )}
                </div>
              </button>
            ))}
          </div>
        </Card>

        <Card className="p-4 lg:col-span-2 space-y-4">
          {activeNodeResult ? (
            <>
              <div className="flex items-center justify-between border-b border-border pb-3">
                <div>
                  <h2 className="text-sm font-semibold">{activeNodeResult.node_label}</h2>
                  <p className="text-[11px] font-mono text-muted-foreground">
                    {activeNodeResult.node_type} · {formatDuration(activeNodeResult.duration_ms)}
                  </p>
                </div>
                <Badge className={statusColorClasses(activeNodeResult.status)}>{activeNodeResult.status}</Badge>
              </div>

              {activeNodeResult.error_message && (
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs font-mono text-rose-500">
                  {activeNodeResult.error_message}
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
                <div>
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Input Data
                  </p>
                  <pre className="max-h-72 overflow-auto rounded-lg border border-border bg-muted/50 p-3 font-mono text-[11px]">
                    {JSON.stringify(activeNodeResult.input_data ?? {}, null, 2)}
                  </pre>
                </div>
                <div>
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Output Data
                  </p>
                  <pre className="max-h-72 overflow-auto rounded-lg border border-border bg-muted/50 p-3 font-mono text-[11px]">
                    {JSON.stringify(activeNodeResult.output_data ?? {}, null, 2)}
                  </pre>
                </div>
              </div>
            </>
          ) : (
            <p className="py-12 text-center text-xs text-muted-foreground">No node results recorded.</p>
          )}
        </Card>
      </div>

      {/* Execution Logs */}
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold">Execution Logs ({filteredLogs.length})</h2>
          <Select value={logLevel} onChange={(e) => setLogLevel(e.target.value)} className="h-8 w-36 text-xs">
            <option value="">All levels</option>
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="error">Error</option>
          </Select>
        </div>
        <div className="max-h-72 overflow-y-auto bg-background/60 p-3 font-mono text-[11px] space-y-1.5">
          {filteredLogs.length === 0 ? (
            <p className="text-muted-foreground py-4 text-center">No log entries found.</p>
          ) : (
            filteredLogs.map((l) => (
              <div key={l.id} className="flex items-start gap-2.5">
                <span className="shrink-0 text-muted-foreground">{formatDateTime(l.created_at)}</span>
                <span
                  className={cn(
                    "shrink-0 uppercase font-semibold w-12",
                    l.level === "error"
                      ? "text-rose-500"
                      : l.level === "warning"
                      ? "text-amber-500"
                      : "text-emerald-500"
                  )}
                >
                  {l.level}
                </span>
                <span className="text-foreground/90 break-all">{l.message}</span>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
}

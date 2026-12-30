import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ArrowRight, RefreshCw, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, EmptyState, PageHeader, Select, Spinner } from "@/components/ui";
import { api } from "@/services/api";
import { extractApiError, formatDateTime, formatDuration, statusColorClasses } from "@/utils";

export function ExecutionsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [triggerFilter, setTriggerFilter] = useState("");

  const { data, isLoading, isFetching, refetch } = useQuery({
    queryKey: ["executions", statusFilter, triggerFilter],
    queryFn: () =>
      api.listExecutions({
        status: statusFilter || undefined,
        trigger_type: triggerFilter || undefined,
        limit: 100,
      }),
  });

  const retryMut = useMutation({
    mutationFn: (id: string) => api.retryExecution(id),
    onSuccess: (ex) => {
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      toast.success(`Retry execution ${ex.status}`);
      navigate(`/executions/${ex.id}`);
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const items = data?.items || [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Executions"
        description="Inspect workflow execution history, durations, errors, and retry failed runs."
        actions={
          <Button variant="outline" onClick={() => refetch()} isLoading={isFetching}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
        }
      />

      <div className="flex flex-col gap-2.5 sm:flex-row">
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-full sm:w-44">
          <option value="">All statuses</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="timed_out">Timed out</option>
          <option value="running">Running</option>
          <option value="pending">Pending</option>
        </Select>
        <Select value={triggerFilter} onChange={(e) => setTriggerFilter(e.target.value)} className="w-full sm:w-44">
          <option value="">All triggers</option>
          <option value="manual">Manual</option>
          <option value="webhook">Webhook</option>
          <option value="schedule">Schedule</option>
          <option value="retry">Retry</option>
        </Select>
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center">
          <Spinner />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No executions found"
          description={
            statusFilter || triggerFilter
              ? "No execution records match your active filters."
              : "Execute any workflow to record its history, node outputs, and logs here."
          }
          action={
            <Button variant="outline" onClick={() => navigate("/workflows")}>
              Go to Workflows
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                <tr>
                  <th className="px-4 py-3 font-medium">Workflow</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Trigger</th>
                  <th className="px-4 py-3 font-medium">Duration</th>
                  <th className="px-4 py-3 font-medium">Started</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {items.map((ex) => (
                  <tr
                    key={ex.id}
                    className="hover:bg-muted/40 transition-colors cursor-pointer"
                    onClick={() => navigate(`/executions/${ex.id}`)}
                  >
                    <td className="px-4 py-3">
                      <p className="font-medium text-foreground">{ex.workflow_name_snapshot}</p>
                      {ex.error_message && (
                        <p className="mt-0.5 max-w-md truncate text-[11px] text-rose-500">{ex.error_message}</p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <Badge className={statusColorClasses(ex.status)}>{ex.status}</Badge>
                    </td>
                    <td className="px-4 py-3 capitalize text-muted-foreground">{ex.trigger_type}</td>
                    <td className="px-4 py-3 font-mono text-muted-foreground">{formatDuration(ex.duration_ms)}</td>
                    <td className="px-4 py-3 text-muted-foreground">{formatDateTime(ex.started_at || ex.created_at)}</td>
                    <td className="px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1">
                        {(ex.status === "failed" || ex.status === "timed_out") && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => retryMut.mutate(ex.id)}
                            isLoading={retryMut.isPending}
                          >
                            <RotateCcw className="h-3 w-3" />
                            Retry
                          </Button>
                        )}
                        <Button size="sm" variant="ghost" onClick={() => navigate(`/executions/${ex.id}`)}>
                          Details
                          <ArrowRight className="h-3 w-3" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

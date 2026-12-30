import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  LayoutTemplate,
  Plus,
  Workflow,
  XCircle,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { Badge, Button, Card, EmptyState, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/services/api";
import { cn, extractApiError, formatDuration, formatRelativeTime, statusColorClasses } from "@/utils";

export function DashboardPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: stats, isLoading: statsLoading, error: statsError } = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: () => api.getDashboardStats(14),
  });

  const { data: activity = [] } = useQuery({
    queryKey: ["dashboard-activity"],
    queryFn: () => api.getDashboardActivity(12),
  });

  const { data: recentExecs } = useQuery({
    queryKey: ["executions", "recent"],
    queryFn: () => api.listExecutions({ limit: 6 }),
  });

  const quickCreateMut = useMutation({
    mutationFn: () =>
      api.createWorkflow({
        name: "Untitled Workflow",
        description: "Created from dashboard quick action",
      }),
    onSuccess: (wf) => {
      queryClient.invalidateQueries({ queryKey: ["workflows"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      navigate(`/workflows/${wf.id}`);
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  if (statsLoading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <Spinner className="h-6 w-6" />
      </div>
    );
  }

  if (statsError || !stats) {
    return (
      <EmptyState
        icon={XCircle}
        title="Unable to load dashboard"
        description={extractApiError(statsError, "Could not retrieve metrics from the backend.")}
      />
    );
  }

  const statCards = [
    {
      label: "Total Workflows",
      value: stats.total_workflows,
      sub: `${stats.active_workflows} active`,
      icon: Workflow,
      accent: "text-indigo-500 bg-indigo-500/10",
    },
    {
      label: "Active Workflows",
      value: stats.active_workflows,
      sub: stats.total_workflows > 0 ? `${Math.round((stats.active_workflows / stats.total_workflows) * 100)}% enabled` : "None active",
      icon: Zap,
      accent: "text-amber-500 bg-amber-500/10",
    },
    {
      label: "Total Executions",
      value: stats.total_executions,
      sub: `Avg ${formatDuration(stats.avg_duration_ms)}`,
      icon: Activity,
      accent: "text-sky-500 bg-sky-500/10",
    },
    {
      label: "Successful Runs",
      value: stats.successful_executions,
      sub: `${stats.success_rate.toFixed(1)}% success rate`,
      icon: CheckCircle2,
      accent: "text-emerald-500 bg-emerald-500/10",
    },
    {
      label: "Failed Runs",
      value: stats.failed_executions,
      sub: stats.running_executions > 0 ? `${stats.running_executions} running` : "No active errors",
      icon: XCircle,
      accent: "text-rose-500 bg-rose-500/10",
    },
  ];

  const isBrandNew = stats.total_workflows === 0 && stats.total_executions === 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Real-time overview of your workspace workflows and execution health."
        actions={
          <>
            <Button variant="outline" onClick={() => navigate("/templates")}>
              <LayoutTemplate className="h-4 w-4" />
              Templates
            </Button>
            <Button onClick={() => quickCreateMut.mutate()} isLoading={quickCreateMut.isPending}>
              <Plus className="h-4 w-4" />
              New Workflow
            </Button>
          </>
        }
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {statCards.map((card) => (
          <Card key={card.label} className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground">{card.label}</span>
              <div className={cn("flex h-7 w-7 items-center justify-center rounded-lg", card.accent)}>
                <card.icon className="h-3.5 w-3.5" />
              </div>
            </div>
            <p className="mt-3 text-2xl font-semibold tracking-tight font-mono">{card.value}</p>
            <p className="mt-1 text-[11px] text-muted-foreground">{card.sub}</p>
          </Card>
        ))}
      </div>

      {isBrandNew ? (
        <EmptyState
          icon={Workflow}
          title="Welcome to FlowForge"
          description="Your workspace is ready. Create a blank workflow or start from one of our pre-built automation templates to see real-time executions here."
          action={
            <div className="flex items-center gap-2">
              <Button onClick={() => quickCreateMut.mutate()} isLoading={quickCreateMut.isPending}>
                <Plus className="h-4 w-4" />
                Create First Workflow
              </Button>
              <Button variant="outline" onClick={() => navigate("/templates")}>
                Browse Templates
              </Button>
            </div>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {/* Chart */}
          <Card className="p-5 lg:col-span-2">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold">Execution Volume (14 days)</h2>
                <p className="text-xs text-muted-foreground">Completed vs. failed workflow runs from PostgreSQL history</p>
              </div>
              <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  Completed
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-rose-500" />
                  Failed
                </span>
              </div>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={stats.executions_by_day} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                  <defs>
                    <linearGradient id="fillCompleted" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#10b981" stopOpacity={0.0} />
                    </linearGradient>
                    <linearGradient id="fillFailed" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                    tickFormatter={(v: string) => v.slice(5)}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "hsl(var(--surface))",
                      border: "1px solid hsl(var(--border))",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="completed"
                    stroke="#10b981"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#fillCompleted)"
                  />
                  <Area
                    type="monotone"
                    dataKey="failed"
                    stroke="#f43f5e"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#fillFailed)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>

          {/* Activity Feed */}
          <Card className="p-5 flex flex-col">
            <h2 className="text-sm font-semibold">Recent Activity</h2>
            <p className="text-xs text-muted-foreground mb-4">Latest runs, edits, and alerts</p>
            <div className="flex-1 space-y-3 overflow-y-auto max-h-64 pr-1">
              {activity.length === 0 ? (
                <p className="text-xs text-muted-foreground py-8 text-center">No activity recorded yet.</p>
              ) : (
                activity.map((item) => {
                  const target = item.execution_id
                    ? `/executions/${item.execution_id}`
                    : item.workflow_id
                    ? `/workflows/${item.workflow_id}`
                    : "/workflows";
                  return (
                    <Link
                      key={item.id}
                      to={target}
                      className="flex items-start justify-between gap-2 rounded-lg p-2 -mx-2 hover:bg-muted/60 transition-colors"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium">{item.title}</p>
                        <p className="truncate text-[11px] text-muted-foreground">{item.subtitle}</p>
                      </div>
                      <div className="shrink-0 text-right">
                        <Badge className={statusColorClasses(item.status)}>{item.status}</Badge>
                        <p className="mt-1 text-[10px] text-muted-foreground">{formatRelativeTime(item.timestamp)}</p>
                      </div>
                    </Link>
                  );
                })
              )}
            </div>
          </Card>
        </div>
      )}

      {/* Recent Executions Table */}
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <div>
            <h2 className="text-sm font-semibold">Recent Executions</h2>
            <p className="text-xs text-muted-foreground">Most recent workflow execution records</p>
          </div>
          <Link to="/executions" className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
            View all
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {!recentExecs?.items.length ? (
          <div className="px-5 py-10 text-center text-xs text-muted-foreground">
            No executions yet. Open a workflow and click <span className="font-medium text-foreground">Run</span> to execute it.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Workflow</th>
                  <th className="px-5 py-2.5 font-medium">Trigger</th>
                  <th className="px-5 py-2.5 font-medium">Status</th>
                  <th className="px-5 py-2.5 font-medium">Duration</th>
                  <th className="px-5 py-2.5 font-medium text-right">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {recentExecs.items.map((ex) => (
                  <tr
                    key={ex.id}
                    onClick={() => navigate(`/executions/${ex.id}`)}
                    className="cursor-pointer hover:bg-muted/40 transition-colors"
                  >
                    <td className="px-5 py-3 font-medium">{ex.workflow_name_snapshot}</td>
                    <td className="px-5 py-3 capitalize text-muted-foreground">{ex.trigger_type}</td>
                    <td className="px-5 py-3">
                      <Badge className={statusColorClasses(ex.status)}>{ex.status}</Badge>
                    </td>
                    <td className="px-5 py-3 font-mono text-muted-foreground">{formatDuration(ex.duration_ms)}</td>
                    <td className="px-5 py-3 text-right text-muted-foreground">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {formatRelativeTime(ex.created_at)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

import { memo } from "react";
import { Handle, Position, type NodeProps, type Node } from "@xyflow/react";
import { AlertCircle, CheckCircle2, Loader2, MinusCircle } from "lucide-react";
import { NodeIcon, getNodeCategory, getNodeIconName } from "@/components/NodeIcon";
import type { FlowNodeData } from "@/types";
import { CATEGORY_STYLES, cn, formatDuration } from "@/utils";

function getSubtitle(data: FlowNodeData): string {
  const cfg = data.config || {};
  switch (data.nodeType) {
    case "http_request":
      return `${String(cfg.method || "GET")} ${String(cfg.url || "").replace(/^https?:\/\//, "").slice(0, 28) || "Unconfigured"}`;
    case "scheduled_trigger":
      return `Cron: ${String(cfg.cron || "—")}`;
    case "webhook_trigger":
      return `HTTP ${String(cfg.http_method || "POST")} endpoint`;
    case "manual_trigger":
      return "Click Run to trigger";
    case "if_else":
      return `${String(cfg.left || "?")} ${String(cfg.operator || "==")} ${String(cfg.right || "")}`.slice(0, 32);
    case "switch": {
      const count = Array.isArray(cfg.cases) ? cfg.cases.length : 0;
      return `${count} rule${count === 1 ? "" : "s"} + default`;
    }
    case "merge":
      return `Mode: ${String(cfg.mode || "combine_objects")}`;
    case "notification":
      return String(cfg.title || "In-app notification").slice(0, 30);
    case "email":
      return String(cfg.to || "Configure recipient").slice(0, 30);
    case "delay":
      return `Wait ${String(cfg.seconds ?? 0)}s`;
    case "set_variable": {
      const vars = Array.isArray(cfg.variables) ? cfg.variables.length : 0;
      return `${vars} variable${vars === 1 ? "" : "s"}`;
    }
    case "transform_data": {
      const ops = Array.isArray(cfg.operations) ? cfg.operations.length : 0;
      return `${ops} operation${ops === 1 ? "" : "s"}`;
    }
    default:
      return data.nodeType;
  }
}

export const FlowNode = memo(({ data, selected }: NodeProps<Node<FlowNodeData>>) => {
  const category = getNodeCategory(data.nodeType);
  const style = CATEGORY_STYLES[category];
  const isTrigger = category === "trigger";
  const status = data.runStatus || "idle";

  const switchCases =
    data.nodeType === "switch" && Array.isArray(data.config?.cases)
      ? (data.config.cases as Array<{ handle?: string; label?: string }>)
      : [];

  const statusBorder =
    status === "running"
      ? "border-sky-500 animate-pulse-ring"
      : status === "completed"
      ? "border-emerald-500"
      : status === "failed"
      ? "border-rose-500"
      : status === "skipped"
      ? "border-slate-500/50 opacity-70"
      : selected
      ? "border-primary ring-2 ring-primary/25"
      : "border-border hover:border-muted-foreground/50";

  return (
    <div
      className={cn(
        "relative w-[228px] rounded-xl border bg-surface text-foreground shadow-lg transition-all duration-150",
        statusBorder
      )}
    >
      {/* Category top accent bar */}
      <div
        className="h-1 w-full rounded-t-[11px]"
        style={{ backgroundColor: style.color }}
      />

      {/* Input handle (non-trigger nodes) */}
      {!isTrigger && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-3 !w-3 !border-2 !border-surface !bg-muted-foreground hover:!bg-primary transition-colors"
        />
      )}

      <div className="p-3">
        <div className="flex items-start gap-2.5">
          <div
            className={cn(
              "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border",
              style.bg,
              style.text,
              style.border
            )}
          >
            <NodeIcon name={getNodeIconName(data.nodeType)} className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center justify-between gap-1">
              <p className="truncate text-[13px] font-semibold leading-tight">{data.label}</p>
              {status === "running" && <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-sky-500" />}
              {status === "completed" && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" />}
              {status === "failed" && <AlertCircle className="h-3.5 w-3.5 shrink-0 text-rose-500" />}
              {status === "skipped" && <MinusCircle className="h-3.5 w-3.5 shrink-0 text-slate-400" />}
            </div>
            <p className="mt-0.5 truncate text-[11px] text-muted-foreground font-mono">
              {getSubtitle(data)}
            </p>
          </div>
        </div>

        {(data.lastDurationMs !== null && data.lastDurationMs !== undefined) || data.lastError ? (
          <div className="mt-2 flex items-center justify-between border-t border-border/70 pt-1.5 text-[10px]">
            {data.lastError ? (
              <span className="truncate text-rose-500">{data.lastError}</span>
            ) : (
              <span className="text-muted-foreground capitalize">{status}</span>
            )}
            {data.lastDurationMs !== null && data.lastDurationMs !== undefined && (
              <span className="shrink-0 font-mono text-muted-foreground">{formatDuration(data.lastDurationMs)}</span>
            )}
          </div>
        ) : null}
      </div>

      {/* Output handles */}
      {data.nodeType === "if_else" ? (
        <>
          <Handle
            type="source"
            id="true"
            position={Position.Right}
            style={{ top: "36%" }}
            className="!h-3 !w-3 !border-2 !border-surface !bg-emerald-500"
          />
          <span className="pointer-events-none absolute -right-9 top-[29%] text-[10px] font-medium text-emerald-500">
            True
          </span>
          <Handle
            type="source"
            id="false"
            position={Position.Right}
            style={{ top: "70%" }}
            className="!h-3 !w-3 !border-2 !border-surface !bg-rose-500"
          />
          <span className="pointer-events-none absolute -right-10 top-[63%] text-[10px] font-medium text-rose-500">
            False
          </span>
        </>
      ) : data.nodeType === "switch" ? (
        <>
          {switchCases.map((c, idx) => {
            const total = switchCases.length + 1;
            const topPct = `${Math.round(((idx + 1) / (total + 1)) * 100)}%`;
            return (
              <Handle
                key={c.handle || `case_${idx}`}
                type="source"
                id={c.handle || `case_${idx}`}
                position={Position.Right}
                style={{ top: topPct }}
                className="!h-3 !w-3 !border-2 !border-surface !bg-amber-500"
                title={c.label || `Case ${idx + 1}`}
              />
            );
          })}
          <Handle
            type="source"
            id="default"
            position={Position.Right}
            style={{ top: `${Math.round(((switchCases.length + 1) / (switchCases.length + 2)) * 100)}%` }}
            className="!h-3 !w-3 !border-2 !border-surface !bg-slate-400"
            title="Default branch"
          />
        </>
      ) : (
        <Handle
          type="source"
          id="default"
          position={Position.Right}
          className="!h-3 !w-3 !border-2 !border-surface !bg-muted-foreground hover:!bg-primary transition-colors"
        />
      )}
    </div>
  );
});

FlowNode.displayName = "FlowNode";

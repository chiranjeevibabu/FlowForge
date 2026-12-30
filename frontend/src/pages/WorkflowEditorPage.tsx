import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Maximize2,
  Play,
  Power,
  Redo2,
  Save,
  ShieldCheck,
  Terminal,
  Undo2,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { FlowNode } from "@/features/workflows/FlowNode";
import { NodeConfigDrawer } from "@/features/workflows/NodeConfigDrawer";
import { NodePalette } from "@/features/workflows/NodePalette";
import { Badge, Button, Input, Label, Modal, Spinner, Textarea } from "@/components/ui";
import { useExecutionSocket } from "@/hooks/useExecutionSocket";
import { api } from "@/services/api";
import { useEditorStore } from "@/stores/editorStore";
import { useThemeStore } from "@/stores/themeStore";
import type { FlowNodeData, NodeMetadata, NodeRunStatus, ValidationResult, WorkflowDefinition } from "@/types";
import { cn, extractApiError, statusColorClasses } from "@/utils";

const nodeTypes = { flowNode: FlowNode };

function EditorInner() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const reactFlow = useReactFlow();
  const wrapperRef = useRef<HTMLDivElement>(null);
  const theme = useThemeStore((s) => s.theme);

  const {
    nodes,
    edges,
    selectedNodeId,
    isDirty,
    past,
    future,
    liveLogs,
    activeRunId,
    activeRunStatus,
    setGraph,
    undo,
    redo,
    onNodesChange,
    onEdgesChange,
    onConnect,
    addNode,
    updateNodeData,
    deleteNode,
    selectNode,
    markClean,
    resetRunStatuses,
    setNodeRunStatus,
    appendLiveLog,
    clearLiveLogs,
    setActiveRun,
  } = useEditorStore();

  const [workflowName, setWorkflowName] = useState("");
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [validationOpen, setValidationOpen] = useState(false);
  const [logsOpen, setLogsOpen] = useState(false);
  const [runModalOpen, setRunModalOpen] = useState(false);
  const [payloadText, setPayloadText] = useState('{\n  "event": "manual_test",\n  "amount": 650\n}');

  const { data: workflow, isLoading, error } = useQuery({
    queryKey: ["workflow", id],
    queryFn: () => api.getWorkflow(id!),
    enabled: Boolean(id),
  });

  const { data: catalog = [] } = useQuery({
    queryKey: ["node-catalog"],
    queryFn: api.getNodeCatalog,
    staleTime: 1000 * 60 * 30,
  });

  const { data: credentials = [] } = useQuery({
    queryKey: ["credentials"],
    queryFn: api.listCredentials,
  });

  // Load workflow graph into Zustand store
  useEffect(() => {
    if (!workflow) return;
    setWorkflowName(workflow.name);
    const loadedNodes: Node<FlowNodeData>[] = (workflow.definition?.nodes || []).map((n) => ({
      id: n.id,
      type: "flowNode",
      position: n.position || { x: 100, y: 100 },
      data: {
        ...n.data,
        runStatus: "idle",
      },
    }));
    const loadedEdges: Edge[] = (workflow.definition?.edges || []).map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.sourceHandle ?? undefined,
      targetHandle: e.targetHandle ?? undefined,
      label:
        e.label ??
        (e.sourceHandle === "true" ? "True" : e.sourceHandle === "false" ? "False" : undefined),
      type: "smoothstep",
    }));
    setGraph(loadedNodes, loadedEdges);
    setValidation(workflow.validation || null);
    clearLiveLogs();
    setActiveRun(null, null);
  }, [workflow?.id]);

  // Real-time WebSocket updates for this workflow
  const wsStatus = useExecutionSocket((event) => {
    if (event.workflow_id && event.workflow_id !== id) return;
    const ts = event.timestamp ? new Date(event.timestamp).toLocaleTimeString() : new Date().toLocaleTimeString();

    if (event.event === "execution_started") {
      resetRunStatuses();
      clearLiveLogs();
      setActiveRun(event.execution_id || null, "running");
      setLogsOpen(true);
      appendLiveLog({
        id: `${Date.now()}-start`,
        timestamp: ts,
        level: "info",
        message: `Execution started (${event.workflow_name || "workflow"})`,
      });
    } else if (event.event === "node_running" && event.node_id) {
      setNodeRunStatus(event.node_id, "running");
      appendLiveLog({
        id: `${Date.now()}-${event.node_id}-r`,
        timestamp: ts,
        level: "info",
        nodeId: event.node_id,
        message: `Running node "${event.node_label || event.node_id}"...`,
      });
    } else if (event.event === "node_completed" && event.node_id) {
      setNodeRunStatus(event.node_id, "completed", {
        durationMs: event.duration_ms ?? null,
        output: event.output ?? null,
        error: null,
      });
      appendLiveLog({
        id: `${Date.now()}-${event.node_id}-c`,
        timestamp: ts,
        level: "info",
        nodeId: event.node_id,
        message: event.log || `Completed "${event.node_label || event.node_id}" (${event.duration_ms ?? 0}ms)`,
      });
    } else if (event.event === "node_skipped" && event.node_id) {
      setNodeRunStatus(event.node_id, "skipped", { durationMs: 0 });
      appendLiveLog({
        id: `${Date.now()}-${event.node_id}-s`,
        timestamp: ts,
        level: "info",
        nodeId: event.node_id,
        message: `Skipped "${event.node_label || event.node_id}"`,
      });
    } else if (event.event === "node_failed" && event.node_id) {
      setNodeRunStatus(event.node_id, "failed", {
        durationMs: event.duration_ms ?? null,
        error: event.error || "Node failed",
      });
      appendLiveLog({
        id: `${Date.now()}-${event.node_id}-f`,
        timestamp: ts,
        level: "error",
        nodeId: event.node_id,
        message: `Failed "${event.node_label || event.node_id}": ${event.error || "Unknown error"}`,
      });
    } else if (event.event === "execution_completed") {
      setActiveRun(event.execution_id || null, "completed");
      appendLiveLog({
        id: `${Date.now()}-done`,
        timestamp: ts,
        level: "info",
        message: `Workflow completed in ${event.duration_ms ?? 0}ms`,
      });
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    } else if (event.event === "execution_failed") {
      setActiveRun(event.execution_id || null, event.status || "failed");
      appendLiveLog({
        id: `${Date.now()}-err`,
        timestamp: ts,
        level: "error",
        message: `Execution failed: ${event.error || "Check node logs"}`,
      });
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    }
  });

  const buildDefinition = useCallback((): WorkflowDefinition => {
    const vp = reactFlow.getViewport();
    return {
      nodes: nodes.map((n) => ({
        id: n.id,
        type: "flowNode",
        position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
        data: {
          nodeType: n.data.nodeType,
          label: n.data.label,
          config: n.data.config || {},
        },
      })),
      edges: edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        sourceHandle: e.sourceHandle ?? "default",
        targetHandle: e.targetHandle ?? null,
        label: typeof e.label === "string" ? e.label : null,
        type: "smoothstep",
      })),
      viewport: { x: vp.x, y: vp.y, zoom: vp.zoom },
    };
  }, [nodes, edges, reactFlow]);

  const saveMut = useMutation({
    mutationFn: () =>
      api.updateWorkflow(id!, {
        name: workflowName.trim() || workflow?.name || "Untitled Workflow",
        definition: buildDefinition(),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["workflow", id], updated);
      queryClient.invalidateQueries({ queryKey: ["workflows"] });
      setValidation(updated.validation);
      markClean();
      toast.success(`Saved v${updated.version_number}`);
    },
    onError: (err) => toast.error(extractApiError(err, "Failed to save workflow.")),
  });

  const validateMut = useMutation({
    mutationFn: async () => {
      if (isDirty) {
        const updated = await api.updateWorkflow(id!, {
          name: workflowName.trim() || workflow?.name || "Untitled Workflow",
          definition: buildDefinition(),
        });
        queryClient.setQueryData(["workflow", id], updated);
        markClean();
      }
      return api.validateWorkflow(id!);
    },
    onSuccess: (res) => {
      setValidation(res);
      setValidationOpen(true);
      if (res.valid) {
        toast.success("Workflow structure is valid!");
      } else {
        toast.error(`Found ${res.issues.filter((i) => i.level === "error").length} validation error(s).`);
      }
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const toggleActiveMut = useMutation({
    mutationFn: async () => {
      if (isDirty) {
        const updated = await api.updateWorkflow(id!, {
          name: workflowName.trim() || workflow?.name || "Untitled Workflow",
          definition: buildDefinition(),
        });
        queryClient.setQueryData(["workflow", id], updated);
        markClean();
      }
      return workflow?.is_active ? api.deactivateWorkflow(id!) : api.activateWorkflow(id!);
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["workflow", id], updated);
      queryClient.invalidateQueries({ queryKey: ["workflows"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      toast.success(updated.is_active ? "Workflow activated" : "Workflow deactivated");
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const runMut = useMutation({
    mutationFn: async (inputData: Record<string, unknown>) => {
      // Save latest unsaved edits before running
      if (isDirty) {
        const saved = await api.updateWorkflow(id!, {
          name: workflowName.trim() || workflow?.name || "Untitled Workflow",
          definition: buildDefinition(),
        });
        queryClient.setQueryData(["workflow", id], saved);
        markClean();
      }
      resetRunStatuses();
      setLogsOpen(true);
      return api.executeWorkflow(id!, inputData);
    },
    onSuccess: (exec) => {
      setActiveRun(exec.id, exec.status);
      // Sync final node statuses & outputs in case WS missed any fast local step
      for (const nr of exec.node_results) {
        setNodeRunStatus(nr.node_id, (nr.status as NodeRunStatus) || "idle", {
          durationMs: nr.duration_ms,
          error: nr.error_message,
          output: nr.output_data,
        });
      }
      if (exec.status === "completed") {
        toast.success(`Run completed in ${exec.duration_ms ?? 0}ms`);
      } else {
        toast.error(`Run ${exec.status}: ${exec.error_message || "See logs"}`);
      }
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => toast.error(extractApiError(err, "Execution failed.")),
  });

  const webhookSecretMut = useMutation({
    mutationFn: ({ secret, clear }: { secret: string; clear?: boolean }) =>
      api.updateWorkflow(id!, clear ? { clear_webhook_secret: true } : { webhook_secret: secret }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["workflow", id], updated);
      toast.success(updated.has_webhook_secret ? "Webhook HMAC secret saved" : "Webhook secret removed");
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  // Keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (!saveMut.isPending && id) saveMut.mutate();
      } else if (!inInput && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if (!inInput && (e.key === "Backspace" || e.key === "Delete") && selectedNodeId) {
        deleteNode(selectedNodeId);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [id, selectedNodeId, undo, redo, deleteNode, saveMut]);

  const handleAddNodeAt = useCallback(
    (meta: NodeMetadata, pos?: { x: number; y: number }) => {
      const position = pos || {
        x: 240 + Math.random() * 140,
        y: 140 + Math.random() * 140,
      };
      const newId = `node_${meta.type}_${Date.now().toString(36).slice(-4)}`;
      addNode({
        id: newId,
        type: "flowNode",
        position,
        data: {
          nodeType: meta.type,
          label: meta.name,
          config: JSON.parse(JSON.stringify(meta.default_config || {})),
          runStatus: "idle",
        },
      });
    },
    [addNode]
  );

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData("application/flowforge-node");
      if (!raw) return;
      try {
        const meta = JSON.parse(raw) as NodeMetadata;
        const position = reactFlow.screenToFlowPosition({
          x: event.clientX,
          y: event.clientY,
        });
        handleAddNodeAt(meta, position);
      } catch {
        // ignore invalid drag payload
      }
    },
    [reactFlow, handleAddNodeAt]
  );

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || null,
    [nodes, selectedNodeId]
  );

  const errorCount = validation?.issues.filter((i) => i.level === "error").length || 0;
  const warningCount = validation?.issues.filter((i) => i.level === "warning").length || 0;

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <Spinner className="h-6 w-6" />
      </div>
    );
  }

  if (error || !workflow) {
    return (
      <div className="flex h-screen flex-col items-center justify-center gap-3 bg-background p-6 text-center">
        <AlertTriangle className="h-8 w-8 text-rose-500" />
        <p className="text-sm font-medium">{extractApiError(error, "Workflow not found.")}</p>
        <Button variant="outline" onClick={() => navigate("/workflows")}>
          Back to Workflows
        </Button>
      </div>
    );
  }

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-background text-foreground">
      {/* Studio Toolbar */}
      <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-border bg-surface px-3">
        <div className="flex items-center gap-2 min-w-0">
          <Button variant="ghost" size="icon" onClick={() => navigate("/workflows")} aria-label="Back to workflows">
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div className="h-5 w-px bg-border" />
          <Input
            value={workflowName}
            onChange={(e) => setWorkflowName(e.target.value)}
            className="h-8 w-44 sm:w-64 border-transparent bg-transparent px-2 text-sm font-semibold hover:border-border focus:border-ring focus:bg-surface"
            aria-label="Workflow name"
          />
          <Badge className={statusColorClasses(workflow.status)}>{workflow.status}</Badge>
          {isDirty && (
            <span className="hidden sm:inline-flex items-center gap-1 text-[11px] text-amber-500">
              <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
              Unsaved
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {/* Live WS pill */}
          <div
            className={cn(
              "hidden lg:flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px]",
              wsStatus === "connected"
                ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-500"
                : "border-border bg-muted/50 text-muted-foreground"
            )}
            title="Real-time WebSocket execution stream"
          >
            {wsStatus === "connected" ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
            <span>{wsStatus === "connected" ? "Live" : "Offline"}</span>
          </div>

          <Button
            variant="ghost"
            size="icon"
            onClick={undo}
            disabled={past.length === 0}
            title="Undo (Ctrl+Z)"
            aria-label="Undo"
          >
            <Undo2 className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={redo}
            disabled={future.length === 0}
            title="Redo (Ctrl+Shift+Z)"
            aria-label="Redo"
          >
            <Redo2 className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => reactFlow.fitView({ padding: 0.2, duration: 300 })}
            title="Fit to view"
            aria-label="Fit view"
          >
            <Maximize2 className="h-4 w-4" />
          </Button>

          <div className="hidden sm:block h-5 w-px bg-border mx-0.5" />

          <Button
            variant="outline"
            size="sm"
            onClick={() => validateMut.mutate()}
            isLoading={validateMut.isPending}
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            <span className="hidden md:inline">Validate</span>
            {errorCount > 0 && (
              <span className="ml-0.5 rounded-full bg-rose-500 px-1.5 text-[10px] text-white">
                {errorCount}
              </span>
            )}
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => toggleActiveMut.mutate()}
            isLoading={toggleActiveMut.isPending}
            className={cn(workflow.is_active && "border-emerald-500/40 text-emerald-500")}
          >
            <Power className="h-3.5 w-3.5" />
            <span className="hidden md:inline">{workflow.is_active ? "Active" : "Activate"}</span>
          </Button>

          <Button
            variant="secondary"
            size="sm"
            onClick={() => saveMut.mutate()}
            isLoading={saveMut.isPending}
          >
            <Save className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Save</span>
          </Button>

          <Button
            size="sm"
            onClick={() => setRunModalOpen(true)}
            isLoading={runMut.isPending}
          >
            <Play className="h-3.5 w-3.5" />
            Run
          </Button>
        </div>
      </header>

      {/* Main Editor Body */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <NodePalette catalog={catalog} onAddNode={(meta) => handleAddNodeAt(meta)} />

        {/* Canvas + Bottom Monitor */}
        <div className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
          <div className="relative flex-1" ref={wrapperRef}>
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onDrop={onDrop}
              onDragOver={onDragOver}
              onNodeClick={(_, node) => selectNode(node.id)}
              onPaneClick={() => selectNode(null)}
              fitView
              fitViewOptions={{ padding: 0.25 }}
              colorMode={theme}
              deleteKeyCode={["Backspace", "Delete"]}
              defaultEdgeOptions={{
                type: "smoothstep",
                style: { stroke: "hsl(var(--muted-foreground))", strokeWidth: 2 },
              }}
            >
              <Background
                variant={BackgroundVariant.Dots}
                gap={20}
                size={1.2}
                color={theme === "dark" ? "#2d3548" : "#cbd5e1"}
              />
              <Controls showInteractive={false} />
              <MiniMap
                nodeColor={theme === "dark" ? "#3b445e" : "#94a3b8"}
                maskColor={theme === "dark" ? "rgba(15, 20, 32, 0.72)" : "rgba(241, 245, 249, 0.72)"}
              />
            </ReactFlow>

            {/* Validation Popover */}
            {validationOpen && validation && (
              <div className="absolute right-4 top-4 z-20 w-80 rounded-xl border border-border bg-surface shadow-2xl animate-fade-in">
                <div className="flex items-center justify-between border-b border-border px-3.5 py-2.5">
                  <div className="flex items-center gap-2">
                    {validation.valid ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                    ) : (
                      <AlertTriangle className="h-4 w-4 text-rose-500" />
                    )}
                    <span className="text-xs font-semibold">
                      {validation.valid ? "Valid Workflow" : "Validation Issues"}
                    </span>
                  </div>
                  <button
                    onClick={() => setValidationOpen(false)}
                    className="rounded p-1 text-muted-foreground hover:bg-muted"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="max-h-60 overflow-y-auto p-3 space-y-2">
                  {validation.issues.length === 0 ? (
                    <p className="text-xs text-emerald-500">
                      All nodes, connections, and settings look valid. Execution order has{" "}
                      {validation.execution_order.length} step(s).
                    </p>
                  ) : (
                    validation.issues.map((issue, i) => (
                      <button
                        key={i}
                        onClick={() => {
                          if (issue.node_id) {
                            selectNode(issue.node_id);
                          }
                        }}
                        className={cn(
                          "w-full rounded-lg border px-2.5 py-2 text-left text-[11px] transition-colors",
                          issue.level === "error"
                            ? "border-rose-500/30 bg-rose-500/10 text-rose-600 dark:text-rose-400"
                            : "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400"
                        )}
                      >
                        <span className="font-semibold uppercase mr-1">{issue.level}:</span>
                        {issue.message}
                      </button>
                    ))
                  )}
                </div>
                {(errorCount > 0 || warningCount > 0) && (
                  <div className="border-t border-border px-3.5 py-2 text-[10px] text-muted-foreground">
                    {errorCount} error(s), {warningCount} warning(s)
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Bottom Execution Monitor Drawer */}
          <div className="shrink-0 border-t border-border bg-surface">
            <div className="flex h-9 items-center justify-between px-3.5">
              <button
                onClick={() => setLogsOpen((o) => !o)}
                className="flex items-center gap-2 text-xs font-medium text-foreground hover:text-primary transition-colors"
              >
                <Terminal className="h-3.5 w-3.5" />
                <span>Execution Monitor</span>
                {activeRunStatus && (
                  <Badge className={statusColorClasses(activeRunStatus)}>{activeRunStatus}</Badge>
                )}
                <span className="text-[11px] text-muted-foreground">({liveLogs.length} events)</span>
                {logsOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronUp className="h-3.5 w-3.5" />}
              </button>
              <div className="flex items-center gap-2">
                {activeRunId && (
                  <button
                    onClick={() => navigate(`/executions/${activeRunId}`)}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                  >
                    Open full report
                    <ExternalLink className="h-3 w-3" />
                  </button>
                )}
              </div>
            </div>
            {logsOpen && (
              <div className="h-44 overflow-y-auto border-t border-border bg-background/70 p-3 font-mono text-[11px] space-y-1">
                {liveLogs.length === 0 ? (
                  <p className="text-muted-foreground">
                    Click Run to execute this workflow and stream live node events here.
                  </p>
                ) : (
                  liveLogs.map((entry) => (
                    <div key={entry.id} className="flex items-start gap-2.5">
                      <span className="shrink-0 text-muted-foreground">{entry.timestamp}</span>
                      <span
                        className={cn(
                          "shrink-0 uppercase text-[10px] font-semibold w-10",
                          entry.level === "error"
                            ? "text-rose-500"
                            : entry.level === "warning"
                            ? "text-amber-500"
                            : "text-emerald-500"
                        )}
                      >
                        {entry.level}
                      </span>
                      <span className="text-foreground/90 break-all">{entry.message}</span>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        {/* Node Config Drawer */}
        <NodeConfigDrawer
          node={selectedNode}
          catalog={catalog}
          credentials={credentials}
          workflow={workflow}
          onClose={() => selectNode(null)}
          onUpdate={updateNodeData}
          onDelete={deleteNode}
          onSaveWebhookSecret={(secret, clear) => webhookSecretMut.mutate({ secret, clear })}
        />
      </div>

      {/* Run Input Modal */}
      <Modal
        open={runModalOpen}
        onClose={() => setRunModalOpen(false)}
        title="Execute Workflow"
        description="Provide an optional JSON payload for the trigger node."
      >
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="run-payload">Trigger Input JSON</Label>
            <Textarea
              id="run-payload"
              value={payloadText}
              onChange={(e) => setPayloadText(e.target.value)}
              className="font-mono text-xs min-h-[140px]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="outline" onClick={() => setRunModalOpen(false)}>
              Cancel
            </Button>
            <Button
              isLoading={runMut.isPending}
              onClick={() => {
                try {
                  const parsed = payloadText.trim() ? JSON.parse(payloadText) : {};
                  setRunModalOpen(false);
                  runMut.mutate(parsed);
                } catch {
                  toast.error("Input payload must be valid JSON.");
                }
              }}
            >
              <Play className="h-3.5 w-3.5" />
              Run Workflow
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export function WorkflowEditorPage() {
  return (
    <ReactFlowProvider>
      <EditorInner />
    </ReactFlowProvider>
  );
}

import { create } from "zustand";
import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  type Connection,
  type Edge,
  type EdgeChange,
  type Node,
  type NodeChange,
} from "@xyflow/react";
import type { FlowNodeData, NodeRunStatus } from "@/types";

interface HistorySnapshot {
  nodes: Node<FlowNodeData>[];
  edges: Edge[];
}

export interface LiveLogEntry {
  id: string;
  timestamp: string;
  level: "info" | "warning" | "error";
  message: string;
  nodeId?: string;
}

interface EditorState {
  nodes: Node<FlowNodeData>[];
  edges: Edge[];
  selectedNodeId: string | null;
  isDirty: boolean;
  past: HistorySnapshot[];
  future: HistorySnapshot[];
  liveLogs: LiveLogEntry[];
  activeRunId: string | null;
  activeRunStatus: string | null;
  setGraph: (nodes: Node<FlowNodeData>[], edges: Edge[]) => void;
  pushHistory: () => void;
  undo: () => void;
  redo: () => void;
  onNodesChange: (changes: NodeChange<Node<FlowNodeData>>[]) => void;
  onEdgesChange: (changes: EdgeChange[]) => void;
  onConnect: (connection: Connection) => void;
  addNode: (node: Node<FlowNodeData>) => void;
  updateNodeData: (nodeId: string, patch: Partial<FlowNodeData>) => void;
  deleteNode: (nodeId: string) => void;
  selectNode: (nodeId: string | null) => void;
  markClean: () => void;
  resetRunStatuses: () => void;
  setNodeRunStatus: (
    nodeId: string,
    status: NodeRunStatus,
    extra?: { error?: string | null; durationMs?: number | null; output?: Record<string, unknown> | null }
  ) => void;
  appendLiveLog: (entry: LiveLogEntry) => void;
  clearLiveLogs: () => void;
  setActiveRun: (runId: string | null, status: string | null) => void;
}

const cloneGraph = (nodes: Node<FlowNodeData>[], edges: Edge[]): HistorySnapshot => ({
  nodes: JSON.parse(JSON.stringify(nodes)),
  edges: JSON.parse(JSON.stringify(edges)),
});

export const useEditorStore = create<EditorState>((set, get) => ({
  nodes: [],
  edges: [],
  selectedNodeId: null,
  isDirty: false,
  past: [],
  future: [],
  liveLogs: [],
  activeRunId: null,
  activeRunStatus: null,

  setGraph: (nodes, edges) =>
    set({
      nodes,
      edges,
      selectedNodeId: null,
      isDirty: false,
      past: [],
      future: [],
    }),

  pushHistory: () => {
    const { nodes, edges, past } = get();
    set({
      past: [...past.slice(-29), cloneGraph(nodes, edges)],
      future: [],
    });
  },

  undo: () => {
    const { past, future, nodes, edges } = get();
    if (past.length === 0) return;
    const previous = past[past.length - 1];
    set({
      nodes: previous.nodes,
      edges: previous.edges,
      past: past.slice(0, -1),
      future: [cloneGraph(nodes, edges), ...future.slice(0, 29)],
      isDirty: true,
    });
  },

  redo: () => {
    const { past, future, nodes, edges } = get();
    if (future.length === 0) return;
    const next = future[0];
    set({
      nodes: next.nodes,
      edges: next.edges,
      past: [...past.slice(-29), cloneGraph(nodes, edges)],
      future: future.slice(1),
      isDirty: true,
    });
  },

  onNodesChange: (changes) => {
    const hasStructural = changes.some((c) => c.type === "remove");
    if (hasStructural) get().pushHistory();
    const updated = applyNodeChanges(changes, get().nodes);
    const shouldDirty = changes.some((c) => c.type === "position" || c.type === "remove" || c.type === "add");
    set({
      nodes: updated,
      isDirty: shouldDirty ? true : get().isDirty,
    });
  },

  onEdgesChange: (changes) => {
    const hasRemove = changes.some((c) => c.type === "remove");
    if (hasRemove) get().pushHistory();
    set({
      edges: applyEdgeChanges(changes, get().edges),
      isDirty: changes.some((c) => c.type === "remove" || c.type === "add") ? true : get().isDirty,
    });
  },

  onConnect: (connection) => {
    if (connection.source === connection.target) return;
    get().pushHistory();
    const label =
      connection.sourceHandle === "true"
        ? "True"
        : connection.sourceHandle === "false"
        ? "False"
        : connection.sourceHandle && connection.sourceHandle !== "default"
        ? connection.sourceHandle
        : undefined;
    set({
      edges: addEdge(
        {
          ...connection,
          id: `e_${connection.source}_${connection.sourceHandle || "default"}_${connection.target}_${Date.now()}`,
          label,
          type: "smoothstep",
          animated: false,
        },
        get().edges
      ),
      isDirty: true,
    });
  },

  addNode: (node) => {
    get().pushHistory();
    set({
      nodes: [...get().nodes, node],
      selectedNodeId: node.id,
      isDirty: true,
    });
  },

  updateNodeData: (nodeId, patch) => {
    get().pushHistory();
    set({
      nodes: get().nodes.map((n) =>
        n.id === nodeId ? { ...n, data: { ...n.data, ...patch } } : n
      ),
      isDirty: true,
    });
  },

  deleteNode: (nodeId) => {
    get().pushHistory();
    set({
      nodes: get().nodes.filter((n) => n.id !== nodeId),
      edges: get().edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
      selectedNodeId: get().selectedNodeId === nodeId ? null : get().selectedNodeId,
      isDirty: true,
    });
  },

  selectNode: (nodeId) => set({ selectedNodeId: nodeId }),

  markClean: () => set({ isDirty: false }),

  resetRunStatuses: () =>
    set({
      nodes: get().nodes.map((n) => ({
        ...n,
        data: {
          ...n.data,
          runStatus: "idle",
          lastError: null,
          lastDurationMs: null,
          lastOutput: null,
        },
      })),
    }),

  setNodeRunStatus: (nodeId, status, extra) =>
    set({
      nodes: get().nodes.map((n) =>
        n.id === nodeId
          ? {
              ...n,
              data: {
                ...n.data,
                runStatus: status,
                lastError: extra?.error !== undefined ? extra.error : n.data.lastError,
                lastDurationMs: extra?.durationMs !== undefined ? extra.durationMs : n.data.lastDurationMs,
                lastOutput: extra?.output !== undefined ? extra.output : n.data.lastOutput,
              },
            }
          : n
      ),
    }),

  appendLiveLog: (entry) =>
    set({
      liveLogs: [...get().liveLogs.slice(-199), entry],
    }),

  clearLiveLogs: () => set({ liveLogs: [] }),

  setActiveRun: (activeRunId, activeRunStatus) => set({ activeRunId, activeRunStatus }),
}));

import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { NodePalette } from "@/features/workflows/NodePalette";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { useEditorStore } from "@/stores/editorStore";
import { useThemeStore } from "@/stores/themeStore";
import { formatDuration, getInitials, statusColorClasses } from "@/utils";

describe("Utility helpers", () => {
  it("formats durations cleanly", () => {
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(240)).toBe("240ms");
    expect(formatDuration(1520)).toBe("1.52s");
  });

  it("extracts initials properly", () => {
    expect(getInitials("Ada Lovelace")).toBe("AL");
    expect(getInitials("FlowForge")).toBe("F");
  });

  it("returns appropriate status classes", () => {
    expect(statusColorClasses("completed")).toContain("emerald");
    expect(statusColorClasses("failed")).toContain("rose");
    expect(statusColorClasses("running")).toContain("sky");
  });
});

describe("Editor store & undo/redo", () => {
  beforeEach(() => {
    useEditorStore.getState().setGraph([], []);
  });

  it("adds nodes, updates data, supports undo/redo and deletes cleanly", () => {
    const store = useEditorStore.getState();
    store.addNode({
      id: "n1",
      type: "flowNode",
      position: { x: 10, y: 20 },
      data: { nodeType: "manual_trigger", label: "Start", config: {} },
    });
    expect(useEditorStore.getState().nodes).toHaveLength(1);
    expect(useEditorStore.getState().isDirty).toBe(true);

    useEditorStore.getState().updateNodeData("n1", { label: "Renamed Start" });
    expect(useEditorStore.getState().nodes[0].data.label).toBe("Renamed Start");

    useEditorStore.getState().undo();
    expect(useEditorStore.getState().nodes[0].data.label).toBe("Start");

    useEditorStore.getState().redo();
    expect(useEditorStore.getState().nodes[0].data.label).toBe("Renamed Start");

    useEditorStore.getState().setNodeRunStatus("n1", "completed", { durationMs: 42 });
    expect(useEditorStore.getState().nodes[0].data.runStatus).toBe("completed");
    expect(useEditorStore.getState().nodes[0].data.lastDurationMs).toBe(42);

    useEditorStore.getState().deleteNode("n1");
    expect(useEditorStore.getState().nodes).toHaveLength(0);
  });

  it("prevents self-connections", () => {
    useEditorStore.getState().addNode({
      id: "a",
      type: "flowNode",
      position: { x: 0, y: 0 },
      data: { nodeType: "manual_trigger", label: "A", config: {} },
    });
    useEditorStore.getState().onConnect({
      source: "a",
      target: "a",
      sourceHandle: "default",
      targetHandle: null,
    });
    expect(useEditorStore.getState().edges).toHaveLength(0);
  });
});

describe("Theme store", () => {
  it("toggles between dark and light modes", () => {
    useThemeStore.getState().setTheme("dark");
    expect(useThemeStore.getState().theme).toBe("dark");
    useThemeStore.getState().toggleTheme();
    expect(useThemeStore.getState().theme).toBe("light");
  });
});

describe("Auth form validation", () => {
  it("validates login form inputs before submitting", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );
    await user.click(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => {
      expect(screen.getByText(/valid email/i)).toBeInTheDocument();
      expect(screen.getByText(/password is required/i)).toBeInTheDocument();
    });
  });

  it("validates registration password length", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <RegisterPage />
      </MemoryRouter>
    );
    await user.type(screen.getByLabelText(/full name/i), "Test User");
    await user.type(screen.getByLabelText(/work email/i), "test@example.com");
    await user.type(screen.getByLabelText(/password/i), "short");
    await user.click(screen.getByRole("button", { name: /create account/i }));
    await waitFor(() => {
      expect(screen.getByText(/at least 8 characters/i)).toBeInTheDocument();
    });
  });
});

describe("ErrorBoundary and NodePalette", () => {
  it("catches render errors gracefully", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    function Boom(): JSX.Element {
      throw new Error("Simulated crash");
    }
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>
    );
    expect(screen.getByText(/something went wrong/i)).toBeInTheDocument();
    expect(screen.getByText(/simulated crash/i)).toBeInTheDocument();
    spy.mockRestore();
  });

  it("filters and adds nodes from NodePalette", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(
      <NodePalette
        onAddNode={onAdd}
        catalog={[
          {
            type: "manual_trigger",
            name: "Manual Trigger",
            description: "Start manually",
            category: "trigger",
            icon: "Play",
            color: "#6366f1",
            inputs: [],
            outputs: ["default"],
            default_config: {},
            config_fields: [],
          },
          {
            type: "notification",
            name: "Notification",
            description: "Send workspace alert",
            category: "action",
            icon: "Bell",
            color: "#14b8a6",
            inputs: ["default"],
            outputs: ["default"],
            default_config: {},
            config_fields: [],
          },
        ]}
      />
    );
    await user.type(screen.getByPlaceholderText(/search nodes/i), "notif");
    expect(screen.queryByText("Manual Trigger")).not.toBeInTheDocument();
    await user.click(screen.getByText("Notification"));
    expect(onAdd).toHaveBeenCalledTimes(1);
    expect(onAdd.mock.calls[0][0].type).toBe("notification");
  });
});

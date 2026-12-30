import { useEffect, useState } from "react";
import type { Node } from "@xyflow/react";
import { Copy, Plus, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { NodeIcon, getNodeCategory, getNodeIconName } from "@/components/NodeIcon";
import { Badge, Button, Input, Label, Select, Textarea } from "@/components/ui";
import type { Credential, FlowNodeData, NodeMetadata, Workflow } from "@/types";
import { CATEGORY_STYLES, cn, statusColorClasses } from "@/utils";

interface Props {
  node: Node<FlowNodeData> | null;
  catalog: NodeMetadata[];
  credentials: Credential[];
  workflow: Workflow;
  onClose: () => void;
  onUpdate: (nodeId: string, patch: Partial<FlowNodeData>) => void;
  onDelete: (nodeId: string) => void;
  onSaveWebhookSecret: (secret: string, clear?: boolean) => void;
}

const TRANSFORM_OPS = [
  "trim",
  "uppercase",
  "lowercase",
  "to_number",
  "to_string",
  "pick",
  "omit",
  "rename",
  "split",
  "join",
  "flatten",
  "json_parse",
];

const CONDITION_OPS = [
  "equals",
  "not_equals",
  "contains",
  "not_contains",
  "gt",
  "gte",
  "lt",
  "lte",
  "exists",
  "is_empty",
  "regex_match",
];

export function NodeConfigDrawer({
  node,
  catalog,
  credentials,
  workflow,
  onClose,
  onUpdate,
  onDelete,
  onSaveWebhookSecret,
}: Props) {
  const [tab, setTab] = useState<"config" | "output">("config");
  const [jsonBuffers, setJsonBuffers] = useState<Record<string, string>>({});
  const [jsonErrors, setJsonErrors] = useState<Record<string, string>>({});
  const [webhookSecretInput, setWebhookSecretInput] = useState("");

  useEffect(() => {
    setJsonBuffers({});
    setJsonErrors({});
    setTab("config");
    setWebhookSecretInput("");
  }, [node?.id]);

  if (!node) return null;

  const data = node.data;
  const meta = catalog.find((c) => c.type === data.nodeType);
  const category = getNodeCategory(data.nodeType);
  const style = CATEGORY_STYLES[category];
  const config = data.config || {};

  const updateConfig = (key: string, value: unknown) => {
    onUpdate(node.id, {
      config: { ...config, [key]: value },
    });
  };

  const renderJsonField = (fieldName: string, label: string) => {
    const currentValue = config[fieldName];
    const buffer =
      jsonBuffers[fieldName] !== undefined
        ? jsonBuffers[fieldName]
        : currentValue === null || currentValue === undefined
        ? ""
        : JSON.stringify(currentValue, null, 2);

    return (
      <div key={fieldName} className="space-y-1.5">
        <Label>{label}</Label>
        <Textarea
          className="font-mono text-xs min-h-[92px]"
          value={buffer}
          placeholder="{}"
          onChange={(e) => {
            const raw = e.target.value;
            setJsonBuffers((prev) => ({ ...prev, [fieldName]: raw }));
            if (!raw.trim()) {
              setJsonErrors((prev) => ({ ...prev, [fieldName]: "" }));
              updateConfig(fieldName, null);
              return;
            }
            try {
              const parsed = JSON.parse(raw);
              setJsonErrors((prev) => ({ ...prev, [fieldName]: "" }));
              updateConfig(fieldName, parsed);
            } catch {
              setJsonErrors((prev) => ({ ...prev, [fieldName]: "Invalid JSON syntax" }));
            }
          }}
        />
        {jsonErrors[fieldName] && (
          <p className="text-[11px] text-rose-500">{jsonErrors[fieldName]}</p>
        )}
      </div>
    );
  };

  const kvVars = (Array.isArray(config.variables) ? config.variables : []) as Array<{
    key: string;
    value: string;
  }>;

  const switchCases = (Array.isArray(config.cases) ? config.cases : []) as Array<{
    handle: string;
    label: string;
    operator: string;
    value: string;
  }>;

  const transformOps = (Array.isArray(config.operations) ? config.operations : []) as Array<
    Record<string, string>
  >;

  return (
    <aside className="flex h-full w-80 lg:w-[340px] shrink-0 flex-col border-l border-border bg-surface">
      {/* Header */}
      <div className="flex items-start justify-between border-b border-border p-3.5">
        <div className="flex items-center gap-2.5 min-w-0">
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
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{data.label}</p>
            <p className="text-[11px] text-muted-foreground">{meta?.name || data.nodeType}</p>
          </div>
        </div>
        <button
          onClick={onClose}
          className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
          aria-label="Close inspector"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-border px-3.5">
        <button
          onClick={() => setTab("config")}
          className={cn(
            "border-b-2 px-3 py-2 text-xs font-medium transition-colors",
            tab === "config"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          Configuration
        </button>
        <button
          onClick={() => setTab("output")}
          className={cn(
            "border-b-2 px-3 py-2 text-xs font-medium transition-colors",
            tab === "output"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          Last Output
          {data.runStatus && data.runStatus !== "idle" && (
            <span className="ml-1.5 inline-block h-1.5 w-1.5 rounded-full bg-current" />
          )}
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 space-y-4">
        {tab === "config" ? (
          <>
            {/* Node Label */}
            <div className="space-y-1.5">
              <Label htmlFor="node-label">Display Name</Label>
              <Input
                id="node-label"
                value={data.label}
                onChange={(e) => onUpdate(node.id, { label: e.target.value })}
              />
            </div>

            {/* Expression tip */}
            {category !== "trigger" && (
              <div className="rounded-lg border border-border bg-muted/40 px-3 py-2 text-[11px] text-muted-foreground">
                Tip: Reference dynamic data with{" "}
                <code className="font-mono text-foreground">{"{{input.field}}"}</code>,{" "}
                <code className="font-mono text-foreground">{"{{prev.key}}"}</code>, or{" "}
                <code className="font-mono text-foreground">{"{{vars.name}}"}</code>.
              </div>
            )}

            {/* Webhook info block */}
            {data.nodeType === "webhook_trigger" && workflow.webhook_url && (
              <div className="space-y-2 rounded-lg border border-primary/20 bg-primary/5 p-3">
                <p className="text-[11px] font-semibold text-primary">Webhook Endpoint URL</p>
                <div className="flex items-center gap-1.5">
                  <Input
                    readOnly
                    value={workflow.webhook_url}
                    className="h-8 font-mono text-[10px]"
                  />
                  <Button
                    type="button"
                    size="icon"
                    variant="outline"
                    className="h-8 w-8 shrink-0"
                    onClick={() => {
                      navigator.clipboard.writeText(workflow.webhook_url || "");
                      toast.success("Webhook URL copied");
                    }}
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </Button>
                </div>
                <div className="space-y-1.5 pt-1">
                  <Label>
                    HMAC Signing Secret{" "}
                    {workflow.has_webhook_secret && (
                      <span className="ml-1 text-[10px] text-emerald-500">(Configured)</span>
                    )}
                  </Label>
                  <div className="flex gap-1.5">
                    <Input
                      type="password"
                      placeholder={workflow.has_webhook_secret ? "Replace secret..." : "Optional secret"}
                      className="h-8 text-xs"
                      value={webhookSecretInput}
                      onChange={(e) => setWebhookSecretInput(e.target.value)}
                    />
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        if (!webhookSecretInput.trim()) return;
                        onSaveWebhookSecret(webhookSecretInput.trim());
                        setWebhookSecretInput("");
                      }}
                    >
                      Set
                    </Button>
                  </div>
                  {workflow.has_webhook_secret && (
                    <button
                      type="button"
                      onClick={() => onSaveWebhookSecret("", true)}
                      className="text-[10px] text-rose-500 hover:underline"
                    >
                      Remove signing secret
                    </button>
                  )}
                </div>
              </div>
            )}

            {/* Dynamic config fields */}
            {meta?.config_fields.map((field) => {
              if (field.type === "json") {
                return renderJsonField(field.name, field.label);
              }
              if (field.type === "select") {
                return (
                  <div key={field.name} className="space-y-1.5">
                    <Label>{field.label}</Label>
                    <Select
                      value={String(config[field.name] ?? field.options?.[0] ?? "")}
                      onChange={(e) => updateConfig(field.name, e.target.value)}
                    >
                      {field.options?.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </Select>
                  </div>
                );
              }
              if (field.type === "textarea") {
                return (
                  <div key={field.name} className="space-y-1.5">
                    <Label>{field.label}</Label>
                    <Textarea
                      value={String(config[field.name] ?? "")}
                      placeholder={field.placeholder}
                      onChange={(e) => updateConfig(field.name, e.target.value)}
                    />
                  </div>
                );
              }
              if (field.type === "number") {
                return (
                  <div key={field.name} className="space-y-1.5">
                    <Label>{field.label}</Label>
                    <Input
                      type="number"
                      value={String(config[field.name] ?? 0)}
                      onChange={(e) => updateConfig(field.name, Number(e.target.value))}
                    />
                  </div>
                );
              }
              if (field.type === "boolean") {
                return (
                  <label key={field.name} className="flex items-center justify-between rounded-lg border border-border p-2.5 cursor-pointer">
                    <span className="text-xs font-medium">{field.label}</span>
                    <input
                      type="checkbox"
                      checked={Boolean(config[field.name])}
                      onChange={(e) => updateConfig(field.name, e.target.checked)}
                      className="h-4 w-4 accent-primary"
                    />
                  </label>
                );
              }
              if (field.type === "credential") {
                const relevantCreds =
                  data.nodeType === "email"
                    ? credentials.filter((c) => c.credential_type === "smtp")
                    : credentials.filter((c) => c.credential_type !== "smtp" && c.credential_type !== "webhook_secret");
                return (
                  <div key={field.name} className="space-y-1.5">
                    <Label>{field.label}</Label>
                    <Select
                      value={String(config[field.name] ?? "")}
                      onChange={(e) => updateConfig(field.name, e.target.value)}
                    >
                      <option value="">None</option>
                      {relevantCreds.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name} ({c.masked_preview})
                        </option>
                      ))}
                    </Select>
                    {relevantCreds.length === 0 && (
                      <p className="text-[10px] text-muted-foreground">
                        Add credentials in the Credentials page to attach authentication safely.
                      </p>
                    )}
                  </div>
                );
              }
              if (field.type === "kv_list") {
                return (
                  <div key={field.name} className="space-y-2">
                    <div className="flex items-center justify-between">
                      <Label>{field.label}</Label>
                      <button
                        type="button"
                        onClick={() => updateConfig("variables", [...kvVars, { key: "", value: "" }])}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                      >
                        <Plus className="h-3 w-3" /> Add
                      </button>
                    </div>
                    {kvVars.map((item, idx) => (
                      <div key={idx} className="flex items-center gap-1.5">
                        <Input
                          placeholder="key"
                          className="h-8 font-mono text-xs"
                          value={item.key}
                          onChange={(e) => {
                            const next = [...kvVars];
                            next[idx] = { ...next[idx], key: e.target.value };
                            updateConfig("variables", next);
                          }}
                        />
                        <Input
                          placeholder="value"
                          className="h-8 font-mono text-xs"
                          value={String(item.value ?? "")}
                          onChange={(e) => {
                            const next = [...kvVars];
                            next[idx] = { ...next[idx], value: e.target.value };
                            updateConfig("variables", next);
                          }}
                        />
                        <button
                          type="button"
                          onClick={() => updateConfig("variables", kvVars.filter((_, i) => i !== idx))}
                          className="rounded p-1 text-muted-foreground hover:text-rose-500"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                );
              }
              if (field.type === "cases") {
                return (
                  <div key={field.name} className="space-y-2">
                    <div className="flex items-center justify-between">
                      <Label>{field.label}</Label>
                      <button
                        type="button"
                        onClick={() =>
                          updateConfig("cases", [
                            ...switchCases,
                            {
                              handle: `case_${switchCases.length}`,
                              label: `Case ${switchCases.length + 1}`,
                              operator: "equals",
                              value: "",
                            },
                          ])
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                      >
                        <Plus className="h-3 w-3" /> Add Case
                      </button>
                    </div>
                    {switchCases.map((c, idx) => (
                      <div key={idx} className="space-y-1.5 rounded-lg border border-border p-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <Input
                            className="h-7 text-xs"
                            placeholder="Label"
                            value={c.label}
                            onChange={(e) => {
                              const next = [...switchCases];
                              next[idx] = { ...next[idx], label: e.target.value };
                              updateConfig("cases", next);
                            }}
                          />
                          <button
                            type="button"
                            onClick={() => updateConfig("cases", switchCases.filter((_, i) => i !== idx))}
                            className="text-muted-foreground hover:text-rose-500"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <div className="grid grid-cols-2 gap-1.5">
                          <Select
                            className="h-7 text-xs"
                            value={c.operator}
                            onChange={(e) => {
                              const next = [...switchCases];
                              next[idx] = { ...next[idx], operator: e.target.value };
                              updateConfig("cases", next);
                            }}
                          >
                            {CONDITION_OPS.map((op) => (
                              <option key={op} value={op}>{op}</option>
                            ))}
                          </Select>
                          <Input
                            className="h-7 text-xs font-mono"
                            placeholder="Value"
                            value={c.value}
                            onChange={(e) => {
                              const next = [...switchCases];
                              next[idx] = { ...next[idx], value: e.target.value };
                              updateConfig("cases", next);
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                );
              }
              if (field.type === "operations") {
                return (
                  <div key={field.name} className="space-y-2">
                    <div className="flex items-center justify-between">
                      <Label>{field.label}</Label>
                      <button
                        type="button"
                        onClick={() => updateConfig("operations", [...transformOps, { op: "trim", field: "" }])}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                      >
                        <Plus className="h-3 w-3" /> Add Step
                      </button>
                    </div>
                    {transformOps.map((step, idx) => (
                      <div key={idx} className="space-y-1.5 rounded-lg border border-border p-2.5">
                        <div className="flex items-center gap-1.5">
                          <Select
                            className="h-7 text-xs"
                            value={step.op || "trim"}
                            onChange={(e) => {
                              const next = [...transformOps];
                              next[idx] = { ...next[idx], op: e.target.value };
                              updateConfig("operations", next);
                            }}
                          >
                            {TRANSFORM_OPS.map((op) => (
                              <option key={op} value={op}>{op}</option>
                            ))}
                          </Select>
                          <button
                            type="button"
                            onClick={() => updateConfig("operations", transformOps.filter((_, i) => i !== idx))}
                            className="text-muted-foreground hover:text-rose-500"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <Input
                          className="h-7 text-xs font-mono"
                          placeholder={step.op === "pick" || step.op === "omit" ? "field1,field2" : "target field (optional)"}
                          value={step.op === "pick" || step.op === "omit" ? step.fields || "" : step.field || ""}
                          onChange={(e) => {
                            const next = [...transformOps];
                            if (step.op === "pick" || step.op === "omit") {
                              next[idx] = { ...next[idx], fields: e.target.value };
                            } else {
                              next[idx] = { ...next[idx], field: e.target.value };
                            }
                            updateConfig("operations", next);
                          }}
                        />
                      </div>
                    ))}
                  </div>
                );
              }
              return (
                <div key={field.name} className="space-y-1.5">
                  <Label>{field.label}</Label>
                  <Input
                    className="font-mono text-xs"
                    value={String(config[field.name] ?? "")}
                    placeholder={field.placeholder}
                    onChange={(e) => updateConfig(field.name, e.target.value)}
                  />
                </div>
              );
            })}
          </>
        ) : (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground">Status</span>
              <Badge className={statusColorClasses(data.runStatus || "idle")}>
                {data.runStatus || "idle"}
              </Badge>
            </div>
            {data.lastError && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-500">
                {data.lastError}
              </div>
            )}
            {data.lastOutput ? (
              <pre className="overflow-x-auto rounded-lg border border-border bg-muted/50 p-3 font-mono text-[11px] leading-relaxed">
                {JSON.stringify(data.lastOutput, null, 2)}
              </pre>
            ) : (
              <p className="py-10 text-center text-xs text-muted-foreground">
                Run the workflow to inspect this node&apos;s output payload.
              </p>
            )}
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="border-t border-border p-3 flex items-center justify-between">
        <span className="font-mono text-[10px] text-muted-foreground truncate max-w-[160px]">
          ID: {node.id}
        </span>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="text-rose-500 hover:bg-rose-500/10 hover:text-rose-500"
          onClick={() => onDelete(node.id)}
        >
          <Trash2 className="h-3.5 w-3.5" />
          Delete
        </Button>
      </div>
    </aside>
  );
}

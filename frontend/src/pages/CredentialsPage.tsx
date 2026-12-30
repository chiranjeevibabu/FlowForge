import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit3, KeyRound, Plus, Shield, Trash2 } from "lucide-react";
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
import type { Credential, CredentialType } from "@/types";
import { extractApiError, formatRelativeTime } from "@/utils";

const CRED_TYPES: Array<{ value: CredentialType; label: string; description: string }> = [
  { value: "api_key", label: "API Key", description: "Injects a custom header (default X-API-Key)." },
  { value: "bearer_token", label: "Bearer Token", description: "Injects Authorization: Bearer <token>." },
  { value: "basic_auth", label: "Basic Auth", description: "HTTP Basic authentication header." },
  { value: "smtp", label: "SMTP Server", description: "Used by Email nodes to send real SMTP mail." },
  { value: "custom_header", label: "Custom Header", description: "Any arbitrary HTTP header key/value." },
  { value: "webhook_secret", label: "Webhook Secret", description: "HMAC signing secret reference." },
];

export function CredentialsPage() {
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Credential | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Credential | null>(null);

  const [name, setName] = useState("");
  const [credType, setCredType] = useState<CredentialType>("bearer_token");
  const [description, setDescription] = useState("");
  const [secretFields, setSecretFields] = useState<Record<string, string>>({});

  const { data: credentials = [], isLoading } = useQuery({
    queryKey: ["credentials"],
    queryFn: api.listCredentials,
  });

  const openCreate = () => {
    setEditing(null);
    setName("");
    setCredType("bearer_token");
    setDescription("");
    setSecretFields({});
    setModalOpen(true);
  };

  const openEdit = (c: Credential) => {
    setEditing(c);
    setName(c.name);
    setCredType(c.credential_type);
    setDescription(c.description || "");
    setSecretFields({});
    setModalOpen(true);
  };

  const saveMut = useMutation({
    mutationFn: () => {
      if (editing) {
        const hasNewSecret = Object.values(secretFields).some((v) => v.trim().length > 0);
        return api.updateCredential(editing.id, {
          name: name.trim(),
          description: description.trim() || undefined,
          data: hasNewSecret ? secretFields : undefined,
        });
      }
      return api.createCredential({
        name: name.trim(),
        credential_type: credType,
        description: description.trim() || undefined,
        data: secretFields,
      });
    },
    onSuccess: () => {
      toast.success(editing ? "Credential updated" : "Credential encrypted & saved");
      setModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["credentials"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteCredential(id),
    onSuccess: () => {
      toast.success("Credential deleted");
      setDeleteTarget(null);
      queryClient.invalidateQueries({ queryKey: ["credentials"] });
    },
    onError: (err) => toast.error(extractApiError(err)),
  });

  const renderSecretInputs = () => {
    const set = (k: string, v: string) => setSecretFields((prev) => ({ ...prev, [k]: v }));
    switch (credType) {
      case "bearer_token":
        return (
          <div className="space-y-1.5">
            <Label>Bearer Token</Label>
            <Input
              type="password"
              placeholder={editing ? "Leave blank to keep existing token" : "Enter token"}
              value={secretFields.token || ""}
              onChange={(e) => set("token", e.target.value)}
            />
          </div>
        );
      case "api_key":
        return (
          <>
            <div className="space-y-1.5">
              <Label>Header Name</Label>
              <Input
                placeholder="X-API-Key"
                value={secretFields.header_name || ""}
                onChange={(e) => set("header_name", e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>API Key Value</Label>
              <Input
                type="password"
                placeholder={editing ? "Leave blank to keep existing key" : "sk_live_..."}
                value={secretFields.api_key || ""}
                onChange={(e) => set("api_key", e.target.value)}
              />
            </div>
          </>
        );
      case "basic_auth":
        return (
          <>
            <div className="space-y-1.5">
              <Label>Username</Label>
              <Input value={secretFields.username || ""} onChange={(e) => set("username", e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Password</Label>
              <Input
                type="password"
                placeholder={editing ? "Leave blank to keep existing" : "••••••••"}
                value={secretFields.password || ""}
                onChange={(e) => set("password", e.target.value)}
              />
            </div>
          </>
        );
      case "smtp":
        return (
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label>SMTP Host</Label>
              <Input placeholder="smtp.gmail.com" value={secretFields.host || ""} onChange={(e) => set("host", e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Port</Label>
              <Input placeholder="587" value={secretFields.port || "587"} onChange={(e) => set("port", e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Username</Label>
              <Input value={secretFields.username || ""} onChange={(e) => set("username", e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Password</Label>
              <Input type="password" value={secretFields.password || ""} onChange={(e) => set("password", e.target.value)} />
            </div>
            <div className="col-span-2 space-y-1.5">
              <Label>From Email</Label>
              <Input placeholder="alerts@company.com" value={secretFields.from_email || ""} onChange={(e) => set("from_email", e.target.value)} />
            </div>
          </div>
        );
      case "custom_header":
        return (
          <>
            <div className="space-y-1.5">
              <Label>Header Name</Label>
              <Input placeholder="X-Custom-Auth" value={secretFields.header_name || ""} onChange={(e) => set("header_name", e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Header Value</Label>
              <Input type="password" value={secretFields.header_value || ""} onChange={(e) => set("header_value", e.target.value)} />
            </div>
          </>
        );
      case "webhook_secret":
        return (
          <div className="space-y-1.5">
            <Label>Signing Secret</Label>
            <Input type="password" value={secretFields.secret || ""} onChange={(e) => set("secret", e.target.value)} />
          </div>
        );
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Credentials"
        description="Store encrypted API tokens, keys, and SMTP settings for your workflow nodes."
        actions={
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" />
            Add Credential
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-4 py-3 text-xs text-muted-foreground">
        <Shield className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
        <p>
          All secrets are encrypted at rest with <span className="font-medium text-foreground">Fernet symmetric encryption</span> on the backend.
          Secret values are never returned in API responses, sent to the frontend, or written into execution logs.
        </p>
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center">
          <Spinner />
        </div>
      ) : credentials.length === 0 ? (
        <EmptyState
          icon={KeyRound}
          title="No credentials saved"
          description="Add an API key, bearer token, basic auth, or SMTP credential to connect workflows to external services securely."
          action={
            <Button onClick={openCreate}>
              <Plus className="h-4 w-4" />
              Add First Credential
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
          {credentials.map((c) => (
            <Card key={c.id} className="p-4 flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="truncate text-sm font-semibold">{c.name}</h3>
                    <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">{c.masked_preview}</p>
                  </div>
                  <Badge className="bg-primary/10 text-primary border-primary/20">
                    {c.credential_type.replace("_", " ")}
                  </Badge>
                </div>
                {c.description && (
                  <p className="mt-2 line-clamp-2 text-xs text-muted-foreground">{c.description}</p>
                )}
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                <span className="text-[11px] text-muted-foreground">
                  Updated {formatRelativeTime(c.updated_at)}
                </span>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => openEdit(c)}
                    className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                    title="Edit credential"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => setDeleteTarget(c)}
                    className="rounded-md p-1.5 text-muted-foreground hover:bg-rose-500/10 hover:text-rose-500"
                    title="Delete credential"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? "Edit Credential" : "Add Credential"}
        description="Secrets are encrypted immediately on the server."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!name.trim()) {
              toast.error("Credential name is required.");
              return;
            }
            if (!editing && Object.values(secretFields).every((v) => !v.trim())) {
              toast.error("Please provide at least one secret value.");
              return;
            }
            saveMut.mutate();
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="cred-name">Name</Label>
            <Input
              id="cred-name"
              placeholder="e.g. Stripe Production API"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          {!editing && (
            <div className="space-y-1.5">
              <Label htmlFor="cred-type">Credential Type</Label>
              <Select
                id="cred-type"
                value={credType}
                onChange={(e) => {
                  setCredType(e.target.value as CredentialType);
                  setSecretFields({});
                }}
              >
                {CRED_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label} — {t.description}
                  </option>
                ))}
              </Select>
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="cred-desc">Description (optional)</Label>
            <Textarea
              id="cred-desc"
              className="min-h-[64px]"
              placeholder="What workflows use this credential?"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <div className="space-y-3 rounded-lg border border-border bg-muted/30 p-3">
            {renderSecretInputs()}
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" isLoading={saveMut.isPending}>
              {editing ? "Update Credential" : "Encrypt & Save"}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete Credential"
        description={`Delete "${deleteTarget?.name}"? Any workflow referencing it will fail until updated.`}
      >
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            isLoading={deleteMut.isPending}
            onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
          >
            Delete
          </Button>
        </div>
      </Modal>
    </div>
  );
}
